/* Bookgate 随身读书 · 抽取层
 * 纯前端：EPUB(JSZip) / 文字 PDF(pdf.js) / TXT → [{title, blocks:[...]}]
 * 所有文件只在本机内存里读，不上传。
 *
 * EPUB 章节名优先级（与安卓端 bookgate/extract.py 同一套）：
 * EPUB3 nav.xhtml → NCX navPoint → 章节内首个 h1/h2 → 首行章节标题 → 第 N 节。
 * 文件名（xxx.xhtml）永不作为标题；同章多文件按 nav 锚点合并；封面/版权/目录页剔除。
 */
(function () {
  'use strict';

  const MAX_BYTES = 32 * 1024 * 1024;
  const SCANNED_HINT = '这本是扫描版，没有文字层，暂时读不了；可换 EPUB 版或文字版 PDF';

  function tidy(s) {
    return String(s || '')
      .replace(/\u00a0/g, ' ')
      .replace(/[ \t]+/g, ' ')
      .replace(/\s+$/g, '')
      .trim();
  }

  function looksLikeHeading(s) {
    const at = tidy(s);
    if (!at || at.length > 40) return false;
    if (/[。！？；，、]$/.test(at)) return false;
    if (/^#{1,6}\s+\S/.test(at)) return true;
    return /^(序|前言|自序|引言|导言|楔子|后记|附录|尾声)|^第[一二三四五六七八九十百零〇\d]+[章节回卷部篇讲]|^\d+[.、]\s*\S|^Chapter\s+\d+/i.test(at);
  }

  function normPath(p) {
    const parts = [];
    String(p || '').split('/').forEach((seg) => {
      if (!seg || seg === '.') return;
      if (seg === '..') parts.pop();
      else parts.push(seg);
    });
    return parts.join('/');
  }

  const BLOCK_SEL = 'p,div,h1,h2,h3,h4,h5,h6,li,blockquote,td,figcaption';

  function offsetFor(doc, frag, blocks) {
    const anchor = doc.getElementById(frag) ||
      [...doc.querySelectorAll('a[name]')].find(a => a.getAttribute('name') === frag);
    if (!anchor) return 0;
    // Use the same filtered, merged blocks as sliceBlocks. A wrapping div may
    // contain every anchor in the document without being a text block itself.
    const offset = blocks.findIndex(block => block.elements.some(el =>
      el === anchor || el.contains(anchor) || anchor.contains(el)));
    return Math.max(0, offset);
  }

  /* ---------- EPUB ---------- */
  async function readEpub(file, zipLib) {
    const zip = await zipLib.loadAsync(file);
    const container = zip.file('META-INF/container.xml');
    if (!container) throw new Error('这不是标准 EPUB：缺少 container.xml');
    const cxml = new DOMParser().parseFromString(await container.async('text'), 'application/xml');
    const rootPath = cxml.querySelector('rootfile')?.getAttribute('full-path');
    if (!rootPath) throw new Error('EPUB 缺少 OPF 路径');
    const opfText = await zip.file(rootPath)?.async('text');
    if (!opfText) throw new Error('EPUB 的 OPF 读不到');
    const opf = new DOMParser().parseFromString(opfText, 'application/xml');
    const baseDir = rootPath.includes('/') ? rootPath.slice(0, rootPath.lastIndexOf('/') + 1) : '';

    const items = {};
    let navHref = '', ncxHref = '';
    opf.querySelectorAll('manifest > item').forEach((it) => {
      const id = it.getAttribute('id');
      const href = it.getAttribute('href') || '';
      if (!id) return;
      items[id] = href;
      if (/\bnav\b/.test(it.getAttribute('properties') || '')) navHref = href;
      if ((it.getAttribute('media-type') || '') === 'application/x-dtbncx+xml') ncxHref = href;
    });
    const spine = [...opf.querySelectorAll('spine > itemref')]
      .map((r) => items[r.getAttribute('idref')])
      .filter(Boolean)
      .map((h) => normPath(baseDir + h.split('#')[0]));

    const navPath = navHref ? normPath(baseDir + navHref) : '';
    const ncxPath = ncxHref ? normPath(baseDir + ncxHref) : '';
    const tocPaths = new Set([navPath, ncxPath].filter(Boolean));

    // 目录项：nav 优先，NCX 兜底；level 从 <ol> 嵌套深度来
    let entries = [];
    if (navPath && zip.file(navPath)) {
      const markup = await zip.file(navPath).async('text');
      const navDoc = new DOMParser().parseFromString(markup, 'text/html');
      let nav = [...navDoc.querySelectorAll('nav')].find((n) =>
        /(^|\s)toc(\s|$)/.test(n.getAttribute('epub:type') || '') || /(^|\s)toc(\s|$)/.test(n.getAttribute('type') || ''));
      if (!nav) nav = navDoc.querySelector('nav') || navDoc.body;
      const navBase = navPath.includes('/') ? navPath.slice(0, navPath.lastIndexOf('/') + 1) : '';
      const walk = (ol, depth) => {
        [...ol.children].forEach((li) => {
          if (li.tagName !== 'LI') return;
          const a = [...li.children].find((c) => c.tagName === 'A' && c.getAttribute('href'));
          if (a) {
            const parts = a.getAttribute('href').split('#');
            entries.push({ level: depth, title: tidy(a.textContent), file: normPath(navBase + parts[0]), frag: parts[1] || '' });
          }
          [...li.children].forEach((c) => { if (c.tagName === 'OL') walk(c, depth + 1); });
        });
      };
      const firstOl = nav.querySelector('ol');
      if (firstOl) walk(firstOl, 1);
    }
    if (!entries.length && ncxPath && zip.file(ncxPath)) {
      const markup = await zip.file(ncxPath).async('text');
      const ncxDoc = new DOMParser().parseFromString(markup, 'application/xml');
      const ncxBase = ncxPath.includes('/') ? ncxPath.slice(0, ncxPath.lastIndexOf('/') + 1) : '';
      const walk = (node, depth) => {
        [...node.children].forEach((np) => {
          if (!/navPoint$/i.test(np.tagName)) return;
          const label = [...np.children].find((c) => /navLabel$/i.test(c.tagName));
          const content = [...np.children].find((c) => /content$/i.test(c.tagName));
          const title = tidy(label ? label.textContent : '');
          const src = content ? content.getAttribute('src') || '' : '';
          if (title && src) {
            const parts = src.split('#');
            entries.push({ level: depth, title, file: normPath(ncxBase + parts[0]), frag: parts[1] || '' });
          }
          walk(np, depth + 1);
        });
      };
      const navMap = [...ncxDoc.documentElement.children].find((c) => /navMap$/i.test(c.tagName));
      if (navMap) walk(navMap, 1);
    }
    if (entries.length) {
      const base = Math.min(...entries.map((e) => e.level));
      entries.forEach((e) => { e.level = e.level - base + 1; });
    }

    const parsed = {};
    async function docOf(path) {
      if (!parsed[path]) {
        const entry = zip.file(path);
        if (!entry) return null;
        const html = await entry.async('text');
        const doc = new DOMParser().parseFromString(html, 'text/html');
        doc.querySelectorAll('script,style,nav').forEach((n) => n.remove());
        parsed[path] = doc;
      }
      return parsed[path];
    }
    async function blocksOf(path) {
      const doc = await docOf(path);
      if (!doc) return [];
      if (!parsed[path + '#blocks']) {
        const blocks = [];
        doc.querySelectorAll(BLOCK_SEL).forEach((el) => {
          if (el.tagName === 'DIV' && el.querySelector(BLOCK_SEL)) return;
          const t = tidy(el.textContent);
          const head = /^H[1-4]$/.test(el.tagName);
          // Retain short headings for TOC lookup without promoting H5/H6 in
          // the no-TOC fallback.
          if (!t || (t.length === 1 && !/^H[1-6]$/.test(el.tagName))) return;
          blocks.push({ text: t, elements: [el], id: el.id || el.getAttribute('name') || '', head });
        });
        const out = [];
        for (const b of blocks) {
          const previous = out[out.length - 1];
          if (previous && !b.head && !b.id && !previous.head &&
              !/[.!?”"’。！？]$/.test(previous.text) && /^[a-z]/.test(b.text)) {
            previous.text += ' ' + b.text;
            previous.elements.push(...b.elements);
          } else {
            out.push(Object.assign({}, b));
          }
        }
        parsed[path + '#blocks'] = out;
      }
      return parsed[path + '#blocks'];
    }

    const spineIndex = new Map(spine.map((p, i) => [p, i]));
    const resolved = [];
    for (const e of entries) {
      if (!e.file || !spineIndex.has(e.file) || tocPaths.has(e.file)) continue;
      const si = spineIndex.get(e.file);
      let off = 0;
      if (e.frag) {
        const doc = await docOf(e.file);
        if (doc) off = offsetFor(doc, e.frag, await blocksOf(e.file));
      }
      resolved.push({ level: e.level, title: e.title, si, off });
    }
    const deduped = [];
    for (const e of resolved) {
      const last = deduped[deduped.length - 1];
      if (last && last.si === e.si && last.off === e.off && last.title === e.title) continue;
      deduped.push(e);
    }
    deduped.sort((a, b) => (a.si - b.si) || (a.off - b.off));

    async function sliceBlocks(startSi, startOff, endSi, endOff) {
      const out = [];
      for (let si = startSi; si <= endSi; si++) {
        const bl = await blocksOf(spine[si]);
        const lo = si === startSi ? startOff : 0;
        const hi = si === endSi ? endOff : bl.length;
        for (let k = lo; k < Math.max(lo, hi); k++) out.push(bl[k]);
      }
      return out;
    }

    const FRONT_NAME = /(?:^|[\/_-])(?:cover|titlepage|title-page|copyright|imprint|colophon|dedication|toc|nav)(?:[._-]|$)/i;
    const FRONT_TEXT = /版权所有|图书在版编目|\bCIP\b|出版发行|ISBN|copyright|all rights reserved/i;
    function looksFront(path, blocks) {
      if (FRONT_NAME.test(path.split('/').pop())) return true;
      if (!blocks.length) return true;
      const text = blocks.map((b) => b.text).join(' ');
      return text.length < 1500 && FRONT_TEXT.test(text);
    }
    function stripOwnHeading(blocks, title) {
      const out = blocks.slice();
      while (out.length && (out[0].head || /^H[5-6]$/.test(out[0].elements[0].tagName)) && out[0].text.length <= 60 &&
             (out[0].text === title || looksLikeHeading(out[0].text))) {
        out.shift();
      }
      return out;
    }

    const out = [];
    if (deduped.length) {
      const tops = deduped.filter((e) => e.level === 1);
      for (let i = 0; i < tops.length; i++) {
        const t = tops[i];
        let endSi = spine.length - 1, endOff = (await blocksOf(spine[endSi])).length;
        if (i + 1 < tops.length) { endSi = tops[i + 1].si; endOff = tops[i + 1].off; }
        // 与 Android 相同，按顶层部聚合，保留部首正文和子章标题。
        const units = [{ title: t.title, start: [t.si, t.off], end: [endSi, endOff] }];
        for (const unit of units) {
          let blocks = await sliceBlocks(unit.start[0], unit.start[1], unit.end[0], unit.end[1]);
          blocks = stripOwnHeading(blocks, unit.title);
          if (!blocks.length || looksFront(spine[unit.start[0]], blocks)) continue;
          out.push({ title: unit.title, blocks: blocks.map((b) => b.text) });
        }
      }
    }
    if (!out.length) {
      // 没有可用目录：按 spine 走，标题取首个 h1/h2 或首行章节标题，续文件并回上一章
      for (const p of spine) {
        if (tocPaths.has(p) || looksFront(p, await blocksOf(p))) continue;
        const blocks = await blocksOf(p);
        let title = '';
        let rest = blocks;
        if (blocks.length && blocks[0].head && blocks[0].text.length <= 60) {
          title = blocks[0].text;
          rest = blocks.slice(1);
        } else if (blocks.length && looksLikeHeading(blocks[0].text) && blocks[0].text.length <= 60) {
          title = blocks[0].text;
          rest = blocks.slice(1);
        }
        if (out.length && !title) {
          out[out.length - 1].blocks.push(...blocks.map((b) => b.text));
          continue;
        }
        title = title || `第 ${out.length + 1} 节`;
        out.push({ title, blocks: rest.map((b) => b.text) });
      }
      for (let i = out.length - 1; i >= 0; i--) {
        if (out[i].blocks.join('').length < 200) out.splice(i, 1);
      }
    }
    return out;
  }

  /* ---------- PDF（只支持有文字层的；扫描版给中文提示） ---------- */
  async function readPdf(file) {
    const mod = await import('./vendor/pdf.mjs');
    const pdfjs = mod.default || mod;
    if (pdfjs.GlobalWorkerOptions) {
      pdfjs.GlobalWorkerOptions.workerSrc = './vendor/pdf.worker.mjs';
    }
    const buf = await file.arrayBuffer();
    const doc = await pdfjs.getDocument({ data: buf }).promise;
    const out = [];
    let chapter = { title: '第 1 节', blocks: [] };
    let para = '';
    let total = 0;
    const flushPara = () => {
      const t = tidy(para);
      para = '';
      if (t && !/^\d{1,4}$/.test(t)) chapter.blocks.push(t);
    };
    const flushHeading = (t) => {
      const real = chapter.blocks.some((b) => /[。！？.!?]/.test(b));
      if (real) { out.push(chapter); chapter = { title: t, blocks: [] }; return; }
      // 现有块全是页眉/书名这类没句号的短行 → 换掉；空章 → 命名
      chapter = { title: t, blocks: [] };
    };
    for (let p = 1; p <= doc.numPages; p++) {
      const page = await doc.getPage(p);
      const tc = await page.getTextContent();
      // 先拼成本页的行（hasEOL 可能标在最后一段文字上，也可能标在空项上），再按行距中位数定段落边界
      const lines = [];
      let cur = null, baseX = null;
      for (const item of tc.items) {
        if (item.str) {
          if (!cur) {
            if (baseX === null) baseX = item.transform[4];
            cur = { text: '', x: item.transform[4], y: item.transform[5] };
          }
          cur.text += item.str;
        }
        if (item.hasEOL) {
          if (cur && tidy(cur.text)) lines.push(cur);
          cur = null;
        }
      }
      if (cur && tidy(cur.text)) lines.push(cur);
      const gaps = [];
      for (let k = 1; k < lines.length; k++) gaps.push(lines[k - 1].y - lines[k].y);
      const sorted = gaps.slice().sort((a, b) => a - b);
      // 低分位当行距：页眉/章名/页码的大空隙不该把中位数抬上去
      const med = sorted.length ? sorted[Math.floor((sorted.length - 1) * 0.3)] : 0;
      for (let k = 0; k < lines.length; k++) {
        const t = tidy(lines[k].text);
        if (!t || /^\d{1,4}$/.test(t)) continue;
        total += t.length;
        if (looksLikeHeading(t)) { flushPara(); flushHeading(t); continue; }
        if (k && gaps[k - 1] > med * 1.5 && med > 0) flushPara();
        const indented = lines[k].x - baseX > 6;
        if (para && indented && /[.!?。！？”"’']$/.test(para)) flushPara();
        para += (para && /^[A-Za-z0-9]/.test(t) && /[A-Za-z0-9,.;:!?]$/.test(para) ? ' ' : '') + t;
      }
      flushPara();   // 页尾收段，别让下一页的页眉粘进正文尾巴
    }
    flushPara();
    if (total < 20) throw new Error(SCANNED_HINT);
    if (chapter.blocks.length) out.push(chapter);
    return out;
  }

  /* ---------- TXT ---------- */
  function readTxt(text) {
    const raw = String(text || '').replace(/\r\n?/g, '\n');
    const out = [];
    let chapter = { title: '第 1 节', blocks: [] };
    // Split explicit headings even without blank lines. Keep wrapped prose together.
    const numbered = /^(?:第[一二三四五六七八九十百千万两零〇\d]+[章节回卷部篇讲]|Chapter\s+\d+\b|#{1,6}\s+\S)/i;
    for (const paragraph of raw.split(/\n[ \t]*\n/)) {
      const lines = paragraph.split('\n').map(tidy).filter(Boolean);
      let body = [];
      for (const line of lines) {
        const explicit = numbered.test(line) && line.length <= 63;
        const sentence = /[。！？；，、.!?;,][”’」』"']?$/.test(line);
        if (!sentence && (explicit || (lines.length === 1 && chapter.blocks.length >= 3 && looksLikeHeading(line)))) {
          if (body.length) chapter.blocks.push(body.join('\n'));
          if (chapter.blocks.length) out.push(chapter);
          chapter = { title: line, blocks: [] };
          body = [];
        } else {
          body.push(line);
        }
      }
      if (body.length) chapter.blocks.push(body.join('\n'));
    }
    if (chapter.blocks.length) out.push(chapter);
    if (!out.length && raw.trim()) return [{ title: '第 1 节', blocks: [tidy(raw)] }];
    return out;
  }

  /* ---------- 入口 ---------- */
  async function extract(file) {
    if (!file) throw new Error('还没有选文件');
    if (file.size > MAX_BYTES) throw new Error(`文件超过 ${MAX_BYTES / 1024 / 1024} MiB 上限`);
    const name = (file.name || '').toLowerCase();
    if (name.endsWith('.epub')) {
      if (!window.JSZip) throw new Error('JSZip 没加载成功（离线包可能不完整）');
      return { kind: 'epub', chapters: await readEpub(file, window.JSZip) };
    }
    if (name.endsWith('.pdf')) return { kind: 'pdf', chapters: await readPdf(file) };
    if (name.endsWith('.txt')) return { kind: 'txt', chapters: readTxt(await file.text()) };
    throw new Error('只认 .epub / .pdf / .txt');
  }

  window.BookgateExtract = { extract };
})();
