#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bookgate.extract —— 从 epub / pdf 里取出"干净的段落"。

偷懒的做法是按行切或按块切，结果是一本书变成 4,000 个碎片或 40 个巨型段落，
两种都会毁掉译文质量：碎片丢上下文，巨段超出模型注意力。

这里的原则：**段落就是段落**——epub 用 block 边界，PDF 用行距与首行缩进还原。
"""
from __future__ import annotations

import json
import os
import re
import zipfile
from html.parser import HTMLParser

LIG = {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "ft", "ﬆ": "st"}
LIG_RE = re.compile("|".join(LIG))


def clean(s: str) -> str:
    s = LIG_RE.sub(lambda m: LIG[m.group(0)], s or "")
    s = s.replace("\u00ad", "").replace("\u200b", "")
    s = re.sub(r"[ \t]+", " ", s)
    return s.strip()


class _Blocks(HTMLParser):
    BLOCK = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "td", "figcaption"}
    SKIP = {"script", "style", "head", "nav"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks: list[str] = []
        self._buf: list[str] = []
        self._skip = 0
        self._in = False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        if tag in self.BLOCK:
            self._flush()
            self._in = True

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        if tag in self.BLOCK:
            self._flush()
            self._in = False

    def handle_data(self, data):
        if self._skip or not self._in:
            return
        if data.strip():
            self._buf.append(data)

    def _flush(self):
        text = clean(" ".join(self._buf))
        if text and len(text) > 1:
            self.blocks.append(text)
        self._buf = []


def html_blocks(markup: str) -> list[str]:
    p = _Blocks()
    p.feed(markup)
    p._flush()
    out = []
    for b in p.blocks:
        if out and not re.search(r"[.!?”\"’。！？」]$", out[-1]) and b[:1].islower():
            out[-1] += " " + b
        else:
            out.append(b)
    return out


def _unquote(s: str) -> str:
    return re.sub(r"%([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), s)


class _NavToc(HTMLParser):
    """EPUB3 nav.xhtml：按 <ol> 嵌套深度取目录层级，标题取 <a> 文本。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.entries: list[dict] = []
        self._depth = 0
        self._in_a = False
        self._href = ""
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "ol":
            self._depth += 1
        elif tag == "a" and self._in_a is False:
            href = dict(attrs).get("href", "")
            if href:
                self._in_a = True
                self._href = href
                self._buf = []

    def handle_endtag(self, tag):
        if tag == "ol":
            self._depth = max(0, self._depth - 1)
        elif tag == "a" and self._in_a:
            title = clean("".join(self._buf))
            file_part, _, frag = self._href.partition("#")
            if title:
                self.entries.append({"level": max(1, self._depth), "title": title,
                                     "file": _unquote(file_part), "frag": frag})
            self._in_a = False

    def handle_data(self, data):
        if self._in_a:
            self._buf.append(data)


def _nav_toc(markup: str, base: str) -> list[dict]:
    """只取 toc 那个 <nav>；epub:type 可能带单双引号或没有前缀。"""
    seg = None
    for m in re.finditer(r"<nav\b[^>]*>", markup, re.I):
        head = m.group(0)
        if re.search(r"epub:type\s*=\s*['\"]toc['\"]", head) or re.search(r"\btype\s*=\s*['\"]toc['\"]", head):
            end = markup.find("</nav>", m.end())
            seg = markup[m.end():end if end > 0 else len(markup)]
            break
    if seg is None:
        m = re.search(r"<nav\b[^>]*>(.*?)</nav>", markup, re.S | re.I)
        seg = m.group(1) if m else markup
    p = _NavToc()
    p.feed(seg)
    for e in p.entries:
        e["file"] = os.path.normpath(os.path.join(base, e["file"])) if e["file"] else ""
    return p.entries


def _ncx_toc(markup: str, base: str) -> list[dict]:
    """NCX navPoint 可能嵌套；每个点的 <navLabel>/<content> 在自己的开标签之后、
    第一个子 <navPoint> 之前，所以开标签处就能拿到标题与链接。"""
    entries: list[dict] = []
    token = re.compile(r"<navPoint\b[^>]*>|</navPoint>", re.I)
    stack: list[int] = []
    pos = 0
    for m in token.finditer(markup):
        if m.group(0).lstrip("/").lower().startswith("<navpoint"):
            stack.append(len(stack) + 1)
            nxt = token.search(markup, m.end())
            head = markup[m.end():nxt.start() if nxt else len(markup)]
            t = re.search(r"<text>(.*?)</text>", head, re.S)
            c = re.search(r"<content\b[^>]*src=\"([^\"]+)\"", head)
            if t and c:
                title = clean(re.sub(r"<[^>]+>", "", t.group(1)))
                file_part, _, frag = _unquote(c.group(1)).partition("#")
                if title:
                    entries.append({"level": len(stack), "title": title,
                                    "file": os.path.normpath(os.path.join(base, file_part)),
                                    "frag": frag})
        elif stack:
            stack.pop()
        pos = m.end()
    return entries


