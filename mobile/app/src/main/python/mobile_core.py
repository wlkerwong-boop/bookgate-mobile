"""Android adapters for the shared Bookgate package."""
import json
from pathlib import Path
import re
import shutil
from urllib.error import HTTPError, URLError
from uuid import uuid4
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from bookgate import digest, extract, gates, mindmap, providers, translate
from bookgate import induction as induction_mod
from bookgate.engines import APIEngine

BOOK_NOTES = "book-notes.json"   # 笔记与导图的单一事实源（每书一份，原子替换发布）
NODE_LINK = "https://bookgate.local/node"


def _json(data):
    return json.dumps(data, ensure_ascii=False)


def _single_line(text):
    return " ".join(text.split()).strip()


def _first_line(blocks, limit=88):
    for block in blocks:
        text = " ".join(str(block).split())
        if text:
            return text[:limit] + ("…" if len(text) > limit else "")
    return ""


def _outline_markdown(title, toc):
    """书名 → 章节（##）→ 目录小节（-）→ 核心句叶子（待笔记生成后更新）。"""
    lines = [f"# {title}"]
    for chapter in toc:
        lines.append(f"## {chapter['title']}")
        if chapter.get("children"):
            for kid in chapter["children"]:
                lines.append(f"- {kid['title']}")
                if kid.get("first"):
                    lines.append(f"    - 「待笔记生成后更新」{kid['first']}")
        elif chapter.get("first"):
            lines.append(f"- 「待笔记生成后更新」{chapter['first']}")
    return "\n".join(lines)


def import_book(path, root, name):
    lower = str(path).lower()
    if lower.endswith(".pdf"):
        # 文字版/扫描版的分流与中文提示都在 extract.pdf_chapters 里。
        chapters = extract.pdf_chapters(str(path))
        toc = None
    else:
        try:
            with ZipFile(path) as archive:
                if sum(member.file_size for member in archive.infolist()) > 256 * 1024 * 1024:
                    raise ValueError("EPUB 解压内容超过 256 MB。")
                if "META-INF/encryption.xml" in archive.namelist():
                    encrypted = ElementTree.fromstring(archive.read("META-INF/encryption.xml"))
                    for element in encrypted.iter():
                        if element.tag.endswith("EncryptionMethod") and element.get("Algorithm") not in (
                            "http://www.idpf.org/2008/embedding",
                            "http://ns.adobe.com/pdf/enc#RC",
                        ):
                            raise ValueError("这本 EPUB 有加密内容，请选择无 DRM 的 EPUB。")
                with archive.open("mimetype") as mime:
                    if mime.read(21).strip() != b"application/epub+zip":
                        raise ValueError("请选择 EPUB 文件。")
        except (BadZipFile, KeyError, RuntimeError, ElementTree.ParseError, SystemExit):
            raise ValueError("无法读取这本 EPUB，请检查文件格式。") from None
        try:
            toc = extract.epub_toc(path)
        except (KeyError, RuntimeError, IndexError, SystemExit):
            raise ValueError("无法读取这本 EPUB，请检查文件格式。") from None
        chapters = [(chapter["title"], chapter["blocks"]) for chapter in toc]
    if not chapters:
        raise ValueError("没有抽到正文章节。请检查文件是否为扫描版或缺少正文。")
    storage = Path(root)
    stats = extract.write_book(path, chapters, str(storage / "src"))
    title = _single_line(Path(name).stem).replace("/", "_").replace("\\", "_")[:80] or "电子书"
    titles = [_single_line(chapter) for chapter, _ in chapters]
    first_chapter = chapters[0][1]
    # Follow translate.build_jobs: skip an isolated short heading, keep short sentences.
    preview_index = 1 if len(first_chapter) > 1 and len(first_chapter[0]) < 80 and not re.search(
        r"[。！？.!?，,]", first_chapter[0]
    ) else 0
    preview = first_chapter[preview_index]
    if toc:
        outline = _outline_markdown(title, toc)
    else:
        outline = "\n".join([f"# {title}", *(
            f"## {chapter}\n- 「待笔记生成后更新」{_first_line(blocks)}"
            for chapter, blocks in chapters)])
    info = dict(stats, title=title, titles=titles, outline=outline, preview=preview[:5500])
    (storage / "mobile.json").write_text(_json(info), encoding="utf-8")
    return _json(info)


