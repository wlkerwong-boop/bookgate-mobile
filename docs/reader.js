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
  let sourceIndex = null;   // 锚点索引（提取与导图共用）
  let extractionBook = null;
  let structure = null;     // 归纳结构（笔记与导图的单一事实源）
  let collapsed = new Set();

  const notesKey = () => 'bg-booknotes:' + book.digest;

  function restoreNotes() {
    try {
      const raw = localStorage.getItem(notesKey());
      if (!raw) return;
      const saved = JSON.parse(raw);
      if (saved && saved.extraction) {
        extractionBook = saved.extraction;
        structure = saved.structure;
      }
    } catch (e) { /* 缓存损坏就重跑 */ }
  }

  function publishNotes() {
    if (!extractionBook) return false;
    const payload = JSON.stringify({ schema_version: 1, extraction: extractionBook, structure });
    try {

      localStorage.setItem(notesKey(), payload);
      return true;
    } catch (e) { return false; }
  }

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
    if (structure && extractionBook) {
      // 同源：笔记直接由归纳 JSON 生成，与导图读同一份数据。
      const lines = [`# ${book.name} · 读书笔记`, '', `- 连接项目：${project}`];
      if (focus) lines.push(`- 本轮焦点：${focus}`);
      lines.push('', '## 一、全书思维导图（与导图同源，改数据两处同步）', '');
      lines.push(`**${structure.book_title}：${structure.thesis}**`, '');
      structure.branches.forEach((branch) => {
        lines.push(`- **${branch.name}**（涉及 ${branch.chapters.length} 章）`);
        branch.nodes.forEach((node) => {
          lines.push(`  - ${node.label}（${node.kind}）`);
          (node.leaves || []).forEach((leaf) => lines.push(`    - ${leaf.label}（${leaf.kind}）`));
        });
      });
      lines.push('', '## 二、连接（和我的项目怎么接上）', '');
      lines.push(`- 可以直接借用的做法：（写出本书里对你「${project}」最有用的一条）`);
      lines.push('- 需要改造的部分：（哪一条套到你的项目会走样，为什么）');
      lines.push('', '## 三、转化（下一步做什么）', '');
      lines.push('- 本周一个动作：');
      lines.push('- 判定做成的证据：');
      lines.push('', '> 骨架由本机按归纳 JSON 生成，判断与取舍留给你自己。');
      return lines.join('\n');
    }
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
    if (!window.BookgateMap) {
      setStatus('归纳模块没加载成功（离线包可能不完整），请联网刷新一次。');
      return;
    }
    if (!sourceIndex) {
      sourceIndex = window.BookgateMap.buildSourceIndex(book.name.replace(/\.[^.]+$/, ''), book.chapters);
    }
    if (structure) {
      renderInducedMap();
      return;
    }
    const wrap = document.createElement('div');
    wrap.innerHTML = `
      <p>导图按「通读 → 归纳 → 成图」正经做：先把每章材料提出来（带锚点），再全书聚类成 4–7 条主题分支和跨连接，机器五闸过了才出图。笔记与导图同源同一份 JSON。</p>
      <details class="model-settings" open><summary>模型设置 · 归纳需要联网直连</summary>
        <label for="mapBaseUrl">OpenAI 兼容接口</label>
        <input id="mapBaseUrl" value="https://api.deepseek.com/v1" inputmode="url" autocomplete="off">
        <label for="mapModel">模型</label>
        <input id="mapModel" value="deepseek-chat" autocomplete="off">
        <label for="mapKey">API key（只留当前页面内存，不写存储不进日志）</label>
        <input id="mapKey" type="password" autocomplete="off">
      </details>
      <button id="extractAll">① 逐章提取（通读全书）</button>
      <button class="primary" id="induceMap" style="width:100%">② 归纳成图</button>
      <pre id="mapProgress" hidden></pre>`;
    resultEl.appendChild(wrap);
    const progress = (done, total, title, ok) => {
      const el = $('#mapProgress');
      el.hidden = false;
      el.textContent += `第 ${done}/${total} 章 ${ok ? '✓' : '✗'} 《${title}》\n`;
    };
    const complete = (prompt) => window.BookgateTranslate.complete(
      $('#mapBaseUrl').value, $('#mapKey').value.trim(), $('#mapModel').value.trim(), prompt);
    $('#extractAll').addEventListener('click', async () => {
      const button = $('#extractAll');
      button.disabled = true;
      try {
        if (!$('#mapKey').value.trim()) {
          setStatus('请填写自己的 DeepSeek key，再继续逐章提取。');
          return;
        }
        setStatus('正在逐章提取（通读全书），出处与引文逐字校验…');
        $('#mapProgress').hidden = false;
        $('#mapProgress').textContent = '';
        const activeBook = book;
        const extracted = await window.BookgateMap.runExtraction(sourceIndex, complete, progress);
        if (book !== activeBook) return;
        extractionBook = extracted;
        structure = null;
        if (!publishNotes()) return setStatus("提取完成，本机空间不足或禁止保存，请在关闭前成图并导出。");
        setStatus(`逐章提取完成：${extractionBook.chapters.length} 章，成果已存本机（笔记与导图共用）。`);
      } catch (e) {
        setStatus(e.message || String(e));
      } finally {
        button.disabled = false;
      }
    });
    $('#induceMap').addEventListener('click', async () => {
      const button = $('#induceMap');
      button.disabled = true;
      try {
        if (!$('#mapKey').value.trim()) {
          setStatus('请填写自己的 DeepSeek key，再继续全书归纳。');
          return;
        }
        if (!extractionBook) {
          setStatus('先做「① 逐章提取」，再归纳成图。');
          return;
        }
        setStatus('正在归纳全书：主题聚类、跨连接与五闸校验，通过才成图…');
        const activeBook = book;
        const outcome = await window.BookgateMap.induce(extractionBook, sourceIndex, complete);
        if (activeBook !== book) return;
        structure = window.BookgateMap.decorateSources(outcome.structure, sourceIndex);
        structure.titleDisplay = structure.book_title + '\n' + structure.thesis;
        structure.report = outcome.report;
        const saved = publishNotes();
        collapsed = new Set();
        render();
        if (!saved) return setStatus("导图未保存，请立即导出 JSON。");
        setStatus(`归纳完成：「${structure.thesis}」，${structure.branches.length} 条主题分支、${structure.connections.length} 条跨连接。`);
      } catch (e) {
        setStatus(e.message || String(e));
      } finally {
        button.disabled = false;
      }
    });
  }

  function renderInducedMap() {
    const wrap = document.createElement('div');
    resultEl.appendChild(wrap);

    const chips = document.createElement('div');
    chips.className = 'zoom';
    chips.style.flexWrap = 'wrap';
    wrap.appendChild(chips);

    const controls = document.createElement('div');
    controls.className = 'zoom';
    controls.innerHTML = '<button id="expandAll">全部展开</button><button id="collapseAll">全部折叠</button>'
      + '<button id="showCoverage">覆盖核对表</button><button id="exportNotes">导出同源 JSON</button>'
      + '<button id="reinduce">重新归纳</button>';
    wrap.appendChild(controls);

    const panel = document.createElement('pre');
    panel.hidden = true;
    panel.className = 'source-panel';
    wrap.appendChild(panel);

    const box = document.createElement('div');
    box.className = 'map-scroll';
    wrap.appendChild(box);

    const paint = () => {
      chips.innerHTML = '';
      structure.branches.forEach((branch) => {
        const chip = document.createElement('button');
        const isClosed = collapsed.has(branch.id);
        chip.textContent = `${isClosed ? '▸' : '▾'} ${branch.name}（${branch.chapters.length} 章）`;
        chip.setAttribute('aria-pressed', String(!isClosed));
        chip.addEventListener('click', () => {
          if (isClosed) collapsed.delete(branch.id);
          else collapsed.add(branch.id);
          paint();
        });
        chips.appendChild(chip);
      });
      box.innerHTML = '';
      const { svg } = window.BookgateMap.renderSvg(structure, sourceIndex, collapsed, showNodeSource);
      box.appendChild(svg);
    };

    const showNodeSource = (nodeId) => {
      const find = (nodes) => {
        for (const n of nodes) {
          if (n.node_id === nodeId) return n;
          const hit = find(n.leaves || []);
          if (hit) return hit;
        }
        return null;
      };
      let node = null;
      for (const b of structure.branches) {
        if (b.id === nodeId) node = { label: b.name, kind: 'theme', sources: [] };
        const hit = find(b.nodes);
        if (hit) node = hit;
      }
      panel.hidden = false;
      if (!node) {
        panel.textContent = '没有找到这个节点的信息。';
        return;
      }
      const lines = [`【${node.kind}】${node.label}`, '原文出处：'];
      (node.sources || []).forEach((s, i) => {
        lines.push(`${i + 1}．《${s.chapter_title}》` +
          (s.block_index ? ` · 第 ${s.block_index} 段` : '') +
          (s.page ? ` · 第 ${s.page} 页` : ''));
        if (s.excerpt) lines.push('　' + s.excerpt.slice(0, 220));
      });
      panel.textContent = lines.join('\n');
      panel.scrollIntoView({ block: 'nearest' });
    };

    $('#expandAll').addEventListener('click', () => { collapsed = new Set(); paint(); });
    $('#collapseAll').addEventListener('click', () => {
      collapsed = new Set(structure.branches.map((b) => b.id));
      paint();
    });
    $('#showCoverage').addEventListener('click', () => {
      const rows = (structure.report && structure.report.coverage) || [];
      panel.hidden = false;
      panel.textContent = rows.length
        ? '覆盖核对表（每章都进图才算过）\n' + rows.map((r) =>
            `${r.covered ? '✓' : '✗'} 《${r.title}》引用 ${r.citations.length} 处`).join('\n')
        : '这本书还没有覆盖核对表。';
    });
    $('#exportNotes').addEventListener('click', () => {
      download(book.name.replace(/\.[^.]+$/, '') + '-book-notes.json',
        JSON.stringify({ schema_version: 1, extraction: extractionBook, structure }, null, 1));
    });
    $('#reinduce').addEventListener('click', () => {
      structure = null;
      render();
    });
    paint();
    const visibleCount = box.querySelectorAll('[data-node-id]').length;
    setStatus(`导图已按 ${structure.branches.length} 条主题分支画好（点分支折叠/展开，点节点看原文出处，可见节点 ${visibleCount}）。`);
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
      if (!res.chapters.length) throw new Error('这本是扫描版，没有文字层，暂时读不了；可换 EPUB 版或文字版 PDF');
      const digest = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", await f.arrayBuffer())), b => b.toString(16).padStart(2, "0")).join("");
      book = { digest, name: f.name, kind: res.kind, chapters: res.chapters };
      sourceIndex = null;
      extractionBook = null;
      structure = null;
      collapsed = new Set();
      restoreNotes();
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
