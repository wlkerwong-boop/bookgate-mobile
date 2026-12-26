#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bookgate.gates —— 质量闸门：只放行"没丢东西"的译文。

四类闸门，按代价从低到高：
  1. 结构：段数、字数比、英文残留、删改标记
  2. 事实：逐段数字、专名、引号对数、直接引语
  3. 语气：否定词（not/never/no/without → 不没无未别非）
  4. 体裁：术语锁定（同一术语全书只有一种译法）

所有判定只依赖文本本身，不调模型——所以能在每一批翻译后零成本跑一遍。
"""
from __future__ import annotations

import re

CJK = re.compile(r"[\u4e00-\u9fa5]")
WORD = re.compile(r"[A-Za-z][A-Za-z'\-]+")
NUM = re.compile(r"\d[\d,\.]*")
ACRONYM = re.compile(r"\b[A-Z]{2,6}\b")   # NAEP / LGBTQIA+ / OECD 这类通常保留原文
# 罗马数字不是缩写：古籍分节「I. II. III.」被当成缩写，整章会被判「缩写丢失」。
ROMAN = re.compile(r"^(?=[IVXLCDM])M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$")
QUOTE = re.compile(r"[\"“”「」]")
NEG_EN = re.compile(
    r"\b(not|never|no|nothing|none|without|hardly|barely|isn't|aren't|don't|doesn't|didn't|won't|can't|cannot|nor)\b",
    re.I,
)
NEG_ZH = re.compile(r"[不没无未别非]")
# 中→英方向：中文的否定词 → 英文必须有对应的否定形式。
# 只认「明确的否定词」，没收 few / little / lack 这类可正可负的词——误报比漏报更伤。
NEG_ANY_EN = re.compile(
    r"\b(not|never|no|nothing|none|nobody|nowhere|neither|nor|without|hardly|barely|scarcely|"
    r"cannot|unable|impossible|refuse[sd]?|fail(?:s|ed)?|absent|denied?|denies)\b|n't\b",
    re.I,
)
# 中文里这些词带「不 / 无 / 别 / 非 / 未」，但不是否定；先挖掉再查，免得好译文被打回。
# 古籍里的「一作『為』」「一本作…」是版本校记，不是引语；不挖掉会被判成引语丢失。
VARIANT_NOTE = re.compile(r"[（(]?(?:一作|一本作|或作|原作|當作)[「『\"][^」』\"]{0,8}[」』\"]")
ZH_NEG_FALSE = (
    "不过", "不仅", "不但", "不论", "不管", "不断", "不久", "不少", "不同", "不禁", "不由得",
    "无比", "无论", "无数", "无疑", "无妨", "无所谓", "无奈", "非常", "非但", "是非",
    "别人", "别的", "别处", "特别", "分别", "区别", "告别", "类别", "级别", "性别", "个别",
    "识别", "辨别", "差别", "离别", "派别", "未来", "未必", "未免", "莫大", "莫非",
)
# 中文常用"没有否定词却是否定"的句式：才（直到…才）、除非、否则、要不是。
# 文学文本里 "would not begin till" → "要到…才开始" 属于正确译法，
# 逐字对否定词会把好译文判成错译——误报比漏报更伤，所以放行这些结构。
EDIT_MARK = re.compile(r"此处删除|删除此段|[（(【]\s*(删除|省略|待补|TODO|略)\s*[）)】]|\[删除\]")
NEG_ALT_ZH = re.compile(r"[才仅只]|除非|否则|要不|差一点|几乎|难以|谈何|岂")

CN_DIGIT = "零一二三四五六七八九"
CN_UNIT = ["", "十", "百", "千"]


def _cn_under_10000(v: int) -> str:
    """0-9999 的标准中文写法（不带"零"的省略式，够用）。"""
    out, zero = "", False
    for i in range(3, -1, -1):
        d = v // (10 ** i) % 10
        if d == 0:
            zero = bool(out)
            continue
        if zero:
            out += "零"
            zero = False
        out += CN_DIGIT[d] + CN_UNIT[i]
    return out or "零"


def num_cn(n: str) -> set[str]:
    """一个数字在中文里可能怎么写：60 → 六十；200 → 二百/两百；2013 → 二千零一十三/二零一三。"""
    forms = {n}
    if not n.isdigit() or len(n) > 8:
        return forms
    v = int(n)
    if v < 10:
        return forms          # 个位数不收"三/七"：正文里碰巧出现太容易，收了会漏判真缺失
    if v < 10000:
        zh = _cn_under_10000(v)
        forms.add(zh)
        if zh.startswith("二"):
            forms.add("两" + zh[1:])
        forms.add(zh.replace("一十", "十"))            # 十五 / 一十五
    forms.add("".join(CN_DIGIT[int(c)] for c in n))    # 逐位：二零一三
    return {f for f in forms if f}


def nums(text: str) -> set[str]:
    """数字集合，去掉尾部的逗号句点（'2013,' 与 '2013' 视为同一个）。"""
    return {re.sub(r"[,\.]+$", "", x) for x in NUM.findall(text)}


CN_VAL = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "兩": 2, "三": 3, "四": 4,
          "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
CN_MUL = {"十": 10, "百": 100, "千": 1000}
CN_WAN = "万萬"
# 这些「数字样」的词是口语/成语，不是数：十分好看、一点、千万别、一般、一起…
CN_NUM_FALSE = {"十分", "一点", "万一", "千万", "千万", "一般", "一切", "一样", "一起", "一定",
                "一边", "一时", "一些", "一向", "一贯", "一再", "一番", "一旦", "一致", "一共", "两下",
                "一點", "一樣", "一起", "一定", "一邊", "一些", "一向", "一貫", "一再", "一番", "一旦"}


def cn_to_int(s: str) -> int | None:
    """中文数字 → 整数（到「万」为止；'三十'→30、'一千四百'→1400）。"""
    total, section, num = 0, 0, 0
    for ch in s:
        if ch in CN_VAL:
            num = CN_VAL[ch]
        elif ch in CN_MUL:
            section += (num or 1) * CN_MUL[ch]
            num = 0
        elif ch in CN_WAN:
            section = (section + num) * 10000
            total += section
            section = num = 0
        else:
            return None
    return total + section + num


def cn_nums(text: str) -> set[str]:
    """中文里的数字（中→英方向用）。

    只收明确的数（十位以上，或「一九九八」这种年份），单字的「一 / 三」不收——
    正文里「一篇文章」「三四个」满篇都是，收了会把正确译文判成丢数字。
    """
    out: set[str] = set()
    for m in re.finditer(r"[零〇一二三四五六七八九十百千萬万两兩]+", text or ""):
        s = m.group(0)
        if s in CN_NUM_FALSE or len(s) < 2:
            continue
        if re.fullmatch(r"[零〇一二三四五六七八九]{4}", s) and s[0] in "一二〇零九":
            out.add("".join(str(CN_VAL[c]) for c in s).lstrip("0") or "0")   # 一九九八 → 1998
            continue
        if re.search(r"[十百千萬万]", s):
            v = cn_to_int(s)
            if v is not None and v >= 10:
                out.add(str(v))
    return out


def _acronyms(text: str) -> set[str]:
    """缩写集合，去掉罗马数字（I / II / XIV 是分节号，不是缩写）。"""
    return {a for a in ACRONYM.findall(text or "") if not ROMAN.match(a)}


def _num_in_out(n: str, out: str) -> bool:
    """数字 n 在译文里出现没有：'1400' 与 '1,400' 都算。"""
    if n in out:
        return True
    try:
        return f"{int(n):,}" in out
    except ValueError:
        return False


# 中文的双重否定 / 反诘说法：字面上有两个否定，意思是肯定，英文往往没有 not。
# 实测《孙子兵法》第一句「不可不察也」译成 must be examined——不挖掉就会整章误判为否定丢失。
ZH_NEG_DOUBLE = re.compile(
    r"非[^，。；！？]{0,10}不可|不[可不没能会]不|无不|没有不|未尝不|未必不|并非不|不曾不")


def zh_neg_count(text: str) -> int:
    """中文段落里还剩几个否定词：先挖掉双重否定和「不过 / 非常 / 别人」这类假否定。"""
    t = ZH_NEG_DOUBLE.sub("　", text or "")
    for w in ZH_NEG_FALSE:
        if w in t:
            t = t.replace(w, "　")
    return len(NEG_ZH.findall(t))


def zh_has_negation(text: str, min_marks: int = 1) -> bool:
    return zh_neg_count(text) >= min_marks


def cjk_len(text: str) -> int:
    return len(CJK.findall(text))


def word_len(text: str) -> int:
    return len(WORD.findall(text))


def tokens(text: str) -> int:
    """长度单位：汉字按字算，西文按词算。只用 word_len 会把中文书量成"8 个词"。"""
    return cjk_len(text) + word_len(text)


def cjk_majority(text: str) -> bool:
    return cjk_len(text) > word_len(text)


def paragraphs(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", (text or "").strip()) if p.strip()]


def check(src_paras: list[str], out, glossary: dict[str, str] | None = None,
          direction: str = "en2zh") -> list[str]:
    """返回问题列表；空列表 = 通过。

    src_paras: 原文段落（逐段对应）
    out: 译文全文（空行分段），也接受已切好的段落列表
    direction: en2zh（外译中，默认）或 zh2en（中译英）。
        两个方向查的东西一样（段落、数字、否定、引语、术语），只是判据换向：
        中→英时数字要认中文数字、否定词表反过来、英文句子按词算长度。
    """
    errs: list[str] = []
    if isinstance(out, (list, tuple)):
        out = "\n\n".join(out)
    ps = paragraphs(out)
    if not ps:
        return ["空输出"]
    if len(ps) != len(src_paras):
        errs.append(f"段数 {len(ps)}≠{len(src_paras)}")

    src_zh = cjk_majority(" ".join(src_paras[:20]))
    if direction == "zh2en":
        # 中文按字、英文按词：一段中文约 1.5–1.7 字换一个英文词，中位 0.6 左右。
        src_units = sum(cjk_len(p) for p in src_paras)
        out_units = word_len(out)
        # 实测：现代白话 ~0.6 词/字，文言（《孙子兵法》）1.2–1.5 词/字——
        # 区间放这么宽是因为它只用来拦「整段没译」和「重复输出」，截断另有逐段闸门。
        lo, hi = 0.20, 2.60
    else:
        src_units = sum(tokens(p) for p in src_paras)
        out_units = cjk_len(out)
        lo, hi = (0.5, 2.2) if src_zh else (0.9, 3.0)      # 中译中/中译外的合理区间不同
    ratio = out_units / max(src_units, 1)
    if not lo <= ratio <= hi:
        errs.append(f"字数比 {ratio:.2f}")

    if direction == "zh2en":
        # 中→英：查「中文没译干净」；长段中文残留通常是模型偷懒整段没动
        left = cjk_len(out)
        if left >= 8 and left / max(left + word_len(out), 1) > 0.15:
            errs.append(f"中文残留 {left} 字")
    elif re.search(r"([A-Za-z]{3,}\s+){8,}", out):
        errs.append("英文残留")
    if EDIT_MARK.search(out):
        errs.append("出现删改标记")

    num_blank = neg_miss = short = acronym_miss = quote_diff = 0
    for en, zh in zip(src_paras, ps):
        if direction == "zh2en":
            en_q = VARIANT_NOTE.sub("　", en)
        else:
            en_q = en
        if direction == "zh2en":
            miss = [x for x in (nums(en) | cn_nums(en)) if not _num_in_out(x, zh)]
            if miss:
                num_blank += 1
        elif nums(en) and not (nums(zh) or any(f in zh for x in nums(en) if len(x) <= 6
                                               for f in num_cn(x))):
            num_blank += 1
        if direction == "zh2en":
            # 中→英：中文的否定 → 英文必须有 not/never/no/unable 这类形式
            # 单个「不」常是构词成分（不動如山→immovable），英文不带否定词也算对；
            # 一段里有两处以上否定才查，免得好译文被打回。
            if zh_neg_count(en) >= 2 and not NEG_ANY_EN.search(zh):
                neg_miss += 1
        elif not cjk_majority(en) and NEG_EN.search(en) and not (NEG_ZH.search(zh) or NEG_ALT_ZH.search(zh)):
            # 只查"外文进来、中文出去"这一种方向；中文源稿的否定在两边都难对齐，宁可不查
            neg_miss += 1
        if direction == "zh2en":
            sw = cjk_len(en)
            if sw > 40 and word_len(zh) < sw * 0.30:
                short += 1
        else:
            ew = tokens(en)
            if ew > 25 and cjk_len(zh) < ew * 0.55:
                short += 1
        if _acronyms(en) - _acronyms(zh):
            acronym_miss += 1
        # 引语只查"整体改写成转述"：原文有成对的引语，译文一对都没有。
        # 不能比数量：中文会给术语加引号（“示范—反馈—修改”），英文没有，数量天然不等。
        qe, qz = len(QUOTE.findall(en_q)) // 2, len(QUOTE.findall(zh)) // 2
        if qe >= 1 and qz == 0:
            quote_diff += 1

    n = max(len(src_paras), 1)

    def bad(count: int, floor: int = 1) -> bool:
        """单批内按比例判：小批 1 段就算问题，大批允许零星。

        中→英方向阈更宽（至少 2 段、15%）：文言一个「十一」就是「十分之一」，
        一次误报会让这一批永远过不去，整本书卡死——宁可漏报，也要让书出得来。
        """
        if direction == "zh2en":
            return count >= max(2, floor) and count / n > 0.15
        return count >= floor and count / n > 0.1

    if bad(num_blank):
        errs.append(f"整段数字缺失 {num_blank} 段")
    if bad(neg_miss):
        errs.append(f"否定缺失 {neg_miss} 段")
    if bad(short):
        errs.append(f"段落过短 {short} 段（疑似截断）")
    if bad(acronym_miss):
        errs.append(f"缩写丢失 {acronym_miss} 段")
    if bad(quote_diff):
        errs.append(f"引语数量不符 {quote_diff} 段")

    if glossary:
        for zh_term, canonical in glossary.items():
            variants = [v for v in re.split(r"[/／]", canonical) if v]
            if len(variants) > 1:
                seen = {v: out.count(v) for v in variants if out.count(v)}
                if len(seen) > 1:
                    errs.append("术语未锁定 " + "/".join(f"{k}×{v}" for k, v in seen.items()))
    return errs


def style_drift(src: str, out: str, max_drift_pt: float = 5.0, max_ratio: float = 1.15,
                min_sent: int = 20, direction: str = "en2zh") -> dict:
    """句长分布漂移：译文的"长句占比"该跟原文接近，不是越短越好。

    为什么需要这个闸门：腔分把短句当优点，在非虚构里成立；
    但在文学文本里，"把长句劈成三句"就是在削平作者的呼吸。
    实测《黑暗的心》：原文 16% 长句，codex 译成 10%（劈句），
    而腔分把它评为四臂第一——只看腔分会系统性误判文学译稿。

    中→英方向镜像同一把尺子：中文按「。！？」断句、长句算 40 字，
    英文按「.!?」断句、长句算 30 词。
    """
    if direction == "zh2en":
        src_s = [s for s in re.split(r"(?<=[。！？])", src) if cjk_len(s) > 4]
        out_s = [s for s in re.split(r"(?<=[.!?])\s+", out) if len(s.split()) > 2]
        src_long_n, out_long_n = 40, 30
    else:
        src_s = [s for s in re.split(r"(?<=[.!?])\s+", src) if len(s.split()) > 2]
        out_s = [s for s in re.split(r"(?<=[。！？])", out) if cjk_len(s) > 4]
        src_long_n, out_long_n = 30, 40
    if len(src_s) < min_sent or len(out_s) < min_sent:
        return {"ok": True, "reason": "样本不足"}
    if direction == "zh2en":
        en_long = sum(1 for s in src_s if cjk_len(s) > src_long_n) / len(src_s)
        zh_long = sum(1 for s in out_s if len(s.split()) > out_long_n) / len(out_s)
    else:
        en_long = sum(1 for s in src_s if len(s.split()) > src_long_n) / len(src_s)
        zh_long = sum(1 for s in out_s if cjk_len(s) > out_long_n) / len(out_s)
    drift = round((zh_long - en_long) * 100, 1)
    ratio = len(out_s) / len(src_s)
    problems = []
    if abs(drift) > max_drift_pt:
        problems.append(f"长句占比漂移 {drift:+.1f} 点")
    if ratio > max_ratio:
        problems.append(f"句子数增加 {(ratio - 1) * 100:.0f}%（劈句）")
    return {"ok": not problems, "problems": problems, "src_long_pct": round(en_long * 100, 1),
            "out_long_pct": round(zh_long * 100, 1), "drift_pt": drift,
            "sent_ratio": round(ratio, 2)}


def score(text: str) -> dict:
    """翻译腔体检：把"读起来不像中文"拆成几个可数的指标。

    权重是启发式的，不追求绝对准确，只要求同一套尺子量不同的书。
    """
    cjk = cjk_len(text)
    sents = [s for s in re.split(r"[。！？\n]", text) if cjk_len(s) > 3]
    lens = [cjk_len(s) for s in sents] or [0]
    cond = {
        "的": (r"的", 0.30, 30),
        "被": (r"被", 0.60, 1.2),
        "们": (r"们", 0.60, 0.8),
        "代詞": (r"(我们|你们|他们|她们|它们|人们)", 0.12, 12),
        "连接词": (r"(由于|因为|虽然|然而|因此|尽管|此外|同时)", 0.50, 5),
        "伪术语": (r"[^地得]{2}[性度化](?=[，。的是和与在])", 0.90, 1.2),
        "介词冗赘": (r"(关于|对于|在.{0,6}方面|当.{0,8}的时候)", 0.55, 1.5),
        "万能动词": (r"(进行|作出|加以|予以|给予)[一-龥]{2}", 0.70, 0.5),
    }
    hits, total = {}, 0.0
    for name, (pat, w, thr) in cond.items():
        n = len(re.findall(pat, text))
        per_k = n / max(cjk, 1) * 1000
        over = max(0.0, per_k - thr)
        hits[name] = {"n": n, "per_k": round(per_k, 2)}
        total += over * w
    long_pct = 100 * sum(1 for x in lens if x > 45) / max(len(lens), 1)
    total += long_pct * 0.05
    return {
        "score": round(total, 2),
        "cjk": cjk,
        "paras": len(paragraphs(text)),
        "avg_sent_len": round(sum(lens) / max(len(lens), 1), 1),
        "long_sent_pct": round(long_pct, 1),
        "hits": hits,
    }