def make_notes(root, title, projects):
    projects = "；".join(item.strip() for item in projects.splitlines() if item.strip())
    if not projects:
        raise ValueError("先填写我的项目，每行一条。")
    storage = Path(root)
    sample = ""
    for path in sorted((storage / "src").glob("*.txt"))[:3]:
        with path.open(encoding="utf-8") as chapter:
            sample += chapter.read(3000)
    output = storage / f"notes-{uuid4()}"
    try:
        result = digest.run_from_src(root, str(output), title, projects, lang=digest.detect_lang(sample))
    except Exception:
        shutil.rmtree(output, ignore_errors=True)
        raise
    notes = _load_notes(root)
    if notes and notes["stage_status"].get("structure") == "passed" and notes.get("structure"):
        # 同源：笔记的导图节直接从 book-notes.json 的结构数据生成，与导图页读同一份。
        note_path = output / f"{title}-读书笔记.md"
        if note_path.exists():
            _merge_map_section(note_path, notes)
        map_outline = output / "导图大纲.md"
        if map_outline.exists():
            map_outline.write_text(
                f"# {notes['book_title']}：{notes['structure']['thesis']}\n\n"
                + _structure_outline(notes) + "\n", encoding="utf-8")
    return _json(dict(result, directory=output.name))


def _translation_input(text, direction, terms):
    if direction not in ("en2zh", "zh2en"):
        raise ValueError("请选择翻译方向。")
    paragraphs = gates.paragraphs(text)
    if not paragraphs:
        raise ValueError("请输入原文。")
    if len(text) > 5500 or len(paragraphs) > 40 or sum(map(gates.tokens, paragraphs)) > 1800:
        raise ValueError("每次最多 5,500 字符、40 段和 1,800 词，请拆成短段。")
    glossary = {}
    for line in terms.splitlines():
        if not line.strip():
            continue
        pair = line.split("=", 1)
        if len(pair) != 2 or not all(value.strip() for value in pair):
            raise ValueError("词表请按「原词=固定译法」填写，每行一条。")
        source, target = (value.strip() for value in pair)
        glossary[source] = target
    return paragraphs, glossary


def _gate(paragraphs, target, direction, glossary):
    errors = gates.check(paragraphs, target, glossary, direction=direction)
    return {"errors": errors} if errors else {"errors": [], "text": target.strip()}


def check_translation(source, target, direction, terms):
    paragraphs, glossary = _translation_input(source, direction, terms)
    return _json(_gate(paragraphs, target, direction, glossary))


def run_translation(source, direction, terms, engine):
    paragraphs, glossary = _translation_input(source, direction, terms)
    rules = translate.DEFAULT_RULES_ZH2EN if direction == "zh2en" else translate.DEFAULT_RULES
    glossary_text = "\n".join(f"{term} {value}" for term, value in glossary.items()) or "（无）"
    prompt = translate.prompt_for({"paras": paragraphs}, rules, glossary_text, direction)
    try:
        target = engine.complete(prompt)
        if not (target or "").strip():
            target = engine.complete(prompt)
        if re.search(r"usage limit|rate limit|quota exceeded|too many requests", target or "", re.I):
            raise ValueError("模型服务额度或速率受限。")
        result = _gate(paragraphs, target or "", direction, glossary)
        if any(error.startswith("段数") for error in result["errors"]):
            reminder = f"\n\n【提醒】只输出 {len(paragraphs)} 段译文，段间空一行，不并段、不拆段。"
            target = engine.complete(prompt + reminder)
            result = _gate(paragraphs, target or "", direction, glossary)
        return _json(result)
    except HTTPError as error:
        raise ValueError(f"模型服务请求失败（HTTP {error.code}）。") from None
    except (URLError, TimeoutError, OSError, KeyError, TypeError, IndexError, json.JSONDecodeError):
        raise ValueError("无法完成模型请求，请检查网络及服务状态。") from None


