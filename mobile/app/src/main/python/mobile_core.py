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
from bookgate.engines import APIEngine


def _json(data):
    return json.dumps(data, ensure_ascii=False)


def _single_line(text):
    return " ".join(text.split()).strip()


def import_book(path, root, name):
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
        chapters = extract.epub_chapters(path)
    except (BadZipFile, KeyError, RuntimeError, ElementTree.ParseError, SystemExit):
        raise ValueError("无法读取这本 EPUB，请检查文件格式。") from None
    if not chapters:
        raise ValueError("没有抽到正文章节。请检查 EPUB 是否为图像书或缺少书脊。")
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
    outline = "\n".join([f"# {title}", *(f"## {chapter}" for chapter in titles)])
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
