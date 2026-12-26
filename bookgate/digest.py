#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bookgate.digest —— 读书加工（提取 → 连接 → 转化）的任务包。

这条线不替你"读"，它把一本对照书切成可加工的单元：
每章一份提示词包（含原文段落、要求的输出结构），外加一份笔记骨架。
模型（或你自己）按包写，成品落回同一个目录，后面能直接拼成读书笔记。

三步法的出处：用户 2026-09-03 定的读书工作流（44.01 读书工作流/00阅读流程），
核心原则是"我不读整本书，AI 替我消化，我只要成品和行动"。
"""
from __future__ import annotations

import json
import os

PROMPT = """# 加工任务：{title}

你是读书加工员。下面是一章的中英对照文本。请按三步输出，不要复述原文。

## ① 提取（把书的内容提炼出来）
1. 本章框架：3–7 条，用一句话说清这一章在论证什么
2. 核心论点：每条一句话，标出支撑它的例子（作者自己的案例优先）
3. 金句原文：3–5 条，中文原句 + 英文原句，注明大致位置（本章第几段）

## ② 连接（跟我的项目挂钩）
我已经在做的几条线：{projects}。
逐条回答：这一章的哪个观点，跟我哪条线有关系？关系是什么（可以用在哪、会改掉我现在的什么做法）？
没有关系的，直接写"无关"，不要硬扯。

## ③ 转化（观点为我所用）
3–5 条能直接用的观点，每条配一个**本周就能做完**的动作：动作要具体到"对谁、说什么、什么时候"。
不要写"多练习""要重视"这种没法验收的话。

---

## 本章文本

{text}
"""

SKELETON = """# {title}·读书笔记

> 加工日期：{date}　｜　原文：{en_title}　｜　中译：{zh_edition}

## 一、全书思维导图
（导图由同目录的「导图大纲.md」画成，出书时会自动排成一页图放在书的最前面；
  下面这段文字是它的补充说明，看不看图都能读）

## 二、全书框架
（读完各章后填：这本书从哪来、要解决什么问题、结论是什么）

## 三、逐章要点
{chapters}

## 四、跟我的关系
| 书中观点 | 我的哪条线 | 关系 |
|---|---|---|
|  |  |  |

## 五、能用的动作
- [ ] 
- [ ] 
- [ ] 

## 六、存疑 / 反对
（不同意的地方写在这里，比抄金句有用）
"""


def _chapter_text(ch: dict, limit: int = 200000) -> str:
    """一整章，中英都在：英文在上（缩进引用），中文紧跟。

    早年这里只放中文、还卡了 14000 字上限，结果除最长的几章外全被截断，
    加工时只能回头去翻整本对照 md —— 别再这么干。
    """
    out, used = [], 0
    for it in ch["items"]:
        for line in (it.get("en") or "").split("\n"):
            line = line.strip()
            if line:
                out.append("  > " + line)
                used += len(line)
        for line in (it.get("zh") or "").split("\n"):
            line = line.strip()
            if line:
                out.append(line)
                used += len(line)
        out.append("")
        if used > limit:
            out.append("……（本章超过六万字，后面的直接读 pairs.json）")
            break
    return "\n".join(out)


PROMPT_PLAIN = """# 加工任务：{title}

你是读书加工员。下面是这一章的原文（{lang_note}）。请按三步输出，不要复述原文。

## ① 提取（把书的内容提炼出来）
1. 本章框架：3–7 条，用一句话说清这一章在论证什么
2. 核心论点：每条一句话，标出支撑它的例子（作者自己的案例优先）
3. 金句原文：3–5 条{quote_rule}，注明大致位置（本章第几段）

## ② 连接（跟我的项目挂钩）
我已经在做的几条线：{projects}。
逐条回答：这一章的哪个观点，跟我哪条线有关系？关系是什么（可以用在哪、会改掉我现在的什么做法）？
没有关系的，直接写"无关"，不要硬扯。

## ③ 转化（观点为我所用）
3–5 条能直接用的观点，每条配一个**本周就能做完**的动作：动作要具体到"对谁、说什么、什么时候"。
不要写"多练习""要重视"这种没法验收的话。

---

## 本章文本

{text}
"""


MAP_PROMPT = """# 加工任务：{title}·全书思维导图大纲

你是读书加工员。读完下面各章框架后，只做一件事：把整本书的骨架写成**导图大纲**，格式必须逐字照下面来，多一个字都不要加（不写解释、不写序号套话）：

```
# {title}
## 一级分支（章群或主题，4–7 个）
- 二级：这一章/这一组的核心论点，一句话
  - 「金句关键词」（可选，最多一句）
```

规矩：
1. 一级分支按全书逻辑分群，不要照抄章号；分支名 4–10 个字。
2. 每个分支下 2–5 条论点；论点一句话，不要句号开头的碎词。
3 金句那行用「」包住，只用关键几个字，不要整句抄。
4. 全书只留 4–7 个分支，太多就看不清了。

## 各章框架（先读这个，再写大纲）