def translate_online(source, direction, terms, key):
    if not key.strip():
        raise ValueError("请先在翻译页保存本机 DeepSeek key。")
    base, _, model, _ = providers.API_PRESETS["deepseek"]
    return run_translation(source, direction, terms, APIEngine(base, key, model, timeout=80))


def translate_local_test(source, direction, terms):
    class LocalTestEngine(APIEngine):
        def complete(self, prompt):
            # The small offline model sometimes echoes the English source.
            target = "English" if direction == "zh2en" else "Simplified Chinese, not English"
            return super().complete(f"{prompt}\n\nTranslate the source into {target}. Return only the translation now.")

    engine = LocalTestEngine("http://127.0.0.1:11452/v1", "", "qwen2.5:1.5b", temperature=0, timeout=150)
    return run_translation(source, direction, terms, engine)


def render_map(outline):
    if not outline.strip():
        raise ValueError("请输入 Markdown 导图大纲。")
    if len(outline) > 30000 or len(outline.splitlines()) > 300:
        raise ValueError("导图最多支持 300 行、30,000 字符。")
    tree = mindmap.parse_outline(outline)
    diagram = mindmap.layout(tree)
    return _json({
        "svg": mindmap.to_svg(diagram), "nodes": len(diagram["nodes"]),
        "width": round(diagram["w"]), "height": round(diagram["h"]),
    })


# ---------- 通读 → 归纳 → 成图（笔记与导图同吃 book-notes.json 一份数据） ----------

EXTRACTION_TASK = """你是读书加工员。下面是《{title}》一章的正文，按段落给出锚点编号。只使用所给材料，只返回一个严格 JSON 对象（双引号，无 Markdown、无注释、无额外字段）。
字段形状（不要照抄占位词，输出本章真实内容）：
- core_claim：本章核心论点（非虚构）或情节推进（虚构）——{{"label": 短语（≤24 字）, "summary": 一句贴近原文的陈述（≤240 字）, "refs": [{{"anchor_id": "锚点 ID"}}]}}
- key_concepts：关键概念、事件或论证步骤，1–5 项，结构与 core_claim 相同
- examples_and_scenes：本章可定位的例证或场景，0–3 项，结构相同
- quotes：金句，0–3 项，结构相同并多一个 "quote" 字段——书中原句，必须逐字来自你所引锚点段落的原文
规矩：refs 的 anchor_id 只能逐字复制下面材料里的锚点；summary 贴近原文但不整段照抄；
quotes 的 quote 必须能在对应锚点段落里按连续子串找到。禁止任何内部文件名或路径。

## 本章材料（锚点 → 正文）
{material}"""

MAX_EXTRACT_CHARS = 9000   # 单章送模型的正文上限（段落窗口截断，宁缺毋滥）


def _load_book(root):
    """book root（import_book 的产物）→ (title, [(真标题, blocks)...])，与冻结清单同源。

    章名取 book.json 的真标题（src 文件名只是 00.txt 序号，不能当标题）。
    """
    storage = Path(root)
    info = json.loads((storage / "mobile.json").read_text(encoding="utf-8"))
    index_path = storage / "book.json"
    if index_path.exists():
        entries = json.loads(index_path.read_text(encoding="utf-8"))
        chapters = []
        for entry in entries:
            path = storage / "src" / entry["file"]
            if not path.exists():
                continue
            with path.open(encoding="utf-8") as handle:
                blocks = [block.strip() for block in handle.read().split("\n\n") if block.strip()]
            chapters.append((entry["title"] or path.stem, blocks))
    else:
        # 旧目录兜底：没有 book.json 就按文件名当标题（历史上只有这个信息源）
        chapters = []
        for path in sorted((storage / "src").glob("*.txt")):
            with path.open(encoding="utf-8") as handle:
                chapters.append((path.stem, [line.rstrip("\n") for line in handle if line.strip()]))
    if not chapters:
        raise ValueError("这本书还没有正文章节，请重新导入。")
    return info.get("title") or "电子书", chapters


