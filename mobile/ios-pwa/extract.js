/* Bookgate 随身读书 · 抽取层
 * 纯前端：EPUB(JSZip) / 文字 PDF(pdf.js) / TXT → [{title, blocks:[...]}]
 * 所有文件只在本机内存里读，不上传。
 */
(function () {
  'use strict';

  const MAX_BYTES = 32 * 1024 * 1024;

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
    const manifest = {};
    opf.querySelectorAll('manifest > item').forEach((it) => {
      manifest[it.getAttribute('id')] = it.getAttribute('href');
    });
    const spine = [...opf.querySelectorAll('spine > itemref')]
      .map((r) => manifest[r.getAttribute('idref')])
      .filter(Boolean);

    const out = [];
    for (const href of spine) {
      const path = baseDir + href.split('#')[0];
      const entry = zip.file(path);
      if (!entry) continue;
      const html = await entry.async('text');
      const doc = new DOMParser().parseFromString(html, 'text/html');
      doc.querySelectorAll('script,style,nav').forEach((n) => n.remove());
      const blocks = [];
      let title = '';
      doc.querySelectorAll('h1,h2,h3,h4,p,li,blockquote').forEach((el) => {
        const t = tidy(el.textContent);
        if (!t) return;
        if (!title && /^h[1-4]$/i.test(el.tagName) && t.length <= 60) title = t;
        blocks.push(t);
      });
      if (!title && blocks.length) title = blocks[0].slice(0, 24);
      if (blocks.length) out.push({ title: title || `第 ${out.length + 1} 节`, blocks });
    }
    return out;
  }

  /* ---------- PDF（只支持有文字层的） ---------- */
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
    for (let p = 1; p <= doc.numPages; p++) {
      const page = await doc.getPage(p);
      const tc = await page.getTextContent();
      const lines = [];
      let cur = '';
      for (const item of tc.items) {
        cur += item.str;
        if (item.hasEOL) {
          if (tidy(cur)) lines.push(tidy(cur));
          cur = '';
        }
      }
      if (tidy(cur)) lines.push(tidy(cur));
      for (const line of lines) {
        if (looksLikeHeading(line) && chapter.blocks.length >= 3) {
          out.push(chapter);
          chapter = { title: line, blocks: [] };
          continue;
        }
        chapter.blocks.push(line);
      }
    }
    if (chapter.blocks.length) out.push(chapter);
    return out;
  }

  /* ---------- TXT ---------- */
  function readTxt(text) {
    const raw = String(text || '').replace(/\r\n?/g, '\n');
    const paras = raw.split(/\n{2,}/).map(tidy).filter(Boolean);
    const out = [];
    let chapter = { title: '第 1 节', blocks: [] };
    for (const p of paras) {
      if (looksLikeHeading(p) && chapter.blocks.length >= 3) {
        out.push(chapter);
        chapter = { title: p, blocks: [] };
        continue;
      }
      chapter.blocks.push(p);
    }
    if (chapter.blocks.length) out.push(chapter);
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
