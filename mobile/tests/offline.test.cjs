'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { registerHooks } = require('node:module');
const { readFileSync } = require('node:fs');
const path = require('node:path');

global.window = global;
require('../ios-pwa/study.js');
require('../ios-pwa/extract.js');
require('../ios-pwa/translate.js');

const cs = [{ title: '测试章节', blocks: ['我们在雨天记录水位。'] }];

function studyArgs() {
  const cache = new Map();
  return {
    cs, project: '观察降水', tick() {}, stop: () => false,
    get: key => cache.get(key),
    put: (key, value) => cache.set(key, value),
    call: async () => assert.fail('unexpected request'),
  };
}

test('pause during a cache lookup prevents the first request', async () => {
  let paused = false;
  let requests = 0;
  await assert.rejects(Study.study({
    ...studyArgs(),
    stop: () => paused,
    get() { paused = true; },
    call() { requests++; return '{}'; },
  }), /已暂停/);
  assert.equal(requests, 0);
});

test('pause during a malformed reply prevents a paid retry', async () => {
  let requests = 0;
  await assert.rejects(Study.study({
    ...studyArgs(),
    stop: () => requests > 0,
    call() { requests++; return 'invalid'; },
  }), /已暂停/);
  assert.equal(requests, 1);
});

test('a failed worker stops pending requests and preserves the first error', async () => {
  let requests = 0;
  await assert.rejects(Study.study({
    ...studyArgs(), cs: [...cs, ...cs],
    async get(key) {
      if (key === 'part:0') throw Error('存储不足');
      await new Promise(resolve => setImmediate(resolve));
    },
    call() { requests++; return '{}'; },
  }), /存储不足/);
  assert.equal(requests, 0);
});

test('a valid in-flight reply is saved and reused after pause', async () => {
  const args = studyArgs();
  let paused = false;
  args.stop = () => paused;
  args.call = () => {
    paused = true;
    return JSON.stringify({ claim: '记录水位', choice: 1 });
  };
  await assert.rejects(Study.study(args), /已暂停/);
  assert.equal(args.get('part:0').quote, cs[0].blocks[0]);
  paused = false;
  args.call = stage => { throw Error(stage); };
  await assert.rejects(Study.study(args), /全书归纳/);
});

test('PDF text on EOL items and empty EOL markers both preserve the line', async t => {
  const hooks = registerHooks({
    load(url, context, next) {
      if (!url.endsWith('/vendor/pdf.mjs')) return next(url, context);
      return {
        format: 'module', shortCircuit: true,
        source: `
          const items = ['第一段的', '末尾也有正文。', '第二段也要完整保留。', '']
            .map((str, i) => ({str, hasEOL: i % 2 === 1, transform: [1,0,0,1,0,100-i]}));
          const page = { getTextContent: () => ({items}) };
          export const getDocument = () => ({promise: {numPages: 1, getPage: () => page}});
        `,
      };
    },
  });
  t.after(() => hooks.deregister());
  const result = await BookgateExtract.extract({ name: 'test.pdf', size: 1, arrayBuffer() {} });
  assert.equal(result.chapters[0].blocks.join(''), '第一段的末尾也有正文。第二段也要完整保留。');
});

test('TXT keeps the first title and separates short chapters with single line breaks', async () => {
  const file = { name: 'test.TXT', size: 100, text: () => '第一章 起点\r\n甲段。\r\nChapter 2 explains why it stayed closed.\r\n第二章\r\n乙段。' };
  assert.deepEqual((await BookgateExtract.extract(file)).chapters, [
    { title: '第一章 起点', blocks: ['甲段。\nChapter 2 explains why it stayed closed.'] },
    { title: '第二章', blocks: ['乙段。'] },
  ]);
});

test('import rejects oversized files before reading', async () => {
  await assert.rejects(BookgateExtract.extract({ name: 'big.txt', size: 32 * 1024 ** 2 + 1 }), /MiB/);
});

test('translation rejects changed numbers in a single paragraph in both directions', () => {
  const en = 'We counted 12 red and 15 blue boxes.';
  const zh = '我们数了12个红箱和15个蓝箱。';
  for (const [source, target, direction] of [[en, zh, 'en2zh'], [zh, en, 'zh2en']]) {
    assert.deepEqual(BookgateTranslate.check([source], target, {}, direction), []);
    const errors = BookgateTranslate.check([source], target.replace('12', '120'), {}, direction);
    assert.match(errors.join(), /数字/);
  }
});