def _chapter_material(source_index, entry):
    """本章带锚点编号的材料文本（超长按段落窗口截断，窗口按原序）。"""
    lines = []
    used = 0
    anchors = source_index["anchors"][entry["chapter_id"]]
    for anchor_id, block in anchors.items():
        text = " ".join(str(block["text"]).split())
        if not text:
            continue
        if used + len(text) > MAX_EXTRACT_CHARS and lines:
            break
        lines.append(f'{anchor_id}: {text}')
        used += len(text)
    return "\n".join(lines)


def _parse_extraction(raw, entry, source_index):
    """模型单章回复 → ExtractionBook 的 chapters[] 记录；结构或逐字校验不过即抛错（触发重试）。"""
    data = induction_mod.parse_reply(raw)
    if set(data.keys()) != {"core_claim", "key_concepts", "examples_and_scenes", "quotes"}:
        raise ValueError("提取字段不符")
    cid = entry["chapter_id"]
    valid_anchors = set(source_index["anchors"][cid])
    passages = {aid: induction_mod.clean_excerpt(block["text"])
                for aid, block in source_index["anchors"][cid].items()}

    def take(value, where, limit, quote=False):
        if not isinstance(value, dict):
            raise ValueError(f"{where} 结构错误")
        label = induction_mod._text(value.get("label"), 240, where)
        summary = induction_mod._text(value.get("summary"), 4000, where)
        refs = value.get("refs")
        if (not isinstance(refs, list) or not 1 <= len(refs) <= 4
                or any(not isinstance(ref, dict) or set(ref.keys()) != {"anchor_id"}
                       or not isinstance(ref.get("anchor_id"), str) or ref["anchor_id"] not in valid_anchors
                       for ref in refs)):
            raise ValueError(f"{where} 的锚点出处无效")
        item = {"item_id": "", "label": label, "summary": summary,
                "refs": [{"chapter_id": cid, "anchor_id": ref["anchor_id"]} for ref in refs]}
        if quote:
            text = value.get("quote")
            if (not isinstance(text, str) or not induction_mod.clean_excerpt(text)
                    or not any(induction_mod.clean_excerpt(text) in passages[ref["anchor_id"]]
                               for ref in refs)):
                raise ValueError(f"{where} 的引文未在所引原段逐字定位")
            item["quote"] = text.strip()
        return item

    claim = take(data["core_claim"], "core_claim", 240)
    claim["item_id"] = f"{cid}-claim"
    groups = []
    for name, cap in (("key_concepts", 5), ("examples_and_scenes", 3), ("quotes", 3)):
        values = data[name]
        if not isinstance(values, list) or len(values) > cap:
            raise ValueError(f"{name} 数量越界")
        prefix = {"key_concepts": "k", "examples_and_scenes": "e", "quotes": "q"}[name]
        items = []
        for index, value in enumerate(values, 1):
            item = take(value, f"{name} {index}", 240, quote=(name == "quotes"))
            item["item_id"] = f"{cid}-{prefix}{index}"
            items.append(item)
        groups.append(items)
    if not any(groups[0]):
        raise ValueError("本章至少要有 1 条关键概念")
    return {"chapter_id": cid, "title": entry["title"],
            "chapter_anchor": entry["chapter_anchor"], "status": "ready",
            "core_claim": claim, "key_concepts": groups[0],
            "examples_and_scenes": groups[1], "quotes": groups[2]}


def _book_notes_path(root):
    return Path(root) / BOOK_NOTES


