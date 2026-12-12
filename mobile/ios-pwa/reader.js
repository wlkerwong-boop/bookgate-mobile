/* Bookgate 随身读书 · 交互层
 * 章节 / 笔记 / 导图在本机完成；短段翻译直连用户选择的模型接口。
 */
(function () {
  'use strict';

  const $ = (s) => document.querySelector(s);
  const statusEl = $('#status');
  const bookEl = $('#book');
  const titleEl = $('#title');
  const resultEl = $('#result');
  const fileEl = $('#file');
  const offlineEl = $('#offline');

  let book = null;        // {name, kind, chapters}
  let view = 'chapters';

  const setStatus = (t) => { statusEl.textContent = t; };

  /* ---------- 视图 ---------- */
  function render() {
    if (!book) return;
    resultEl.innerHTML = '';
    if (view === 'chapters') renderChapters();
    if (view === 'notes') renderNotes();
    if (view === 'translate') renderTranslate();
    if (view === 'map') renderMap();
  }

  function renderChapters() {
    book.chapters.forEach((ch, i) => {
      const d = document.createElement('details');
      d.className = 'chapter';
      if (i < 2) d.open = true;
      const s = document.createElement('summary');
      s.textContent = `${i + 1}. ${ch.title}（${ch.blocks.length} 段）`;
      d.appendChild(s);
      ch.blocks.forEach((b) => {
        const p = document.createElement('p');
        p.textContent = b;
        d.appendChild(p);
      });
      resultEl.appendChild(d);
    });
  }

  function renderNotes() {
    const wrap = document.createElement('div');
    wrap.innerHTML = `
      <label for="project">这轮笔记连到哪个项目（必填）</label>
      <input id="project" placeholder="例如：社区读书会 / 自己的写作计划">
      <label for="focus">这轮想弄明白什么（选填）</label>
      <input id="focus" placeholder="例如：作者怎么论证一个观点">
      <button class="primary" id="makeNotes" style="width:100%">生成本书笔记</button>
      <pre id="notesOut" hidden></pre>`;
    resultEl.appendChild(wrap);

    $('#makeNotes').addEventListener('click', () => {
      const project = ($('#project').value || '').trim();
      const focus = ($('#focus').value || '').trim();
      if (!project) { setStatus('笔记要连到一个项目：请先填项目名（桌面版同一条规矩）。'); $('#project').focus(); return; }
      const md = buildNotes(project, focus);
      const out = $('#notesOut');
      out.hidden = false;
      out.textContent = md;
      setStatus('笔记已按「提取 → 连接 → 转化」三段生成，在本机，可复制或下载。');
      const btn = document.createElement('button');
      btn.textContent = '下载笔记（.md）';
      btn.addEventListener('click', () => download(`${book.name.replace(/\.[^.]+$/, '')}-读书笔记.md`, md));
      out.after(btn);
    });
  }

  function renderTranslate() {
    const wrap = document.createElement('div');
    wrap.className = 'translate-form';
    wrap.innerHTML = `
      <label for="direction">翻译方向</label>
      <select id="direction"><option value="en2zh">英文 → 中文</option><option value="zh2en">中文 → 英文</option></select>
      <button id="loadFirst" type="button">带入首个正文段落</button>
      <label for="source">原文（最多 5,500 字符、40 段、1,800 词）</label>
      <textarea id="source" rows="8"></textarea>
      <label for="terms">术语表（选填，每行「原词=固定译法」）</label>
      <textarea id="terms" rows="2"></textarea>
      <details class="model-settings"><summary>模型设置 · 翻译需要联网</summary>
        <label for="baseUrl">OpenAI 兼容接口</label>
        <input id="baseUrl" value="https://api.deepseek.com/v1" inputmode="url" autocomplete="off">
        <label for="model">模型</label>
        <input id="model" value="deepseek-chat" autocomplete="off">
        <label for="apiKey">API key（本机 Ollama 可留空）</label>
        <input id="apiKey" type="password" autocomplete="off">
        <small>Key 只保留在当前页面内存，不写入存储、不进入日志。默认直连 DeepSeek；本机验收可填 http://127.0.0.1:11434/v1 和 qwen2.5:1.5b。</small>
      </details>
      <button class="primary" id="runTranslation">翻译并过机械闸门</button>
      <pre id="translationOut" hidden></pre>`;
    resultEl.appendChild(wrap);

    $('#loadFirst').addEventListener('click', () => {
      const blocks = book.chapters.flatMap((ch) => ch.blocks);
      const at = blocks.length > 1 && blocks[0].length < 80 && !/[。！？.!?，,]/.test(blocks[0]) ? 1 : 0;
      $('#source').value = (blocks[at] || '').slice(0, 5500);
      setStatus('已带入首个正文段落；请确认方向后翻译。');
    });

    $('#runTranslation').addEventListener('click', async () => {
      const button = $('#runTranslation');
      button.disabled = true;
      $('#translationOut').hidden = true;
      resultEl.querySelectorAll('.translation-actions').forEach((el) => el.remove());
      setStatus('正在请求模型并检查译文，原文只发往你填写的模型接口…');
      try {
        const result = await window.BookgateTranslate.run({
          source: $('#source').value,
          direction: $('#direction').value,
          terms: $('#terms').value,
          baseUrl: $('#baseUrl').value,
          model: $('#model').value,
          key: $('#apiKey').value,
        });
        const out = $('#translationOut');
        out.hidden = false;
        out.textContent = result.text;
        setStatus(`译文已通过机械闸门（${result.paragraphs} 段）。`);
        const actions = document.createElement('div');
        actions.className = 'translation-actions';
        const btn = document.createElement('button');
        btn.textContent = '下载译文（.md）';
        btn.addEventListener('click', () => download(`${book.name.replace(/\.[^.]+$/, '')}-译文.md`, result.text));
        actions.appendChild(btn);
        out.after(actions);
      } catch (e) {
        setStatus(e.message || String(e));
      } finally {
        button.disabled = false;
      }
    });
  }

  function buildNotes(project, focus) {
    const lines = [`# ${book.name} · 读书笔记`, '', `- 连接项目：${project}`];
    if (focus) lines.push(`- 本轮焦点：${focus}`);
    lines.push('', '## 一、提取（书里到底说了什么）', '');
    book.chapters.slice(0, 6).forEach((ch, i) => {
      const first = ch.blocks.slice(0, 2).join(' ');
      lines.push(`${i + 1}. **${ch.title}** — ${first.slice(0, 90)}${first.length > 90 ? '…' : ''}`);
    });
    lines.push('', '## 二、连接（和我的项目怎么接上）', '');
    lines.push(`- 可以直接借用的做法：（写出本书里对你「${project}」最有用的一条）`);
    lines.push('- 需要改造的部分：（哪一条套到你的项目会走样，为什么）');
    lines.push('', '## 三、转化（下一步做什么）', '');
    lines.push('- 本周一个动作：');
    lines.push('- 判定做成的证据：');
    lines.push('', '> 骨架由本机按书的结构生成，判断与取舍留给你自己。');
    return lines.join('\n');
  }

  function renderMap() {
    const chapters = book.chapters.slice(0, 9);
    const W = 760, rowH = 54, pad = 24;
    const H = pad * 2 + rowH * (chapters.length + 1);
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    svg.setAttribute('width', '100%');
    svg.setAttribute('role', 'img');
    svg.setAttribute('aria-label', '全书导图');

    const rootX = pad, rootY = pad + rowH / 2;
    const mk = (tag, attrs, text) => {
      const el = document.createElementNS(ns, tag);
      Object.entries(attrs).forEach(([k, v]) => el.setAttribute(k, v));
      if (text) el.textContent = text;
      return el;
    };
    const root = mk('rect', { x: rootX, y: rootY - 18, width: 150, height: 36, rx: 8, fill: '#173d39' });
    svg.appendChild(root);
    svg.appendChild(mk('text', { x: rootX + 12, y: rootY + 6, fill: '#fff9e7', 'font-size': 15 }, short(book.name, 12)));

    chapters.forEach((ch, i) => {
      const y = pad + rowH * (i + 1) + rowH / 2;
      svg.appendChild(mk('path', { d: `M ${rootX + 150} ${rootY} C ${rootX + 210} ${rootY}, ${rootX + 210} ${y}, ${rootX + 260} ${y}`, stroke: '#87a198', fill: 'none', 'stroke-width': 2 }));
      svg.appendChild(mk('rect', { x: 260, y: y - 17, width: 300, height: 34, rx: 7, fill: '#fbf7f0', stroke: '#cdd2c7' }));
      svg.appendChild(mk('text', { x: 272, y: y + 5, fill: '#1c3631', 'font-size': 14 }, `${i + 1}. ${short(ch.title, 16)}`));
      const hook = ch.blocks[0] || '';
      svg.appendChild(mk('path', { d: `M 560 ${y} h 26`, stroke: '#87a198', 'stroke-width': 2 }));
      svg.appendChild(mk('text', { x: 592, y: y + 5, fill: '#53625a', 'font-size': 12 }, short(hook, 18)));
    });

    const box = document.createElement('div');
    box.className = 'map-scroll';
    box.appendChild(svg);
    resultEl.appendChild(box);
    setStatus(`导图已按 ${chapters.length} 个章节在本机画好（合图跟随缩放，可横向滑动）。`);
  }

  function short(s, n) {
    s = String(s || '').replace(/\s+/g, ' ').trim();
    return s.length > n ? s.slice(0, n) + '…' : s;
  }

  function download(name, text) {
    const blob = new Blob([text], { type: 'text/markdown;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  }

  /* ---------- 选文件 ---------- */
  fileEl.addEventListener('change', async () => {
    const f = fileEl.files && fileEl.files[0];
    if (!f || !window.BookgateExtract) return;
    setStatus(`正在本机读取 ${f.name}…`);
    try {
      const res = await window.BookgateExtract.extract(f);
      if (!res.chapters.length) throw new Error('没抽出内容：可能是扫描版 PDF（没有文字层）');
      book = { name: f.name, kind: res.kind, chapters: res.chapters };
      titleEl.textContent = f.name;
      bookEl.hidden = false;
      render();
      setStatus(`已抽出 ${res.chapters.length} 节、${res.chapters.reduce((n, c) => n + c.blocks.length, 0)} 段（${res.kind.toUpperCase()}）。文件没有离开本机。`);
    } catch (e) {
      setStatus(`读不了：${e.message || e}`);
    }
  });

  /* ---------- 视图切换 ---------- */
  document.querySelectorAll('[data-view]').forEach((btn) => {
    btn.addEventListener('click', () => {
      view = btn.dataset.view;
      document.querySelectorAll('[data-view]').forEach((b) => b.setAttribute('aria-pressed', String(b === btn)));
      if (!book) { setStatus('先选一本书，再看这一页。'); return; }
      render();
    });
  });

  /* ---------- 离线 ---------- */
  function paintOffline() {
    offlineEl.textContent = navigator.onLine ? '随身读书 · 在线' : '随身读书 · 离线可用';
  }
  window.addEventListener('online', paintOffline);
  window.addEventListener('offline', paintOffline);
  paintOffline();

  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('./sw.js').then(() => {
      if (navigator.serviceWorker.controller || sessionStorage.getItem('bg-sw')) {
        offlineEl.textContent = navigator.onLine ? '随身读书 · 离线可用' : '随身读书 · 离线可用';
      }
      sessionStorage.setItem('bg-sw', '1');
    }).catch(() => {});
  }
})();
