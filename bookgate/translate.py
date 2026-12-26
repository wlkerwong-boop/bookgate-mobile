#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bookgate.translate —— 分批翻译 + 断点续跑 + 逐批过闸门。

设计要点（都是踩过坑才写进去的）：
- **一批一文件**：out/<id>.md 存在且过闸门就跳过，崩了重跑不重译。
- **一臂一进程**：同一 id 永不被两个进程写（写 .raw 再 os.replace）。
- **撞额度立刻停**：检测到 limit / quota 就把队列清空，别把额度烧在必败的请求上。
- **闸门不放行就不落盘**：失败批留 fail/<id>.txt 供人看，不污染 out/。
"""
from __future__ import annotations

import json
import os
import queue
import re
import threading
import time
from typing import Callable

from . import gates


DEFAULT_RULES = """你是给中文出版社做非虚构翻译的中译者。

【硬规则】
1. 段落数与输入完全一致（N 段），顺序不变；只输出中文段落，段间空一行，不要编号、不要解释。
2. 事实、数字、人名、书名、研究结论不许改、不许删、不许补。直接引语保留引号。
3. 数字用阿拉伯数字；年代写「20 世纪 50 年代」。
4. 否定不得丢：not / never / no / nothing / without / hardly，中文必须有对应的否定词。
5. 引语标点：英文 "...", he said 译作「……。」他说，不要把英文逗号照搬。
6. 列表编号（1. 2. 3.）单独成段时原样保留。
7. 一段之内最多一个四字成语；禁用网络腔（咱们、大伙儿、实锤、拉满）。
8. 假定原作者是中国人：这句话她会怎么说？念出声不绊嘴才算过。
9. 不许露翻译痕迹：的的不休、被字句滥用、人们、……之一、关于……、当……的时候、进行、作出、加以。
10. 术语按词表，一次锁定，全篇不换。

【专名（实测最容易失分的一条）】
11. 人名、地名、学校名、机构名**一律音译**，不许留英文：Chappaqua→查帕夸，Scarsdale→斯卡斯代尔，
    Sidwell Friends→西德维尔友谊学校；有通行译名的用通行译名（Bard College→巴德学院）。
    只有缩写（NAEP、OECD）、法案编号、文献引注、书名原文可以留英文。
12. 英文缩写第一次出现写成「BC·克雷格（BC）」这种形式，之后直接用。

【引号与标点】
13. 引号统一用中文双引号“……”，不用「」，不用英文引号；引语里的句号照中文习惯放在引号内。
14. 分号、破折号用中文全角；英文的 em dash 译成破折号，不要留 "-"。

【常见硬译，见到了就换】
- intellectual（形容校园文化）→ 智识氛围／思想气息（不是“智性”）
- transmission of a message → 传递／传承（“这一传递”不能说）
- worksheet → 练习册（不是“练习纸”）
- 极简提示：宁可把一个抽象名词拆成动宾短语，也不要留一个“××性／××化”的空壳词。

【词表】
{glossary}
"""

# 文学批次的补丁：长句被劈成短句时带这段重译。
# 为什么单列：非虚构要短句，文学要节奏，同一套规则不能两头讨好。
STYLE_HINT = """
【这一批的额外要求】
这一批是文学文本。原文的长句（从句套从句、并列推进、长定语）必须译成一个长句，
不许拆成两三个短句。判断标准：译文的句子数量应与原文大致相当，多出 10% 以上就算劈句。
宁可句子长一点、拗一点，也不要把它改写成短句串联。
"""


# ── 中→英：规则是英→中的镜像，不是「反过来随便译」 ──────────────────────
# 三处必须换向，不换就会系统性失分：
#   1. 数字：中文常写「三十万」，英文必须落成阿拉伯数字（写成 thirty thousand 闸门查不到）
#   2. 否定：中文的「不/没/无/未」→ 英文的 not/never/no/without（反着查）
#   3. 腔调：英→中防的是「翻译腔中文」，中→英防的是「中式英语」——
#      主谓宾被中文语序拽着走（"In China has many people"），这才是中译英最常见的病
DEFAULT_RULES_ZH2EN = """你是给英语出版社做中文作品英译的译者。读者是英语母语者，不是学中文的人。

【硬规则】
1. 段落数与输入完全一致（N 段），顺序不变；只输出英文段落，段间空一行，不要编号、不要解释。
2. 事实、数字、人名、书名、研究结论不许改、不许删、不许补。直接引语保留引号。
3. 数字一律用阿拉伯数字；年代写「the 1950s」「the 3rd century BC」；中文的「三十万」写 300,000。
4. 否定不得丢：不 / 没 / 无 / 未 / 别 / 非 → not / never / no / nothing / without / hardly。
   中文的「不得不」是双重否定，译成 must / had to，不要照抄成 "not able not to"。