class _EpubBlocks(HTMLParser):
    """正文块，比 html_blocks 多记两样：来源元素 id（nav 锚点定位用）、是不是标题行。"""

    BLOCK = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "td", "figcaption"}
    SKIP = {"script", "style", "head", "nav"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks: list[dict] = []
        self._buf: list[str] = []
        self._skip = 0
        self._in = False
        self._id = ""
        self._head = False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        if tag in self.BLOCK:
            self._flush()
            self._in = True
            self._head = tag in {"h1", "h2", "h3", "h4"}
            d = dict(attrs)
            self._id = d.get("id") or d.get("name") or ""

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        if tag in self.BLOCK:
            self._flush()
            self._in = False

    def handle_data(self, data):
        if self._skip or not self._in:
            return
        if data.strip():
            self._buf.append(data)

    def _flush(self):
        text = clean(" ".join(self._buf))
        if text and len(text) > 1:
            self.blocks.append({"text": text, "id": self._id, "head": self._head})
        self._buf = []
        self._id = ""
        self._head = False


def _glue(blocks: list[dict]) -> list[dict]:
    """旧 html_blocks 的接行规则搬过来：上一块没收尾标点、下一块小写开头 → 同段。"""
    out: list[dict] = []
    for b in blocks:
        if out and not re.search(r"[.!?”\"’。！？]$", out[-1]["text"]) and b["text"][:1].islower():
            out[-1]["text"] += " " + b["text"]
        else:
            out.append(dict(b))
    return out


# 正文首行可识别的章节标题（第 N 章 / 序 / Chapter N …）
_HEAD_LINE = re.compile(
    r"^\s*(?:第[0-9０-９一二三四五六七八九十百千零〇两]+[章节回卷部篇讲][^。！？\n]{0,40}"
    r"|[序前言引言导言楔子后记跋尾声]|[0-9]{1,3}[.、]\s*[^。！？\n]{1,30}"
    r"|Chapter\s+[0-9IVXLC]+[^.!?\n]{0,40}|PART\s+[0-9IVXLC]+[^.!?\n]{0,30}|Part\s+[A-Za-z]+[^.!?\n]{0,30})\s*$",
    re.I)

_FRONT_NAME = re.compile(
    r"(?:^|[/_-])(?:cover|titlepage|title-page|copyright|imprint|colophon|dedication|toc|nav)(?:[._-]|$)", re.I)
_FRONT_TEXT = re.compile(
    r"版权所有|图书在版编目|\bCIP\b|出版发行|ISBN|copyright|all rights reserved", re.I)


def _looks_front(path: str, blocks: list[dict]) -> bool:
    """封面（只有图、没文字）、版权页（>200 字也会被抓出来）、目录页本身。"""
    if _FRONT_NAME.search(os.path.basename(path)):
        return True
    if not blocks:
        return True
    text = " ".join(b["text"] for b in blocks)
    return len(text) < 1500 and bool(_FRONT_TEXT.search(text))


def _core_sentence(blocks: list[dict], limit: int = 88) -> str:
    """章节首段要点：跳过内部小标题，压成一行，超长截断。"""
    for b in blocks:
        t = re.sub(r"\s+", " ", b["text"]).strip()
        if not t or (b["head"] and len(t) < 60):
            continue
        return t[:limit] + ("…" if len(t) > limit else "")
    return ""


def _strip_own_heading(blocks: list[dict], title: str) -> list[dict]:
    """章节文件开头重复目录标题的 h1/h2 剥掉，别在正文里再出现一次。"""
    out = list(blocks)
    while out and out[0]["head"] and len(out[0]["text"]) <= 60 and (
            out[0]["text"] == title or _HEAD_LINE.match(out[0]["text"])):
        out = out[1:]
    return out


def _epub_build(path: str) -> list[dict]:
    """解析一本 epub，返回结构化章节：[{title, blocks, first, children:[{title, first}]}]。

    章节名优先级：EPUB3 nav → NCX navPoint → 章节内首个 h1/h2 → 正文首行章节标题 → 第 N 节。
    同一逻辑章的多个 spine 文件按 nav 锚点并成一个节点；封面/版权/目录页剔除。
    """
    z = zipfile.ZipFile(path)
    names = z.namelist()
    opf = next((n for n in names if n.endswith(".opf")), None)
    if not opf:
        raise SystemExit("找不到 OPF，可能不是标准 epub")
    root = os.path.dirname(opf)
    opf_xml = z.read(opf).decode("utf-8", "ignore")
    items: dict[str, dict] = {}
    for m in re.finditer(r"<item\b[^>]*?/?>", opf_xml, re.S):
        tag = m.group(0)
        mid = re.search(r'\bid\s*=\s*"([^"]+)"', tag)
        href = re.search(r'\bhref\s*=\s*"([^"]+)"', tag)
        if not (mid and href):
            continue
        props = re.search(r'\bproperties\s*=\s*"([^"]+)"', tag)
        media = re.search(r'\bmedia-type\s*=\s*"([^"]+)"', tag)
        items[mid.group(1)] = {"href": _unquote(href.group(1)),
                               "props": props.group(1) if props else "",
                               "media": media.group(1) if media else ""}
    spine: list[str] = []
    for sid in re.findall(r'<itemref[^>]+idref="([^"]+)"', opf_xml):
        it = items.get(sid)
        if not it:
            continue
        p = os.path.normpath(os.path.join(root, it["href"]))
        if p in names and p not in spine:
            spine.append(p)

    nav_item = next((v for v in items.values() if "nav" in v["props"].split()), None)
    nav_path = os.path.normpath(os.path.join(root, nav_item["href"])) if nav_item else ""
    if not nav_path or nav_path not in names:
        nav_path = next((n for n in names if n.endswith("nav.xhtml") and n in spine), "")
    ncx_item = next((v for v in items.values() if v["media"] == "application/x-dtbncx+xml"), None)
    ncx_path = os.path.normpath(os.path.join(root, ncx_item["href"])) if ncx_item else ""
    if not ncx_path or ncx_path not in names:
        ncx_path = next((n for n in names if n.endswith(".ncx")), "")

    entries: list[dict] = []
    if nav_path:
        entries = _nav_toc(z.read(nav_path).decode("utf-8", "ignore"), os.path.dirname(nav_path))
    if not entries and ncx_path:
        entries = _ncx_toc(z.read(ncx_path).decode("utf-8", "ignore"), os.path.dirname(ncx_path))
    if entries:
        base = min(e["level"] for e in entries)
        for e in entries:
            e["level"] = e["level"] - base + 1

    parsed: dict[str, list[dict]] = {}

    def blocks_of(p: str) -> list[dict]:
        if p not in parsed:
            parser = _EpubBlocks()
            parser.feed(z.read(p).decode("utf-8", "ignore"))
            parser._flush()
            parsed[p] = _glue(parser.blocks)
        return parsed[p]

    spine_index = {p: i for i, p in enumerate(spine)}
    toc_paths = {nav_path, ncx_path}
    resolved: list[dict] = []
    for e in entries:
        if not e["file"] or e["file"] not in spine_index or e["file"] in toc_paths:
            continue
        si = spine_index[e["file"]]
        off = 0
        if e["frag"]:
            for k, b in enumerate(blocks_of(e["file"])):
                if b["id"] == e["frag"]:
                    off = k
                    break
        resolved.append({"level": e["level"], "title": e["title"], "si": si, "off": off})
    deduped: list[dict] = []
    for e in resolved:
        if (deduped and deduped[-1]["si"] == e["si"] and deduped[-1]["off"] == e["off"]
                and deduped[-1]["title"] == e["title"]):
            continue
        deduped.append(e)
    resolved = sorted(deduped, key=lambda e: (e["si"], e["off"]))

    def slice_blocks(start_si: int, start_off: int, end_si: int, end_off: int) -> list[dict]:
        out: list[dict] = []
        for si in range(start_si, end_si + 1):
            bl = blocks_of(spine[si])
            lo = start_off if si == start_si else 0
            hi = end_off if si == end_si else len(bl)
            out.extend(bl[lo:max(lo, hi)])
        return out

    chapters: list[dict] = []

    def add_chapter(title: str, blocks: list[dict], children: list[dict], start_path: str):
        blocks = _strip_own_heading(blocks, title)
        if _looks_front(start_path, blocks):
            return
        if not blocks:
            return
        chapters.append({"title": title, "blocks": [b["text"] for b in blocks],
                         "first": _core_sentence(blocks), "children": children})

    if resolved:
        tops = [e for e in resolved if e["level"] == 1]
        for i, t in enumerate(tops):
            end_si, end_off = (len(spine) - 1, len(blocks_of(spine[-1])))
            if i + 1 < len(tops):
                end_si, end_off = tops[i + 1]["si"], tops[i + 1]["off"]
            blocks = slice_blocks(t["si"], t["off"], end_si, end_off)
            children: list[dict] = []
            kids = [e for e in resolved
                    if e["level"] >= 2 and (t["si"], t["off"]) <= (e["si"], e["off"]) < (end_si, end_off)]
            for j, kid in enumerate(kids):
                k_end = (kids[j + 1]["si"], kids[j + 1]["off"]) if j + 1 < len(kids) else (end_si, end_off)
                kb = slice_blocks(kid["si"], kid["off"], *k_end)
                kb = _strip_own_heading(kb, kid["title"])
                children.append({"title": kid["title"], "first": _core_sentence(kb)})
            add_chapter(t["title"], blocks, children, spine[t["si"]])
        if not chapters:
            # 目录指向的文件全被当前置页规则吃掉时，退回逐文件抽，不让书名变成文件名。
            resolved = []
    if not resolved:
        # 没有可用目录（或目录全灭）：按 spine 顺序走，标题取首个 h1/h2 或首行章节标题，
        # 文件名一律不许露出来；无标题的续文件并回上一章。
        for p in spine:
            if p in toc_paths or _looks_front(p, blocks_of(p)):
                continue
            blocks = blocks_of(p)
            title = ""
            rest = blocks
            if blocks and blocks[0]["head"] and len(blocks[0]["text"]) <= 60:
                title, rest = blocks[0]["text"], blocks[1:]
            elif blocks and _HEAD_LINE.match(blocks[0]["text"]) and len(blocks[0]["text"]) <= 60:
                title, rest = blocks[0]["text"].strip(), blocks[1:]
            if chapters and not title:
                chapters[-1]["blocks"].extend(b["text"] for b in blocks)
                if not chapters[-1]["first"]:
                    chapters[-1]["first"] = _core_sentence(blocks)
                continue
            title = title or f"第 {len(chapters) + 1} 节"
            chapters.append({"title": title, "blocks": [b["text"] for b in rest],
                             "first": _core_sentence(rest), "children": []})
        chapters = [c for c in chapters if sum(len(b) for b in c["blocks"]) >= 200]
    return chapters


def epub_toc(path: str) -> list[dict]:
    """结构化章节：title + 正文 blocks + 首句要点 first；多级目录挂在 children 上。"""
    return _epub_build(path)


def epub_chapters(path: str) -> list[tuple[str, list[str]]]:
    """按目录顺序返回 [(真章节名, 段落列表)]；文件名永不出现。"""
    return [(c["title"], c["blocks"]) for c in _epub_build(path)]


SCANNED_HINT = "这本是扫描版，没有文字层，暂时读不了；可换 EPUB 版或文字版 PDF"


class ScannedPdfError(ValueError):
    """扫描版 PDF（无文字层）：给中文提示，不许静默拒绝、不许英文报错。"""


def pdf_chapters(path: str) -> list[tuple[str, list[str]]]:
    """有 PyMuPDF 用它（桌面），没有就退 pypdf（安卓 Chaquopy 打进 APK 的那个）。"""
    try:
        import fitz
    except Exception:
        fitz = None
    if fitz is not None:
        chapters = _pdf_chapters_fitz(path, fitz)
        if not chapters:
            doc = fitz.open(path)
            total = sum(len(doc[i].get_text().strip()) for i in range(doc.page_count))
            doc.close()
            if total < 20:
                raise ScannedPdfError(SCANNED_HINT)
            # 有小文字版 PDF 章不足两页被 fitz 过滤掉时，退 pypdf 按标题行再切一次
            try:
                return _pdf_chapters_pypdf(path)
            except (ImportError, SystemExit):
                return chapters
        return chapters
    return _pdf_chapters_pypdf(path)


def _pdf_chapters_fitz(path: str, fitz) -> list[tuple[str, list[str]]]:
    """用目录定位章节，用行距/缩进还原段落，按字号分正文与脚注。"""
    import collections

    doc = fitz.open(path)
    toc = doc.get_toc()
    chapters, last = [], None
    for lvl, title, page in toc:
        if lvl == 1:
            if last:
                last["end"] = page - 1
                chapters.append(last)
            last = {"title": title.strip(), "start": page, "end": None}
    if last:
        last["end"] = doc.page_count
        chapters.append(last)
    if not chapters:
        chapters = [{"title": "正文", "start": 1, "end": doc.page_count}]

    book_title = chapters[0]["title"]

    def strip_running(s: str, base: str) -> str:
        for pat in (r"^\d{1,3}\s+" + re.escape(book_title) + r"\s*",
                    r"^" + re.escape(base) + r"\s*\d{1,3}\s*",
                    r"^" + re.escape(book_title) + r"\s*\d{1,3}\s*", r"^\d{1,3}$"):
            s = re.sub(pat, "", s)
        return s.strip()

    out = []
    for c in chapters:
        if c["end"] - c["start"] < 2:
            continue
        base = re.sub(r"^\d+\s+", "", c["title"])
        pages = []
        for p in range(c["start"] - 1, min(c["end"], doc.page_count)):
            d = doc[p].get_text("dict")
            blocks = []
            for b in d["blocks"]:
                if b.get("type") != 0:
                    continue
                lines = [ln for ln in b["lines"] if ln["spans"]]
                if not lines:
                    continue
                gaps = [lines[k]["bbox"][1] - lines[k - 1]["bbox"][3] for k in range(1, len(lines))]
                med = sorted(gaps)[len(gaps) // 2] if gaps else 0
                base_x = min(ln["bbox"][0] for ln in lines)
                buf = []
                for k, ln in enumerate(lines):
                    txt = clean(" ".join(sp["text"] for sp in ln["spans"]))
                    if not txt:
                        continue
                    gap = gaps[k - 1] if k else None
                    indent = ln["bbox"][0] - base_x > 6
                    if buf and ((gap is not None and gap > max(med * 1.6, med + 4))
                                or (indent and buf[-1].rstrip().endswith((".", "?", "!", "”", "’")))):
                        blocks.append({"t": clean(" ".join(buf)),
                                       "size": round(max(sp["size"] for sp in ln["spans"]), 1)})
                        buf = []
                    buf.append(txt)
                if buf:
                    blocks.append({"t": clean(" ".join(buf)),
                                   "size": round(max(sp["size"] for ln in lines for sp in ln["spans"]), 1)})
            if blocks:
                pages.append(blocks)

        body_sizes = collections.Counter()
        for bl in pages:
            for b in bl:
                body_sizes[b["size"]] += len(b["t"])
        body_size = body_sizes.most_common(1)[0][0] if body_sizes else 0

        paras, notes = [], []
        for bl in pages:
            for b in bl:
                t = strip_running(b["t"], base)
                if not t or (len(t) < 20 and not t.isupper()):
                    continue
                if b["size"] <= body_size - 1.5 and re.match(r"^\d{1,3}\s", t):
                    notes.append(re.sub(r"^\d{1,3}\s+", "", t))
                else:
                    paras.append(t)
        merged = []
        for t in paras:
            if merged and not re.search(r"[.!?”\"’]$", merged[-1]) and t[:1].islower():
                merged[-1] += " " + t
            else:
                merged.append(t)
        if notes:
            merged += ["【注释】"] + [f"{i+1}. {n}" for i, n in enumerate(notes)]
        if merged:
            out.append((c["title"], merged))
    return out


_PDF_HEAD_LINE = re.compile(
    r"^\s*(?:第[0-9０-９一二三四五六七八九十百千零〇两]+[章节回卷部篇讲][^。！？\n]{0,40}"
    r"|[序前言引言导言楔子后记跋尾声]|[0-9]{1,3}[.、]\s*[^。！？\n]{1,30}"
    r"|Chapter\s+[0-9IVXLC]+[^.!?\n]{0,40}|PART\s+[0-9IVXLC]+[^.!?\n]{0,30}|Part\s+[A-Za-z]+[^.!?\n]{0,30})\s*$",
    re.I)


def _pdf_lines_to_paras(text: str) -> list[str]:
    """layout 模式的文本（带前导空格）：空行断段、首行缩进断段、页码行丢掉。"""
    paras: list[str] = []
    buf = ""
    for raw in text.splitlines():
        line = clean(raw)
        if not line:
            if buf:
                paras.append(buf)
                buf = ""
            continue
        if re.fullmatch(r"\d{1,4}", line):
            continue
        indented = len(raw) - len(raw.lstrip()) >= 2
        if buf and (_PDF_HEAD_LINE.match(line)
                    or (indented and re.search(r"[.!?。！？”\"'’]$", buf))):
            paras.append(buf)
            buf = ""
        if buf:
            joiner = " " if (re.search(r"[A-Za-z0-9,.;:!?]$", buf)
                             and re.match(r"^[A-Za-z0-9(\"'‘“]", line)) else ""
            buf += joiner + line
        else:
            buf = line
    if buf:
        paras.append(buf)
    return paras


def _pdf_chapters_pypdf(path: str) -> list[tuple[str, list[str]]]:
    """纯 Python 路线（安卓端走这条）：书签定章，没有书签按章节标题行切。

    全书抽不出 20 个字符就是扫描版，抛中文提示。
    """
    try:
        from pypdf import PdfReader
    except ImportError:
        raise SystemExit("读取 PDF 需要 PyMuPDF 或 pypdf") from None
    try:
        reader = PdfReader(path)
    except Exception as error:
        raise ValueError(f"无法读取这本 PDF：{error}") from None
    if getattr(reader, "is_encrypted", False):
        try:
            if reader.decrypt("") == 0:
                raise ValueError("这本 PDF 已加密，请换无密码的版本。")
        except ValueError:
            raise
        except Exception:
            raise ValueError("这本 PDF 已加密，请换无密码的版本。") from None

    pages_text: list[str] = []
    total = 0
    for page in reader.pages:
        try:
            try:
                text = page.extract_text(extraction_mode="layout") or ""
            except TypeError:
                text = page.extract_text() or ""
        except Exception:
            text = ""
        pages_text.append(text)
        total += len(text.strip())
    if total < 20:
        raise ScannedPdfError(SCANNED_HINT)

    marks: list[tuple[int, str, int]] = []

    def _walk(node, depth: int):
        for item in node:
            if isinstance(item, list):
                _walk(item, depth + 1)
            else:
                try:
                    page_no = reader.get_destination_page_number(item)
                except Exception:
                    continue
                title = clean(getattr(item, "title", "") or "")
                if title and page_no is not None and page_no >= 0:
                    marks.append((depth, title, page_no))

    try:
        outline = reader.outline
    except Exception:
        outline = []
    if not isinstance(outline, list):
        outline = [outline]
    _walk(outline, 0)

    # 页眉：出现在过半数页面顶部、且很短的行，只丢「每页第一行」里的它
    first_lines = []
    for ptext in pages_text:
        for ln in ptext.splitlines():
            if clean(ln):
                first_lines.append(clean(ln))
                break
    running = {t for t in first_lines
               if len(t) <= 30 and first_lines.count(t) * 2 >= len(pages_text)}
    if running:
        kept = []
        for ptext in pages_text:
            lines = ptext.splitlines()
            first = next((clean(ln) for ln in lines if clean(ln)), None)
            kept.append("\n".join(ln for ln in lines if clean(ln) not in running or clean(ln) != first))
        pages_text = kept

    top = [(title, page) for depth, title, page in marks if depth == 0]
    out: list[tuple[str, list[str]]] = []
    if len(top) >= 2:
        for i, (title, start) in enumerate(top):
            end = top[i + 1][1] if i + 1 < len(top) else len(pages_text)
            blocks: list[str] = []
            for ptext in pages_text[start:end]:
                blocks.extend(_pdf_lines_to_paras(ptext))
            blocks = [b for b in blocks if b and b != title]
            if blocks:
                out.append((title, blocks))
        return out

    # 没有书签：按章节标题行切；全书第一个标题直接当章名，之前的内容归「正文」。
    cur_title, cur_blocks = "正文", []
    for ptext in pages_text:
        for para in _pdf_lines_to_paras(ptext):
            if _PDF_HEAD_LINE.match(para):
                if not cur_blocks and cur_title == "正文":
                    cur_title = para.strip()
                    continue
                if len(cur_blocks) >= 2:
                    out.append((cur_title, cur_blocks))
                    cur_title, cur_blocks = para.strip(), []
                    continue
            cur_blocks.append(para)
    if cur_blocks:
        out.append((cur_title, cur_blocks))
    return out


# ---------- 纯文本（扫描本的 OCR 全文）----------
_ROMAN_OK = re.compile(r"^[IVXLC0-9lTt।]{1,7}\.?$")


def _romanish(tok: str) -> bool:
    """CHAPTER XTV 这种 OCR 读错的罗马数字也得认：至少含一个 I/V/X/L/C，其余只许 I/V/X/L/C/T/1/0/l。"""
    tok = tok.strip(".")
    if not (1 <= len(tok) <= 7) or not re.fullmatch(r"[IVXLCT10l]+", tok):
        return False
    return bool(re.search(r"[IVXLC]", tok))
_RUN = re.compile(r"^[A-Z0-9 ,\.\'’\-—:;()&/]{8,}$")
_HYPH = re.compile(r"(\w)-[ \t]*\n[ \t]*(\w)")
PAGE_BREAK = "\x01"


def text_paragraphs(path: str) -> list[str]:
    """OCR 全文 → 段落。三件事必须做，否则后面全错位：

    1. 行尾连字符接回（de- \nvelop → develop）；
    2. 页眉整行清掉（STRATEGY FROM FIFTH CENTURY B.C. 20）——留着会粘进首段；
    3. 跨页断段接回：上一段没有句末标点、下一段以小写字母开头，就是同一段。
    """
    raw = open(path, "rb").read().decode("utf-8", "ignore").replace("\r\n", "\n")
    raw = _HYPH.sub(r"\1\2", raw)
    raw = re.sub(r"[ \t]+\n", "\n", raw)

    kept, last_txt = [], ""
    for line in raw.split("\n"):
        t = line.strip()
        if t:
            is_head = (len(t) <= 90 and bool(re.search(
                r"\d\s*$|^\d{1,4}\s*[;:.,]?\s+[A-Z]{2,}|^[A-Z][A-Z ,.:'’\-]{6,}\s+\d{1,4}\s*$", t))
                       and not re.match(r"^(CHAPTER|PART|APPENDIX)\b", t)
                       and not re.match(r"^(CHAPTER|PART|APPENDIX)\b", last_txt))
            letters = re.findall(r"[A-Za-z]", t)
            if is_head and letters and sum(1 for c in letters if c.isupper()) / len(letters) > 0.95:
                kept.append(PAGE_BREAK)   # 页眉 = 换页处，标记出来，后面好接回跨页断段
                last_txt = t
                continue
            last_txt = t
        kept.append(line)
    raw = "\n".join(kept)

    paras = [re.sub(r"\s*\n\s*", " ", p).strip() for p in re.split(r"\n\s*\n", raw)]
    paras = [p for p in paras if p]

    # 页码粘在正文前面（"334 y Nhis brief chapter..."）：剥掉页码和残留页眉
    def scrub(p: str) -> str:
        p = re.sub(r"^\d{1,4}\s+[A-Z][A-Z \.'’\-,—:;]{4,}?(?=\s+[a-z])", "", p)
        # 页码 + 一两个字符的碎屑；别把 "1918 was a year..." 这种正文年份也剥了
        p = re.sub(r"^\d{1,4}\s+[a-zA-Z]{1,2}\s+", "", p)
        p = re.sub(r"^\d{4}-\d{4}\s+\d{1,4}\s+", "", p)   # 1854-1914 125 tion of...
        p = re.sub(r"^\]\s*n\b", "In", p)                  # ] n discussing → In discussing
        p = re.sub(r"^\d\s*[\)\]]?\s*[\\|]?\s*(?=[a-z]{2,})", "", p)   # 6 ) \ools say… 的残渣
        p = re.sub(r"^Nhis\b", "This", p)
        p = re.sub(r"^Nhe\b", "The", p)
        return p.strip()

    paras = [scrub(p) for p in paras]
    # 纯页码 / 纯年份区间（124、1854-1914 125）整段丢掉，它们夹在跨页处会把断段切开
    paras = [p for p in paras
             if p and not re.fullmatch(r"[\d\s\-—.]+", p)
             and not re.fullmatch(r"\d{4}-\d{4}(\s+\d{1,4})?", p)
             and not _looks_garbage(p)]

    # 句子被页边切断时，上一段最后一个词常是虚词（… quoted of / … of in-）
    DANGLING = {"of", "the", "to", "and", "in", "a", "an", "that", "for", "with", "by",
                "as", "on", "at", "from", "is", "was", "were", "be", "been", "or",
                "but", "which", "who", "whose", "its", "their", "his", "her", "not",
                "than", "when", "while", "if", "so", "into", "upon", "through",
                "against", "about", "under", "over", "between", "during", "after", "before"}

    def _dangling(prev: str) -> bool:
        toks = re.findall(r"[A-Za-z']+", prev)
        return bool(toks) and toks[-1].lower() in DANGLING

    merged: list[str] = []
    for p in paras:
        if p == PAGE_BREAK:                    # 标记单成一段时贴到上一段尾巴上
            if merged:
                merged[-1] += PAGE_BREAK
            continue
        prev = merged[-1] if merged else ""
        if prev and not _chapter_mark(prev) and not _chapter_mark(p):
            # 页眉处换的页：上一句没写完就直接接（扫描件常把句首大写另起一行）
            if (prev.endswith(PAGE_BREAK) or _dangling(prev.rstrip(PAGE_BREAK))
                    or (not re.search(r"[.!?:;\"”“’)\]]$", prev) and re.match(r"[a-z（(]", p))):
                a = prev.rstrip(PAGE_BREAK).rstrip()
                # 跨页处被切断的词：produc- | tion → production（不留空格）
                merged[-1] = (a[:-1] + p) if a.endswith("-") else (a + " " + p)
                continue
        merged.append(p)
    out = [scrub(m.replace(PAGE_BREAK, "")) for m in merged]
    return [m for m in out if m]


def _looks_garbage(p: str) -> bool:
    """扫描件里的歪图注、旋转文字（"“YOpuo? ‘pudsuers"）：整段没有一个像样的英文词。"""
    if len(p) > 200:
        return False
    toks = re.findall(r"[A-Za-z']{4,}", p)
    if re.search(r"[®§€¥]", p):
        return True
    if len(p) < 40 and re.search(r"[}{~^`|]", p):
        return True
    if len(toks) >= 3:
        novowel = [t for t in toks if not re.search(r"[aeiouAEIOU]", t)]
        return len(novowel) / len(toks) > 0.5
    return False


def _is_run_head(p: str) -> bool:
    """页眉：整段没有一个像样的小写词、结尾是页码、长度不超过 90。

    扫描件的页眉常跟下一页的页眉连成一段（"152 STRATEGY ... 154 STRATEGY ..."），
    所以不能只看行首，要看整段。
    """
    if re.fullmatch(r"(PREFACE|CONTENTS|INDEX|MAPS)\s+[ivxlcdm]{1,8}", p.strip(), re.I):
        return True                       # 序言页眉：PREFACE xix
    if len(p) > 90 or not re.search(r"\d\s*$", p):
        return False
    letters = re.findall(r"[A-Za-z]", p)
    if not letters:
        return True
    upper = sum(1 for ch in letters if ch.isupper())
    return upper / len(letters) > 0.95 and not _chapter_mark(p)


def _chapter_mark(p: str):
    """CHAPTER II / CHAPTER XXITI（OCR 把 III 读成 ITI）/ APPENDIX I / PART III"""
    m = re.match(r"^CHAPTER\s+(\S+)$", p)
    if m and (_ROMAN_OK.match(m.group(1)) or _romanish(m.group(1))):
        return p
    if re.match(r"^APPENDIX\s*[IVXLC0-9]{0,5}$", p, re.I):
        return p
    if re.match(r"^PART\s+[IVXLC0-9]{1,5}$", p):
        return p
    # 序言也当一节：PREFACE / PREFACE TO THE SECOND REVISED EDITION
    if len(p) <= 80 and re.match(r"^PREFACE\b(\s+TO\b.*)?$", p, re.I) and p.upper() == p.upper():
        return p
    return None


def text_chapters(path: str) -> list[tuple[str, list[str]]]:
    """OCR 全文按 CHAPTER / APPENDIX / PART 切章，页眉页码丢掉。

    扫描件没有书签、epub 目录也常是空的，正文里的 CHAPTER 行是唯一可靠的锚点。
    """
    out: list[tuple[str, list[str]]] = []
    cur_title, cur_blocks = "（卷首）", []
    paras = text_paragraphs(path)
    for p in paras:
        mark = _chapter_mark(p)
        if mark:
            if cur_blocks:
                out.append((cur_title, cur_blocks))
            cur_title, cur_blocks = _fix_roman(mark), []
            # 标题行常被折断成两三段大写短行，接到章名后面
            continue
        if _is_run_head(p):
            continue
        if re.fullmatch(r"[0-9]{1,4}", p):
            continue
        # 章名只留 "CHAPTER II"：紧随其后的大写行常是地图说明或页眉残渣，
        # 真正的章标题留在正文第一段里，成书时自然变成小标题。

        cur_blocks.append(p)
    if cur_blocks:
        out.append((cur_title, cur_blocks))
    # 索引别算进附录
    cut = []
    for title, blocks in out:
        for i, b in enumerate(blocks):
            if re.fullmatch(r"(INDEX|索引)[\s:.]*", b) or b.upper().startswith("INDEX OF"):
                blocks = blocks[:i]
                break
        if blocks:
            cut.append((title, blocks))
    return cut


ROMAN_FIX = {"XXITI": "XXIII", "XYIII": "XVIII", "XVIH": "XVIII", "XH": "XII",
             "XHL": "XIII", "XTV": "XIV", "X1X": "XIX", "XX1": "XXI", "XXH": "XXII"}


def _fix_roman(title: str) -> str:
    """扫描件把罗马数字读错（XXITI = XXIII），只改章号本身，别的不动。"""
    m = re.match(r"^(CHAPTER|PART)\s+(\S+)$", title)
    if not m:
        return title
    return f"{m.group(1)} {ROMAN_FIX.get(m.group(2).upper().strip('.'), m.group(2))}"


def _is_title_tail(title: str, p: str) -> bool:
    """章名被折成两三行大写时，接回同一行：CHAPTER II + GREEK WARS—EPAMINONDAS, + PHILIP, AND ALEXANDER"""
    if not re.match(r"^(CHAPTER|APPENDIX|PART)\b", title):
        return False
    if len(title) > 70 or len(p) > 60 or re.search(r"\d", p):
        return False
    # 只认"大写词 + 标点"的干净行；带 }, |, ~ 这类符号的一律视为扫描噪声
    if not re.fullmatch(r"[A-Z][A-Z ,.'’\-—:;()&]*", p):
        return False
    return not re.search(r"[.!?;:]$", p)


def load(path: str) -> list[tuple[str, list[str]]]:
    if path.lower().endswith(".pdf"):
        return pdf_chapters(path)
    if path.lower().endswith(".epub"):
        return epub_chapters(path)
    raise SystemExit("目前只支持 .epub / .pdf")


def from_text(path: str, root: str, chapter_words: int = 8000) -> dict:
    """纯文本/markdown：按空行分段，按 `# 标题` 或字数切章。

    为什么给 txt 留一条路：很多人的"书"其实是 txt 或复制出来的 md，
    逼他们先转 epub 毫无道理。
    """
    raw = clean(open(path, encoding="utf-8", errors="ignore").read()).replace("\r\n", "\n")
    chapters: list[tuple[str, list[str]]] = []
    title, paras, words = "正文", [], 0
    for blk in re.split(r"\n\s*\n", raw):
        b = blk.strip()
        if not b:
            continue
        m = re.match(r"^#{1,3}\s+(.+)$", b)
        if m and len(m.group(1)) < 80:
            if paras:
                chapters.append((title, paras))
            title, paras, words = m.group(1).strip(), [], 0
            continue
        lines = [x.strip() for x in b.splitlines() if x.strip()]
        # 硬换行的正文（Gutenberg 的 txt、老的 md）一个自然段会被切成很多 70 字符的行。
        # 逐行当段 → 模型并段/断句，闸门按段数一比整批打回。所以把"续行"接回去：
        #   行首是列表/引用/标题/数字条目的 → 新段；上一行以句末标点收尾的 → 新段；
        #   其余都算上一行的续行（英文补空格，汉字直接接）。
        STARTER = re.compile(r"^\s*([-*+>|#]|\d+[.)、]|[（(]\d+[)）])\s*")
        END = re.compile(r"[.!?。！？；;：:\"'”’）)]$")
        merged: list[str] = []
        for ln in lines:
            prev = merged[-1] if merged else ""
            if prev and not STARTER.match(ln) and not END.search(prev):
                joiner = " " if re.search(r"[\x00-\x7f]$", prev) else ""
                merged[-1] = prev + joiner + ln
            else:
                merged.append(ln)
        lines = merged
        for a in lines:
            paras.append(a)
            words += len(re.findall(r"[A-Za-z][A-Za-z'\-]+", a)) or len(a)
        if chapter_words and words >= chapter_words:
            chapters.append((title, paras))
            title, paras, words = f"{title}（续）", [], 0
    if paras:
        chapters.append((title, paras))
    os.makedirs(os.path.join(root, "src"), exist_ok=True)
    return write_book(path, chapters, os.path.join(root, "src"))


def write_book(path: str, chapters: list[tuple[str, list[str]]], outdir: str) -> dict:
    os.makedirs(outdir, exist_ok=True)
    index = []
    for i, (title, blocks) in enumerate(chapters):
        fn = f"{i:02d}.txt"
        open(os.path.join(outdir, fn), "w").write("\n\n".join(blocks))
        index.append({"i": i, "title": title, "file": fn,
                      "paras": len(blocks), "words": sum(len(re.findall(r"[A-Za-z][A-Za-z'\-]+", b)) for b in blocks)})
    json.dump(index, open(os.path.join(os.path.dirname(outdir), "book.json"), "w"), ensure_ascii=False, indent=1)
    return {"chapters": len(index), "words": sum(x["words"] for x in index), "paras": sum(x["paras"] for x in index)}
