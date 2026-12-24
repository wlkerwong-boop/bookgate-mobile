from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import tempfile
import unittest
from urllib.error import HTTPError

from fixture import CHINESE, ENGLISH, write_epub

core_file = Path(__file__).resolve().parents[1] / "app/src/main/python/mobile_core.py"
spec = spec_from_file_location("mobile_core", core_file)
mobile_core = module_from_spec(spec)
spec.loader.exec_module(mobile_core)


class AndroidCoreTests(unittest.TestCase):
    def test_reader_txt_retains_prose_mentioning_chapters(self):
        with tempfile.TemporaryDirectory() as directory:
            book = Path(directory) / "input.txt"
            book.write_text("第一章 开始\n第一次参加活动的章节讨论。\n第二章\n结束。", encoding="utf-8-sig")
            result = json.loads(mobile_core.reader_import(str(book), directory, book.name))
            self.assertEqual(result["chapters"], [
                {"title": "第一章 开始", "blocks": ["第一次参加活动的章节讨论。"]},
                {"title": "第二章", "blocks": ["结束。"]},
            ])

    def test_reader_epub_keeps_spine_order_and_body(self):
        with tempfile.TemporaryDirectory() as directory:
            book = Path(directory) / "input.epub"
            write_epub(book)
            result = json.loads(mobile_core.reader_import(str(book), directory, book.name))
            self.assertEqual([c["title"] for c in result["chapters"]],
                             ["Reading questions", "The open library"])
            self.assertEqual(result["chapters"][0]["blocks"][0], ENGLISH)

    def test_import_uses_first_body_paragraph_even_when_chinese_is_short(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            book = root / "library.epub"
            write_epub(book, "zh")
            imported = json.loads(mobile_core.import_book(str(book), str(root), "library.epub"))
            self.assertEqual(imported["preview"], CHINESE)

    def test_spine_and_direct_tasks_require_local_projects(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            book = root / "library.epub"
            write_epub(book)
            imported = json.loads(mobile_core.import_book(str(book), str(root), "library.epub"))
            self.assertEqual(imported["titles"], ["Reading questions", "The open library"])
            with self.assertRaisesRegex(ValueError, "我的项目"):
                mobile_core.make_notes(str(root), "library", " ")
            result = json.loads(mobile_core.make_notes(str(root), "library", "公共阅读计划\n志愿登记"))
            self.assertEqual(len(result["tasks"]), 2)
            task = Path(result["tasks"][0]).read_text()
            for section in ("① 提取", "② 连接", "③ 转化", "公共阅读计划；志愿登记"):
                self.assertIn(section, task)
            self.assertIn("英文原句", task)
            self.assertTrue(Path(result["note"]).is_file())

    def test_both_directions_and_failed_candidate(self):
        for source, target, direction in ((ENGLISH, CHINESE, "en2zh"), (CHINESE, ENGLISH, "zh2en")):
            with self.subTest(direction=direction):
                result = json.loads(mobile_core.check_translation(source, target, direction, ""))
                self.assertEqual(result, {"errors": [], "text": target})
                failure = json.loads(mobile_core.check_translation(source + "\n\n" + source, target, direction, ""))
                self.assertIn("段数 1≠2", failure["errors"])
                self.assertNotIn("text", failure)

    def test_http_failure_does_not_publish_response_or_key(self):
        class FailingEngine:
            def complete(self, prompt):
                raise HTTPError("https://api.example.invalid/", 401, "sensitive-response", {}, None)

        with self.assertRaisesRegex(ValueError, "^模型服务请求失败（HTTP 401）。$"):
            mobile_core.run_translation(ENGLISH, "en2zh", "", FailingEngine())

    def test_retry_preserves_direction_and_does_not_bypass_gate(self):
        class ScriptedEngine:
            def __init__(self):
                self.prompts = []

            def complete(self, prompt):
                self.prompts.append(prompt)
                return ENGLISH if len(self.prompts) == 1 else ENGLISH + "\n\n" + ENGLISH

        engine = ScriptedEngine()
        result = json.loads(mobile_core.run_translation(CHINESE + "\n\n" + CHINESE, "zh2en", "", engine))
        self.assertEqual(result["errors"], [])
        self.assertEqual(len(engine.prompts), 2)
        self.assertIn("输出 2 段英文", engine.prompts[1])

    def test_map_uses_real_horizontal_svg_with_escaped_labels(self):
        result = json.loads(mobile_core.render_map("# A < B\n## Chapter one\n- A question\n    - A quotation\n"))
        self.assertGreater(result["width"], result["height"])
        self.assertEqual(result["nodes"], 4)
        self.assertIn("A &lt; B", result["svg"])
        self.assertIn("<path ", result["svg"])


if __name__ == "__main__":
    unittest.main()