{frames}
"""


def detect_lang(text: str) -> str:
    """粗判语种：汉字占非空白字符的一成以上就算中文书。"""
    body = [c for c in text if not c.isspace()]
    if not body:
        return "zh"
    cjk = sum(1 for c in body if "\u4e00" <= c <= "\u9fff")
    return "zh" if cjk / len(body) >= 0.10 else "en"


def run_from_src(root: str, out_dir: str, title: str, projects: str = "",
                 lang: str = "zh") -> dict:
    """手头已有电子书（中文，或英文但不想翻）：直接从 src 切笔记任务。

    和 run() 的区别：不要求 pairs.json，也不要求译文；中文书金句直接引原文，
    英文书金句留英文原句、分析用中文。
    """
    if not (projects or "").strip():
        raise SystemExit("没有填「我的项目」：笔记的「连接」一节要挂到你自己在做的事上。")
    book = json.load(open(os.path.join(root, "book.json")))
    tasks = os.path.join(out_dir, "加工任务")
    os.makedirs(tasks, exist_ok=True)
    made = []
    for ch in book:
        i = ch["i"]
        src = os.path.join(root, "src", ch["file"])
        text = open(src, encoding="utf-8", errors="replace").read().strip() if os.path.isfile(src) else ""
        # 目录页、版权页这类「章」不值得加工：太短就跳过（公版 epub 开头常有）
        if len(text) < 200:
            continue
        name = f'{i:02d}-{(ch.get("title") or "章"):.20s}.md'.replace("/", "_")
        path = os.path.join(tasks, name)
        note_zh = "中文原书，不用翻译"
        rule = "，直接引原文"
        if lang == "en":
            note_zh = "英文原文；分析、连接、转化全部用中文写，不要整段翻译"
            rule = "：英文原句 + 你自己的中文释义（一句就够）"
        open(path, "w", encoding="utf-8").write(PROMPT_PLAIN.format(
            title=f'{title}·{ch.get("title") or ""}', lang_note=note_zh,
            quote_rule=rule, projects=projects, text=text))
        made.append(path)
    frames = "\n".join(f'{c["i"]}. {c.get("title") or ""}' for c in book)
    map_path = os.path.join(out_dir, "导图大纲.md")
    if not os.path.exists(map_path):
        open(map_path, "w", encoding="utf-8").write(MAP_PROMPT.format(title=title, frames=frames))
    chapters_md = "\n".join(f'### {c["i"]}. {c.get("title") or ""}\n（待加工：见加工任务/{c["i"]:02d}）'
                            for c in book)
    note = os.path.join(out_dir, f"{title}-读书笔记.md")
    if os.path.exists(note) and os.path.getsize(note) > 3000:
        note += ".骨架"
    open(note, "w", encoding="utf-8").write(SKELETON.format(
        title=title, date=__import__("datetime").date.today().isoformat(),
        en_title="", zh_edition="原书直读" if lang == "zh" else "英文原书（未翻译）",
        chapters=chapters_md))
    return {"tasks": made, "note": note, "map": map_path}


def run(root: str, out_dir: str, title: str, projects: str = "", timeout_note: str = "") -> dict:
    if not (projects or "").strip():
        raise SystemExit("没有填「我的项目」：笔记的「连接」一节要挂到你自己在做的事上。"
                         "先填一次（向导里会问，存到 ~/Bookgate/我的项目.txt），再切任务。")
    data = json.load(open(os.path.join(root, "pairs.json")))
    tasks = os.path.join(out_dir, "加工任务")
    os.makedirs(tasks, exist_ok=True)
    made = []
    for ch in data["chapters"]:
        name = f'{ch["n"]:02d}-{ch["title"][:20]}.md'.replace("/", "_")
        path = os.path.join(tasks, name)
        open(path, "w").write(PROMPT.format(
            title=f'{title}·{ch["title"]}',
            projects=projects,
            text=_chapter_text(ch)))
        made.append(path)
    chapters_md = "\n".join(f'### {ch["n"]}. {ch["title"]}\n（待加工：见加工任务/{ch["n"]:02d}）\n'
                            for ch in data["chapters"])
    # 全书导图：另给一份大纲任务；它写出来的那几行，就是出笔记时画图的数据源
    frames = "\n".join(f'{ch["n"]}. {ch["title"]}' for ch in data["chapters"])
    map_path = os.path.join(out_dir, "导图大纲.md")
    if not os.path.exists(map_path):
        open(map_path, "w").write(MAP_PROMPT.format(title=title, frames=frames))
    note = os.path.join(out_dir, f"{title}-读书笔记.md")
    # 已经加工好的笔记不许被骨架覆盖（吃过一次亏：重跑一遍，69,000 字的成品没了）
    if os.path.exists(note) and os.path.getsize(note) > 3000:
        note += ".骨架"
    open(note, "w").write(SKELETON.format(
        title=title, date=__import__("datetime").date.today().isoformat(),
        en_title=data["sources"].get("en", ""), zh_edition=timeout_note or "中译本",
        chapters=chapters_md))
    return {"tasks": made, "note": note}
