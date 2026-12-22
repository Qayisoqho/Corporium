"""Allowlisted background operations; reuse business validation and undo journaling."""
from pathlib import Path
from corporium import journal
from corporium import languages
from corporium import long_tasks

OPERATIONS={
    'sentence-completion-preview','sentence-gloss-preview','sentence-completion-scan','sentence-completion-apply',
    'analysis-run','analysis-save','import','import-language','language-package-import',
    'excel-inspect','excel-preview','excel-import',
    'text-replace-preview','text-replace-apply',
    'dictionary-replace-preview','dictionary-replace-apply','dictionary-batch-preview','dictionary-batch-apply',
    'punctuation-preview','punctuation-apply','lexeme-auto-link',
    'dict-org-assign','homophone-phonology-save','morpheme-assign','morpheme-merge',
    'move','copy-text','copy-entries','merge','split','word-transfer',
    'timeline-text-order','timeline-interval','timeline-delete-interval','timeline-split','timeline-merge',
    'lexeme-save','morpheme-save',
}

def run(job):
    from corporium import server
    request=job['request'];operation=request.get('operation')
    if operation not in OPERATIONS:raise ValueError('不支持的批量操作')
    body=request.get('body')
    if not isinstance(body,dict):raise ValueError('任务参数无效')
    body={**body,'_language':request.get('language','ordos')}
    created=[];job['created']=created;committed=False
    action=journal.action.set(journal.LABELS.get('/api/'+operation))
    scope=journal.scope.set(body['_language'])
    try:
        update=server.save_validation.view_update(operation,body)
        annotation_history={} if operation=='sentence-completion-apply' else None
        annotation_read=operation in ('sentence-completion-preview','sentence-gloss-preview','sentence-completion-scan')
        with server.connect(path=job['project'],cancellable=True,deferred=operation=='text-replace-preview' or annotation_read,view_update=update,audit=not annotation_read,
                            history_out=annotation_history,history_language=body['_language'] if annotation_history is not None else None) as db:
            if operation in ('text-replace-preview','dictionary-replace-preview'):
                db.execute('PRAGMA cache_size=-65536')
            lid=body['_language']
            if operation!='language-package-import':
                if operation in ('analysis-run','analysis-save'):
                    if lid!='all':languages.require(db,lid)
                else:lid=languages.request_scope(db,operation,body)
                journal.scope.set(lid)
            long_tasks.checkpoint(None,'正在处理，取消将完整回滚本次操作…')
            result=dispatch(db,Path(job['project']),operation,body,lid,created)
            long_tasks.checkpoint(None,'正在校验关联并整理撤销记录…')
        committed=True
        if annotation_history is not None and 'history' in annotation_history:result['_history']=annotation_history['history']
        if update is not None:update.attach(result)
        # Retention is a post-commit housekeeping step; cancelling must not prune old backups.
        from corporium import backup_policy
        import logging
        for folder in job.get('backup_folders',set()):
            try:backup_policy.prune(folder)
            except Exception as error:logging.warning('Cannot prune completed task backups: %s',error)
        return result
    except BaseException:
        # connect has already rolled back and closed, so files cannot be committed references.
        if committed:raise
        for path in created:path.unlink(missing_ok=True)
        from corporium import language_exchange
        with language_exchange.LOCK:
            for token in job.get('staged',[]):language_exchange.discard(token)
        raise
    finally:
        journal.scope.reset(scope);journal.action.reset(action)

def dispatch(db,path,operation,body,lid,created):
    from corporium import server
    if operation=='sentence-gloss-preview':return server.sentence_dictionary.completion_preview(db,body,lid)
    if operation.startswith('sentence-completion-'):
        return {'sentence-completion-preview':server.sentence_completion.preview,
            'sentence-completion-scan':server.sentence_completion.scan,
            'sentence-completion-apply':server.sentence_completion.apply}[operation](db,body,lid)
    if operation=='analysis-run':
        from corporium import analysis_workspace
        return analysis_workspace.run(db,lid,body)
    if operation=='analysis-save':
        from corporium import analysis_workspace
        return analysis_workspace.mutate(db,lid,'save',body)
    if operation=='import':return server.import_into(db,body['title'],body.get('source',''),body['content'])
    if operation=='import-language':return languages.import_bundle(db,body['bundle'],lid)
    if operation=='language-package-import':
        from corporium import language_exchange
        source=language_exchange.staged(path,body.get('token'),'import')
        return language_exchange.import_new(db,path,source,body.get('name',''),created)
    if operation.startswith('excel-'):
        from corporium import excel_exchange
        return excel_exchange.dispatch(db,path,operation.removeprefix('excel-'),body,lid)
    for prefix,module in [('text-replace-',server.text_replace),('dictionary-replace-',server.dictionary_replace),('punctuation-',server.punctuation)]:
        if operation.startswith(prefix):return (module.preview if operation.endswith('-preview') else module.apply)(db,body,lid)
    if operation=='lexeme-auto-link':return server.lexicon.mutate(db,operation,body,lid)
    if operation in ('lexeme-save','morpheme-save'):
        module=server.lexicon if operation=='lexeme-save' else server.morpheme_registry
        result=module.mutate(db,operation,body,lid)
        server.dictionary_expressions.save_embedded(db,lid,body,result)
        return result
    if operation in ('dictionary-batch-preview','dictionary-batch-apply'):return (server.dictionary_batch.apply if operation.endswith('-apply') else server.dictionary_batch.preview)(db,lid,body)
    if operation=='dict-org-assign':return server.dictionary_organization.mutate(db,lid,'assign',body)
    if operation=='homophone-phonology-save':return server.phonology.mutate(db,lid,body)
    if operation in ('morpheme-assign','morpheme-merge'):return server.morpheme_registry.mutate(db,operation,body,lid)
    if operation=='word-transfer':return server.word_transfer.apply(db,body,lid)
    if operation.startswith('timeline-'):return server.timeline.mutate(db,lid,operation.removeprefix('timeline-'),body)
    return server.organize(db,operation,body,path.parent/'backups')