5. 引语标点用英文：中文「……」译作 "..."，引语里的句号放引号内；句中引语标点按英文习惯。
6. 列表编号（1. 2. 3.）单独成段时原样保留。
7. 禁用中式英语：不许按中文语序逐字搬（"In China has many people" ✗）；
   不许省主语省成无主句；不许把动词名词化堆成 "the implementation of the improvement of"；
   不许滥用 "the"（泛指用复数或零冠词）；量词不译（"a sheet of paper" 只在确需时用）。
8. 假定原作者是英语母语者：这句话他本来就会这么写英文吗？念出声不别扭才算过。
9. 不许露翻译痕迹：As we all know / It is well known that 这类中文没有的增补；
   "one of the most important" 堆砌；四字成语逐字直译；"comrade" 式的生硬对应。
10. 术语按词表，一次锁定，全篇不换。

【专名】
11. 人名、地名、机构名用通行英译；没有通行译法的用汉语拼音（姓在前、名在后，不加连字符），
    第一次出现时用括号补中文原名，例如 Sunzi（孙子）、Qufu（曲阜）。已有公认英译的不改（Confucius、Sun Tzu）。
12. 书名：有通行英译用通行的（《孙子兵法》→ The Art of War），没有的用斜体拼音加简要意译；
    引文出处、文献名可以保留原文。

【成语与典故】
13. 成语、典故译意不译字：说得通就用对应的英文习语，说不通用一句白话；
    只在第一次出现、且不理解就影响读懂时，加一个短括号解释（不超过八个词）。

【常见硬译，见到了就换】
- 「有关部门」→ the authorities（不是 the relevant departments）
- 「进一步」→ 具体动作（expand / tighten / speed up），不要一律 further
- 「加强」→ strengthen 之前先想有没有更实的动词（enforce / fund / train）
- 「具有重要意义」→ matters because…，不要写 has important significance
- 中文流水句（一逗到底）要按英文习惯断句，但**不许改变信息块**：一段还是那一段。