def _load_notes(root):
    path = _book_notes_path(root)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _publish_notes(root, notes):
    path = _book_notes_path(root)
    draft = path.with_suffix(".tmp")
    draft.write_text(json.dumps(notes, ensure_ascii=False, indent=1), encoding="utf-8")
    draft.replace(path)


def _fresh_notes(source_index):
    return {"schema_version": 1, "book_id": source_index["book_id"],
            "book_title": source_index["book_title"],
            "source_revision": source_index["source_revision"], "revision": 0,
            "producer_versions": {"extractor": source_index["extractor_version"],
                                  "induction": "bookgate-induction-1"},
            "extraction": None, "structure": None,
            "stage_status": {"extraction": "none", "structure": "none"}, "report": None}


def run_extraction(root, api_key="", *, complete=None, progress=None):
    """通读段：逐章提取核心论点/概念/例证/金句（带锚点），成果发布进 book-notes.json。"""
    title, chapters = _load_book(root)
    source_index = induction_mod.make_source_index(title, chapters)
    notes = _load_notes(root) or _fresh_notes(source_index)
    if notes.get("source_revision") != source_index["source_revision"]:
        notes = _fresh_notes(source_index)
    if (notes.get("extraction") and notes["stage_status"].get("extraction") == "passed"):
        return _json({"chapters": len(notes["extraction"]["chapters"]), "reused": True,
                      "stage": notes["stage_status"]})
    if complete is None:
        complete = induction_mod.deepseek_completion(api_key, timeout=180)
    records, failures = [], []
    manifest = source_index["expected_chapters"]
    for position, entry in enumerate(manifest, 1):
        prompt = EXTRACTION_TASK.format(title=entry["title"],
                                        material=_chapter_material(source_index, entry))
        error, record = None, None
        for attempt in range(3):
            try:
                record = _parse_extraction(complete(prompt if attempt == 0 else
                                                    prompt + "\n请修正上一次的错误并重发完整 JSON："
                                                    + str(error)[:600]), entry, source_index)
                break
            except ValueError as err:
                error = err
        if record is None:
            failures.append({"chapter_id": entry["chapter_id"], "title": entry["title"],
                             "error": str(error)[:300]})
            if progress:
                progress(position, len(manifest), entry["title"], False)
            continue
        records.append(record)
        if progress:
            progress(position, len(manifest), entry["title"], True)
    if failures:
        raise ValueError("以下章节提取未通过校验：" + "、".join(
            f"《{row['title']}》" for row in failures) + "。可重试逐章提取。")
    book = induction_mod.extraction_book(source_index, records)
    induction_mod.evidence_index(book, source_index)   # 全量复核，不过即抛
    notes["extraction"] = book
    notes["stage_status"]["extraction"] = "passed"
    notes["stage_status"]["structure"] = "none"
    notes["structure"] = None
    notes["revision"] = int(notes.get("revision") or 0) + 1
    _publish_notes(root, notes)
    return _json({"chapters": len(records), "reused": False, "stage": notes["stage_status"]})


def _map_result_payload(root, rendered, source_index, notes):
    """Java 侧导图视图要的全部数据：SVG（节点带本地链接）、节点元信息（含原文出处片段）、覆盖表。"""
    anchors = source_index["anchors"]
    nodes = rendered["nodes"]

    def excerpt(ref):
        passage = anchors.get(ref["chapter_id"], {}).get(ref["anchor_id"], {})
        text = " ".join(str(passage.get("text", "")).split())
        return text[:360]

    for info in nodes.values():
        for location in info.get("sources", []):
            location["excerpt"] = excerpt(location)
    svg = _svg_with_links(rendered["svg"], set(nodes))
    return {"svg": svg, "width": rendered["w"], "height": rendered["h"],
            "book_title": notes["book_title"],
            "thesis": notes["structure"]["thesis"],
            "revision": notes["revision"],
            "nodes": nodes, "connections": rendered["connections"],
            "visible_node_ids": rendered["visible_node_ids"],
            "collapsed": rendered["collapsed"],
            "branches": [{"id": branch["id"], "name": branch["name"],
                          "chapters": branch["chapters"], "color": branch.get("color")}
                         for branch in notes["structure"]["branches"]],
            "coverage": rendered["report"]["coverage"],
            "report": {"dropped_count": rendered["report"]["dropped_count"],
                       "model_requests": rendered["report"].get("model_requests", 0),
                       "repairs": rendered["report"].get("repairs", []),
                       "retell": rendered["report"]["retell"]}}


