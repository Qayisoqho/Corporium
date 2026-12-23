"""Explicit, project-independent bundled web assets."""

def catalog():
    # Context menus are project-independent UI assets, like the sentence menus.
    files = {'/dictionary-expressions.js':'dictionary-expressions.js','/dictionary-expressions.css':'dictionary-expressions.css','/classes.js':'classes.js','/display-tools.js':'display-tools.js','/ui-tools.js':'ui-tools.js','/grammar.js':'grammar.js','/inline-editor.js':'inline-editor.js','/example-library.js':'example-library.js','/':'index.html','/fonts.js':'fonts.js','/home.js':'home.js','/dictionary-manager.js':'dictionary-manager.js','/app.js':'app.js','/organize.js':'organize.js','/metadata.js':'metadata.js','/undo.js':'undo.js','/languages.js':'languages.js','/lexicon.js':'lexicon.js','/lexicon-extra.js':'lexicon-extra.js','/style.css':'style.css'}
    files.update({'/reduplication.js':'reduplication.js','/text-tools.js':'text-tools.js','/word-structure.js':'word-structure.js','/punctuation.js':'punctuation.js','/workspace-layout.js':'workspace-layout.js','/opentype.js':'opentype.js','/typography.js':'typography.js','/morphology.js':'morphology.js','/segmentation.js':'segmentation.js','/multipart-forms.js':'multipart-forms.js','/multipart-forms.css':'multipart-forms.css','/favicon.ico':'favicon.ico'})
    files['/context-menu.js']='context-menu.js'
    files['/context-commands.js']='context-commands.js'
    files['/layer-order.js']='layer-order.js'
    files['/line-spacing.js']='line-spacing.js'
    files['/font-stack.js']='font-stack.js'
    files['/font-stack.css']='font-stack.css'
    files['/dictionary-layers.js']='dictionary-layers.js'
    files['/analysis-workspace.js']='analysis-workspace.js'
    files['/vocabulary-statistics.js']='vocabulary-statistics.js'
    files['/vocabulary-controls.js']='vocabulary-controls.js'
    files['/class-order.js']='class-order.js'
    files['/sense-gloss.js']='sense-gloss.js'
    files['/gloss-sources.js']='gloss-sources.js'
    files['/grammar-candidates.js']='grammar-candidates.js'
    files['/grammaticality.js']='grammaticality.js'
    files['/paradigms.js']='paradigms.js'
    files['/language-exchange.js']='language-exchange.js'
    files['/language-deletion.js']='language-deletion.js'
    files['/word-transfer.js']='word-transfer.js'
    files['/sentence-create.js']='sentence-create.js'
    files['/text-copy.js']='text-copy.js'
    files['/sentence-search.js']='sentence-search.js'
    files['/dialogue.js']='dialogue.js'
    files['/dialogue.css']='dialogue.css'
    files['/workspace-navigation.js']='workspace-navigation.js'
    files['/workspace-loading.js']='workspace-loading.js'
    files['/render-ready.js']='render-ready.js'
    files['/view-lifecycle.js']='view-lifecycle.js'
    files['/sentence-pages.js']='sentence-pages.js'
    files['/morpheme-colors.js']='morpheme-colors.js'
    files['/morph-color-settings.js']='morph-color-settings.js'
    files['/dictionary-replace.js']='dictionary-replace.js'
    files['/dictionary-organization.js']='dictionary-organization.js'
    files['/dictionary-search.js']='dictionary-search.js'
    files['/sidebar-list.js']='sidebar-list.js'
    files['/dictionary-list.js']='dictionary-list.js'
    files['/rich-text.js']='rich-text.js'
    files['/fieldwork-notes.js']='fieldwork-notes.js'
    files['/dictionary-batch.js']='dictionary-batch.js'
    files['/fieldwork-notes.css']='fieldwork-notes.css'
    files['/long-tasks.js']='long-tasks.js'
    files['/morphemes.js']='morphemes.js'
    files['/homophones.js']='homophones.js'
    files['/quick-edit-rows.js']='quick-edit-rows.js'
    files['/quick-edit.js']='quick-edit.js'
    for name in ('ipa-symbols.js','ipa-keyboard.js','ipa-keyboard.css','dictionary-layout.js','dictionary-layout.css','sentence-dictionary.js','sentence-dictionary.css'):files['/'+name]=name
    files['/synonyms.js']='synonyms.js'
    files['/homophone-phonology.js']='homophone-phonology.js'
    files['/excel-exchange.js']='excel-exchange.js'
    files['/docx-exchange.js']='docx-exchange.js'
    files['/text-exchange.js']='text-exchange.js'
    files['/text-drag.js']='text-drag.js'
    files['/code-switching.js']='code-switching.js'
    files['/code-switching.css']='code-switching.css'
    files['/sentence-inspector.js']='sentence-inspector.js'
    for name in ('sentence-review.js','auto-link-review.js','link-candidates.js'):files['/'+name]=name
    files['/object-media.js']='object-media.js'
    files['/recorder.js']='recorder.js'
    files['/chinese-mode.js']='chinese-mode.js'
    files['/management-language.js']='management-language.js'
    files['/recorder.css']='recorder.css'
    files.update({'/playback-volume.js':'playback-volume.js','/playback-volume.css':'playback-volume.css'})
    files.update({'/licenses':'licenses.html','/license-notices.js':'license-notices.js','/license-notices.css':'license-notices.css'})
    files['/example-groups.js']='example-groups.js'
    files['/example-groups.css']='example-groups.css'
    files.update({'/formatted-copy-format.js':'formatted-copy-format.js','/formatted-copy.js':'formatted-copy.js','/formatted-copy.css':'formatted-copy.css'})
    files.update({'/publishing-format.js':'publishing-format.js','/publishing.js':'publishing.js'})
    files['/analysis-workspace.css']='analysis-workspace.css'
    files.update({'/ordering.js':'ordering.js','/workbench.js':'workbench.js','/workbench.css':'workbench.css','/studio-shell.js':'studio-shell.js','/studio-shell.css':'studio-shell.css','/corporium-brand-mask.png':'corporium-brand-mask.png','/survey-search.js':'survey-search.js','/grammar-survey.js':'grammar-survey.js','/grammar-survey.css':'grammar-survey.css','/sentence-pairs.js':'sentence-pairs.js'})
    files.update({'/collaborators.js':'collaborators.js','/participants.js':'participants.js','/timeline-tree.js':'timeline-tree.js','/timeline.js':'timeline.js','/waveform.js':'waveform.js','/timeline.css':'timeline.css','/timeline-geometry.js':'timeline-geometry.js','/sentence-audio.js':'sentence-audio.js','/range-playback.js':'range-playback.js'})
    return files

FILES=catalog()