test('numeric grouping, decades and decimals survive translation', () => {
  const version = 'We installed version 1.2.3 on 3 devices.';
  assert.match(BookgateTranslate.check([version], '我们在3台设备上安装了1.2版。').join(), /数字/);
  assert.deepEqual(BookgateTranslate.check([version], '我们在3台设备上安装了1.2.3版。'), []);
  const figure = 'We compare the results in Fig.5.';
  const reference = '我们比较图5中的结果。';
  assert.deepEqual(BookgateTranslate.check([figure], reference), []);
  assert.deepEqual(BookgateTranslate.check([reference], figure, {}, 'zh2en'), []);
  const decade = 'We built this house in the 1950s.';
  const period = '我们在20世纪50年代建造了这所房子。';
  assert.deepEqual(BookgateTranslate.check([decade], period), []);
  assert.deepEqual(BookgateTranslate.check([period], decade, {}, 'zh2en'), []);
  const en = 'We counted 1,200 boxes weighing 2.5 tons.';
  assert.deepEqual(BookgateTranslate.check([en.replace('2.5', '.5')], '我们数了1200个箱子，重0.5吨。'), []);
  const zh = '我们数了1200个箱子，重2.5吨。';
  assert.deepEqual(BookgateTranslate.check([zh], en, {}, 'zh2en'), []);
  assert.deepEqual(BookgateTranslate.check([en], zh, {}, 'en2zh'), []);
});

test('published and Android reader assets match', () => {
  for (const file of ['index.html', 'extract.js', 'reader.js', 'study.js', 'translate.js', 'sw.js']) {
    const read = dir => readFileSync(path.resolve(__dirname, dir, file), 'utf8');
    assert.equal(read('../../docs'), read('../ios-pwa'), file);
  }
});

test('EPUB fragment offsets follow extracted blocks inside a wrapper after line merging', async t => {
  // Only model the DOM queries used by the EPUB importer.
  const element = (tagName, textContent, attrs = {}) => ({
    tagName, textContent, id: attrs.id, getAttribute: key => attrs[key], contains: () => false,
  });
  const headings = ['起点', '终'].map((title, i) => element(i ? 'H5' : 'H1', title, { id: 'h' + i }));
  const wrapper = {
    tagName: 'DIV', querySelector: () => headings[0], contains: () => true,
  };
  const blocks = [wrapper, headings[0], element('P', 'A line'), element('P', 'continues.'),
                  headings[1], element('P', '最后一段。')];
  const nav = {
    children: headings.map((heading, i) => ({
      tagName: 'LI', children: [element('A', heading.textContent, { href: 'text.xhtml#h' + i })],
    })),
  };
  let spine = ['body'];
  const documents = {
    'META-INF/container.xml': { querySelector: () => element('rootfile', '', { 'full-path': 'book.opf' }) },
    'book.opf': { querySelectorAll: selector => selector.startsWith('manifest') ? [
      element('item', '', { id: 'nav', properties: 'nav', href: 'nav.xhtml' }),
      element('item', '', { id: 'body', href: 'text.xhtml' }),
          element('item', '', { id: 'start', href: 'start.xhtml' }),
      element('item', '', { id: 'end', href: 'end.xhtml' }),
    ] : spine.map(idref => element('itemref', '', { idref })) },
    'nav.xhtml': { querySelectorAll: () => [], querySelector: () => null, body: { querySelector: () => nav } },
    'text.xhtml': {
      getElementById: id => headings.find(h => h.getAttribute('id') === id),
      querySelectorAll: selector => selector === 'script,style,nav' ? [] : blocks,
    },
  };
  global.JSZip = { loadAsync: () => ({ file: name => ({ async: () => name }) }) };
  global.DOMParser = class { parseFromString(name) { return documents[name]; } };
  t.after(() => { delete global.JSZip; delete global.DOMParser; });
  const result = await BookgateExtract.extract({ name: 'test.epub', size: 1 });
  assert.deepEqual(result.chapters, [
    { title: '起点', blocks: ['A line continues.'] },
    { title: '终', blocks: ['最后一段。'] },
  ]);

  // With no matching TOC, a minor heading should stay in the preceding chapter.
  spine = ['start', 'end'];
  const page = content => ({
    querySelectorAll: selector => selector === 'script,style,nav' ? [] : content,
  });
  documents['start.xhtml'] = page([element('H1', '开头'), element('P', '正文。'.repeat(80))]);
  documents['end.xhtml'] = page([element('H5', '小节'), element('P', '续文。')]);
  const fallback = await BookgateExtract.extract({ name: 'fallback.epub', size: 1 });
  assert.deepEqual(fallback.chapters[0].blocks.slice(-2), ['小节', '续文。']);
});

test('a single heading-like line still imports as text', async () => {
  const file = { name: 'one.txt', size: 25, text: () => '第一章的笔记' };
  assert.deepEqual((await BookgateExtract.extract(file)).chapters[0].blocks, ['第一章的笔记']);
});

test('written Chinese numbers can still match an English source', () => {
  assert.deepEqual(BookgateTranslate.check(['We counted 12 boxes.'], '我们数了十二个箱子。'), []);
});