【词表】
{glossary}
"""


def load_jobs(root: str) -> dict:
    path = os.path.join(root, "jobs.json")
    if not os.path.exists(path):
        raise SystemExit(f"没有 {path}。先切批：bookgate jobs --root {root}")
    return json.load(open(path))


def build_jobs(root: str, max_words: int = 1800, max_paras: int = 40,
               max_chars: int = 5500) -> dict:
    """按词数切批，绝不切断段落。段数也要设上限。

    为什么有 max_paras：注释本、语录体、书信体里一段往往只有一两行，
    1800 词能装进 170 多段。模型看到 170 段必然并段，闸门按段数一比就整批打回
    （《孙子兵法》Giles 注释本实测 33 批全灭）。40 段是模型还能逐段对齐的量。

    为什么还要 max_chars：注释本的段很长，40 段能有 9,000 字符，译文一超出模型
    单次输出上限就被截断，末尾段落直接消失（同一批连跑两轮都失败）。5,500 字符
    是「一轮能译完」的经验值，超了就拆批。
    """
    book = json.load(open(os.path.join(root, "book.json")))
    jobs = []
    for ch in book:
        text = open(os.path.join(root, "src", ch["file"])).read()
        paras = gates.paragraphs(text)
        # 章标题单独成段就跳过——但「短」不等于「是标题」：中文书第一章第一段
        # 「孫子曰：兵者，國之大事…不可不察也。」只有 31 字，按长度判会整段丢掉。
        # 带句末标点 / 逗号的短段是正文，标题不会这样收尾。
        if paras and len(paras[0]) < 80 and not re.search(r"[。！？.!?，,]", paras[0]):
            paras = paras[1:]
        cur, curw, curc, part = [], 0, 0, 0
        for p in paras:
            w = gates.tokens(p)
            if cur and (curw + w > max_words or len(cur) >= max_paras
                        or curc + len(p) > max_chars):
                jobs.append({"id": f'{ch["i"]:02d}-{part:02d}', "file": ch["i"], "part": part,
                             "paras": cur, "words": curw})
                cur, curw, curc, part = [], 0, 0, part + 1
            cur.append(p)
            curw += w
            curc += len(p)
        if cur:
            jobs.append({"id": f'{ch["i"]:02d}-{part:02d}', "file": ch["i"], "part": part,
                         "paras": cur, "words": curw})
    data = {"files": [c["file"] for c in book], "titles": {c["i"]: c["title"] for c in book}, "jobs": jobs}
    json.dump(data, open(os.path.join(root, "jobs.json"), "w"), ensure_ascii=False, indent=1)
    return data


def prompt_for(job: dict, rules: str, glossary: str, direction: str = "en2zh") -> str:
    n = len(job["paras"])
    body = "\n\n".join(job["paras"])
    target = "英文" if direction == "zh2en" else "中文"
    return (rules.format(glossary=glossary)
            + f"\n【本次任务】共 {n} 段，请输出 {n} 段{target}。\n\n【原文】\n" + body)


def run(root: str, engine, concurrency: int = 3, rules: str | None = None,
        glossary: dict | None = None, max_words: int = 1800, only: set[str] | None = None,
        verbose: bool = True, style_guard: bool = False, direction: str = "en2zh") -> dict:
    if direction not in ("en2zh", "zh2en"):
        raise SystemExit(f"不认识的翻译方向：{direction}（只有 en2zh / zh2en）")
    if rules is None:
        rules = DEFAULT_RULES_ZH2EN if direction == "zh2en" else DEFAULT_RULES
    gl_text = "\n".join(f"{k} {v}" for k, v in (glossary or {}).items()) or "（无）"
    outdir, faildir = os.path.join(root, "out"), os.path.join(root, "fail")
    os.makedirs(outdir, exist_ok=True)
    os.makedirs(faildir, exist_ok=True)
    jobs = load_jobs(root)["jobs"]
    if only:
        jobs = [j for j in jobs if j["id"] in only]

    q: queue.Queue = queue.Queue()
    for i, j in enumerate(jobs):
        q.put((i, j))
    lock = threading.Lock()
    stats = {"ok": 0, "skip": 0, "fail": 0, "quota": 0}

    def work(job: dict) -> tuple[str, str]:
        jid = job["id"]
        dst = os.path.join(outdir, jid + ".md")
        if os.path.exists(dst) and os.path.getsize(dst) > 100:
            if not gates.check(job["paras"], open(dst).read(), glossary, direction=direction):
                return jid, "skip"
        t0 = time.time()
        out = engine.complete(prompt_for(job, rules, gl_text, direction))
        if not (out or "").strip():                    # CLI 偶发空输出（额度抖动/会话异常）：重试一次
            out = engine.complete(prompt_for(job, rules, gl_text, direction))
        if re.search(r"usage limit|rate limit|quota exceeded|too many requests", out or "", re.I):
            return jid, "QUOTA"
        errs = gates.check(job["paras"], out, glossary, direction=direction)
        src_text = "\n\n".join(job["paras"])
        if style_guard and not errs:
            drift = gates.style_drift(src_text, out, min_sent=8, direction=direction)
            if not drift["ok"]:                      # 长句被劈碎：带补丁重译一次，取漂移小的那版
                alt = engine.complete(prompt_for(job, STYLE_HINT + rules, gl_text, direction))
                if not gates.check(job["paras"], alt, glossary, direction=direction):
                    d2 = gates.style_drift(src_text, alt, min_sent=8, direction=direction)
                    if abs(d2["drift_pt"]) < abs(drift["drift_pt"]):
                        out, drift = alt, d2
                note = f" style{drift['drift_pt']:+.1f}"
            else:
                note = ""
        else:
            note = ""
        if any(e.startswith("段数") for e in errs):        # 模型并段/拆段，重试一次
            n = len(job["paras"])
            out = engine.complete(prompt_for(job, rules, gl_text)
                                  + f"\n\n【提醒】上次输出段数不对。必须 {n} 段，段与段之间空一行，不许合并、不许拆分。")
            errs = gates.check(job["paras"], out, glossary, direction=direction)
        if errs:
            open(os.path.join(faildir, f"{jid}.txt"), "w").write(out or "")
            return jid, "FAIL " + ";".join(errs[:3])
        tmp = dst + ".raw"
        open(tmp, "w").write(out)
        os.replace(tmp, dst)
        size = len(gates.WORD.findall(out)) if direction == "zh2en" else len(re.findall(r'[一-龥]', out))
        return jid, f"ok {int(time.time() - t0)}s {size}{'w' if direction == 'zh2en' else 'c'}{note}"

    def worker():
        while True:
            try:
                i, j = q.get_nowait()
            except queue.Empty:
                return
            jid, res = work(j)
            with lock:
                if verbose:
                    print(f"[{i + 1}/{len(jobs)}] {jid} {res}", flush=True)
                k = "ok" if res.startswith("ok") else res if res in ("skip", "fail", "quota") else \
                    "quota" if res == "QUOTA" else "fail"
                stats[k] = stats.get(k, 0) + 1
                if res == "QUOTA":
                    q.queue.clear()

    ts = [threading.Thread(target=worker) for _ in range(max(1, concurrency))]
    [t.start() for t in ts]
    [t.join() for t in ts]
    return stats
