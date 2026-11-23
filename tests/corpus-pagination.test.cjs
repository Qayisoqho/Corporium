const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const source = fs.readFileSync('web/app.js', 'utf8');
function between(start, end) {
  const first = source.indexOf(start), last = source.indexOf(end, first);
  assert.ok(first >= 0 && last > first);
  return source.slice(first, last);
}
const bind = between('function setPageFocus(', 'function topPagination(');
const corpusTurn = between('let corpusPagePending', 'updateCorpusBottom(1,0);');

function controls(onPage) {
  const document = {body: {}};
  const previous = {nextElementSibling: {}}, next = {}, go = {};
  const input = {
    get valueAsNumber() { return Number(this.value); },
    reportValidity() {
      const n = this.valueAsNumber;
      return Number.isInteger(n) && n >= 1 && n <= Number(this.max);
    },
  };
  const fields = {'.top-prev': previous, '.top-next': next, '.top-jump': go, 'input[type=number]': input};
  const properties = new Map();
  const container = {
    querySelector: key => fields[key],
    contains: node => Object.values(fields).includes(node),
    style: {getPropertyValue: key => properties.get(key), setProperty: (key, value) => properties.set(key, value)},
  };
  const context = vm.createContext({document});
  vm.runInContext(bind, context);
  return {update: context.bindPagination(container, onPage), previous, next, go, input, properties, document};
}

test('both Enter and Go use the displayed range and ignore repeat submissions until the read settles', async () => {
  const requests = [];
  let finish;
  const pager = controls(page => { requests.push(page); return new Promise(resolve => { finish = resolve; }); });
  const {input, go, previous, next} = pager;
  const enter = (value, composing = false) => {
    input.value = value;
    input.onkeydown({key: 'Enter', isComposing: composing, preventDefault() {}});
  };
  pager.update(1, 120);
  assert.equal(pager.properties.get('--ui-page-digits'), '3');
  assert.equal(previous.disabled, true);
  for (const value of ['', '0', '1.5', '121', '1']) enter(value);
  enter('3', true);
  assert.deepEqual(requests, []);
  enter('120'); enter('42'); go.onclick();
  assert.deepEqual(requests, [120]);
  pager.update(120, 120); finish();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(next.disabled, true);
  assert.equal(input.value, '120');
  input.value = '2';
  const clicked = go.onclick();
  assert.deepEqual(requests, [120, 2]);
  pager.update(2, 120); finish(); await clicked;
  assert.equal(previous.nextElementSibling.textContent, '2 / 120');
});

test('a single page keeps its numeric field, an empty result disables it, and refresh preserves a focused draft page number', () => {
  const pager = controls(() => assert.fail('unexpected page read'));
  pager.update(1, 1);
  assert.equal(pager.go.disabled, false);
  assert.equal(pager.input.disabled, false);
  assert.equal(pager.input.max, '1');
  assert.ok(pager.previous.disabled && pager.next.disabled);
  pager.update(1, 0);
  assert.ok(pager.input.disabled && pager.go.disabled);
  pager.update(2, 5);
  pager.document.activeElement = pager.input;
  pager.input.value = '4';
  pager.update(2, 5);
  assert.equal(pager.input.value, '4');
  pager.update(4, 5);
  assert.equal(pager.previous.nextElementSibling.textContent, '4 / 5');
});

test('the two corpus bars share a pending read, recover the current page on failure and preserve edits', async () => {
  let reads = 0, release;
  const context = vm.createContext({
    page: 1, selected: 'text', activeLanguage: 'language', workspace: 'corpus',
    corpusDisplayedQuery: 'page=1', inlineDrafts: new Map(),
    async search() {
      reads++;
      await new Promise(resolve => { release = resolve; });
      if (reads === 1) throw Error('load failed');
      context.corpusDisplayedQuery = 'page=' + context.page;
    },
  });
  vm.runInContext(corpusTurn, context);
  const failed = context.turnCorpusPage(4);
  await context.turnCorpusPage(2, '.top-jump');
  assert.equal(reads, 1);
  release();
  await assert.rejects(failed, /load failed/);
  assert.equal(context.page, 1);
  const retry = context.turnCorpusPage(4);
  release(); await retry;
  assert.equal(context.page, 4);
  context.inlineDrafts.set('sentence', {});
  await assert.rejects(context.turnCorpusPage(2), /保存/);
  assert.equal(context.page, 4);
  assert.equal(reads, 2);
});