def _svg_with_links(svg, node_ids):
    """给 mindmap.to_svg 的节点组包上本地链接（WebView 禁 JS，靠导航拦截做点节点交互）。
    to_svg 的输出里每个带 node_id 的 <g> 都是独立不嵌套的，闭合行是落单的 </g>。"""
    out, open_node = [], None
    for line in svg.splitlines():
        stripped = line.strip()
        match = re.match(r'<g id="([^"]+)"', stripped)
        if match and match.group(1) in node_ids:
            open_node = match.group(1)
            line = line.replace("<g ", f'<a xlink:href="{NODE_LINK}?id={open_node}" '
                                       f'href="{NODE_LINK}?id={open_node}"><g ', 1)
        elif open_node and stripped == "</g>":
            line = line + "</a>"
            open_node = None
        out.append(line)
    head = ('<svg xmlns="http://www.w3.org/2000/svg" '
            'xmlns:xlink="http://www.w3.org/1999/xlink"')
    return re.sub(r'<svg xmlns="http://www\.w3\.org/2000/svg"', head, "\n".join(out), count=1)


def render_book_map(root, collapsed=""):
    """已发布的归纳 JSON → 导图（折叠态由 Java 原生控件决定，重绘走这里）。collapsed 传 "t1,t3" 或元组。"""
    if isinstance(collapsed, str):
        collapsed = tuple(item for item in collapsed.split(",") if item)
    notes = _load_notes(root)
    if not notes or notes["stage_status"].get("structure") != "passed" or not notes.get("structure"):
        raise ValueError("这本书还没有通过校验的归纳结果，请先「归纳成图」。")
    title, chapters = _load_book(root)
    source_index = induction_mod.make_source_index(title, chapters)
    result = {"structure": notes["structure"],
              "report": {"errors": [], "coverage": [], "dropped_nodes": [],
                         "dropped_count": 0,
                         "retell": notes["report"].get("retell", {}) if notes.get("report") else {}}}
    for row in (notes["report"] or {}).get("coverage", []):
        result["report"]["coverage"].append(row)
    rendered = mindmap.render_book_map(result, collapsed=tuple(collapsed),
                                       source_index=source_index)
    return _json(_map_result_payload(root, rendered, source_index, notes))


def run_induction(root, api_key="", *, complete=None, collapsed=()):
    """归纳段：整书聚类成 4–7 主题分支 + 跨连接（五闸校验全过才发布），随后成图。"""
    title, chapters = _load_book(root)
    source_index = induction_mod.make_source_index(title, chapters)
    notes = _load_notes(root) or _fresh_notes(source_index)
    if notes.get("source_revision") != source_index["source_revision"]:
        notes = _fresh_notes(source_index)
    if not (notes.get("extraction") and notes["stage_status"].get("extraction") == "passed"):
        run_extraction(root, api_key, complete=complete)
        notes = _load_notes(root)
    book = notes["extraction"]
    outcome = induction_mod.induce(book, source_index, complete=complete,
                                   api_key=None if complete else api_key)
    notes["structure"] = outcome["structure"]
    notes["report"] = outcome["report"]
    notes["stage_status"]["structure"] = "passed"
    notes["revision"] = int(notes.get("revision") or 0) + 1
    _publish_notes(root, notes)
    rendered = mindmap.render_book_map(outcome, collapsed=tuple(collapsed),
                                       source_index=source_index)
    return _json(_map_result_payload(root, rendered, source_index, notes))


def induction(root, key=""):
    """Java 入口：归纳成图（含通读，已完成则复用）。key 为本机用户自填 DeepSeek key。"""
    return run_induction(root, key)


def feynman(outline):
    """v0.2 入口：费曼出题（复述题/自测题/应用题，答案留白）。模块由 Codex 落库后自动可用。"""
    try:
        from bookgate import feynman as feynman_mod
    except ImportError:
        raise ValueError("「讲给别人听」出题模块随 v0.2 提供，当前版本请先使用归纳导图。")
    run = getattr(feynman_mod, "run", None) or getattr(feynman_mod, "build", None)
    if run is None:
        raise ValueError("费曼模块接口未就绪（等 Codex 落库 run/build 入口）。")
    return _json(run(outline))


def skill_pack(root):
    """v0.2 入口：把这本书炼成 skill 包（SKILL.md + references/）。模块由 Codex 落库后自动可用。"""
    try:
        from bookgate import skillpack as skillpack_mod
    except ImportError:
        raise ValueError("「把这本书变成工具」炼书成器随 v0.2 提供，当前版本请先使用归纳导图。")
    run = (getattr(skillpack_mod, "export_skill", None) or getattr(skillpack_mod, "run", None)
           or getattr(skillpack_mod, "build", None))
    if run is None:
        raise ValueError("炼书成器接口未就绪（等 Codex 落库 export_skill/run 入口）。")
    return _json(run(root))


def book_notes(root):
    """读回单一事实源（笔记页与导图页共用），含各阶段状态。"""
    notes = _load_notes(root)
    if not notes:
        return _json({"present": False})
    return _json({"present": True, "revision": notes.get("revision", 0),
                  "stage": notes.get("stage_status", {}),
                  "thesis": (notes.get("structure") or {}).get("thesis"),
                  "branches": len((notes.get("structure") or {}).get("branches", []))})


_MAP_SECTION = """## 一、全书思维导图
（导图与本书笔记同源：都由本机归纳 JSON 画成，改数据两处同步）

**{title}：{thesis}**

{outline}

"""


def _structure_outline(notes):
    lines = []
    for branch in notes["structure"]["branches"]:
        lines.append(f"- **{branch['name']}**（涉及：{'、'.join(branch['chapters'])}）")
        for node in branch["nodes"]:
            lines.append(f"  - {node['label']}（{node['kind']}）")
            for leaf in node["leaves"]:
                lines.append(f"    - {leaf['label']}（{leaf['kind']}）")
    return "\n".join(lines)


def _merge_map_section(note_path, notes):
    """笔记 md 的「一、全书思维导图」节替换为同源结构（数据来自 book-notes.json）。"""
    text = note_path.read_text(encoding="utf-8")
    section = _MAP_SECTION.format(title=notes["book_title"],
                                  thesis=notes["structure"]["thesis"],
                                  outline=_structure_outline(notes))
    marker = "## 二、"
    if marker in text:
        head = text.split("## 一、", 1)[0]
        tail = marker + text.split(marker, 1)[1]
        note_path.write_text(head + section + tail, encoding="utf-8")
    else:
        note_path.write_text(section + text, encoding="utf-8")


def reader_import(path, root, name):
    """Use the original native importers before passing text to the shared reader."""
    if path.endswith('.txt'):
        text = Path(path).read_text(encoding='utf-8-sig')
        pairs = []
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            if (len(line) < 64 and not line.endswith(tuple("。！？；，、"))
                    and re.match(r"^第[一二三四五六七八九十百千万两零〇\d]+[章回节卷]", line)):
                pairs.append((line, []))
            else:
                if not pairs:
                    pairs.append(('正文', []))
                pairs[-1][1].append(line)
    else:
        import_book(path, root, name)
        _, pairs = _load_book(root)
    return _json({'name': name, 'chapters': [{'title': t, 'blocks': b} for t,b in pairs if b]})
