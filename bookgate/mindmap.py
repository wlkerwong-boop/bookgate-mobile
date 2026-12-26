# -*- coding: utf-8 -*-
"""把一份大纲 md 画成全书思维导图：横向树、圆角节点、分支分色。

大纲格式（切任务时会给 AI 这个格式，也允许人手写）：

    # 书名
    ## 一级分支（章群 / 主题）
    - 二级：这一章的核心论点
      - 叶子：一句金句关键词（可省）

输出两样：SVG（嵌进 epub 首章，矢量放大不糊）＋ PNG（发群、打印贴墙）。
只用 Pillow 画 PNG（包本来就依赖它），不装浏览器、不联网。
"""
from __future__ import annotations

import html
import math
import os
import re
from copy import deepcopy

INK = "#241f1a"
SOFT = "#6b6257"
PAPER = "#FBF7F0"
# 分支配色：同一色系深浅，避免花哨；第一支用金（和封面一致）
COLORS = ["#3F6B5A", "#8C4A5B", "#3C5A7A", "#7A6238", "#4E6B3F", "#5B4B7A", "#A8843C"]
CENTER = "#8A6A2F"

# (字体文件, ttc 里的第几个字面)：宁可选带生僻字的字面，也不让字变空白
FONT_CANDIDATES = [
    ("/System/Library/Fonts/Supplemental/Songti.ttc", 0),
    ("/System/Library/Fonts/Supplemental/Songti.ttc", 1),   # Songti Bold：Black 缺「彍」这类字
    ("/System/Library/Fonts/Supplemental/Arial Unicode.ttf", 0),
    ("/System/Library/Fonts/Hiragino Sans GB.ttc", 0),
    ("C:/Windows/Fonts/msyh.ttc", 0),
    ("C:/Windows/Fonts/simsun.ttc", 0),
    ("C:/Windows/Fonts/simhei.ttf", 0),
    ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc", 0),
    ("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc", 0),
]


def parse_outline(text: str) -> dict:
    """大纲 md → 树。空行忽略；不认识的层级当上一级的孩子。"""
    title = ""
    branches: list[dict] = []
    for raw in text.splitlines():
        ln = raw.rstrip()
        s = ln.strip()
        if not s:
            continue
        m = re.match(r"^#\s+(.+)$", s)
        if m and not title:
            title = m.group(1).strip()
            continue
        m = re.match(r"^##\s+(.+)$", s)
        if m:
            branches.append({"text": m.group(1).strip(), "children": []})
            continue
        m = re.match(r"^(?:[-*+]|\d+[.、])\s+(.+)$", s)
        if m:
            depth = len(ln) - len(ln.lstrip())
            item = m.group(1).strip()
            if not branches:
                branches.append({"text": "全书要点", "children": []})
            if item[:1] in "「『\"'“”" or depth >= 4:
                if branches[-1]["children"]:
                    branches[-1]["children"][-1]["leaves"].append(item)
                else:
                    branches[-1]["children"].append({"text": item, "leaves": []})
                continue
            if depth <= 2 or not branches[-1]["children"]:
                branches[-1]["children"].append({"text": item, "leaves": []})
            elif depth >= 4 and branches[-1]["children"][-1]["leaves"] is not None:
                branches[-1]["children"][-1]["leaves"].append(item)
            else:
                branches[-1]["children"].append({"text": item, "leaves": []})
            continue
        # 纯文字行：接在最后一个节点后面当补充
        if branches and branches[-1]["children"]:
            branches[-1]["children"][-1]["leaves"].append(s)
        elif branches:
            branches[-1]["children"].append({"text": s, "leaves": []})
    return {"title": title or "全书导图", "branches": branches}


# ---------- 断行与测量 ----------

def _is_cjk(ch: str) -> bool:
    return bool(re.match(r"[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]", ch))


def _tw(text: str, size: float) -> float:
    """粗测宽度：汉字 1em，ASCII 0.55em（SVG 与 PNG 用同一把尺，两边不会错位）。"""
    w = 0.0
    for ch in text:
        w += size if _is_cjk(ch) else size * 0.55
    return w


def wrap(text: str, size: float, max_w: float, max_lines: int = 3) -> list[str]:
    lines: list[str] = []
    cur = ""
    for ch in text:
        if _tw(cur + ch, size) > max_w and cur:
            lines.append(cur)
            cur = ch
            if len(lines) >= max_lines:
                break
        else:
            cur += ch
    if cur and len(lines) < max_lines:
        lines.append(cur)
    # 行尾不许挂着「（“《 这类开场符：挪到下一行；挪完超宽就认了（宁可挤一点，也别空行）
    for i in range(len(lines) - 1):
        while lines[i] and lines[i][-1] in "「『（(《〈“‘":
            if _tw(lines[i][-1] + lines[i + 1], size) > max_w and len(lines[i]) > 1:
                break
            lines[i + 1] = lines[i][-1] + lines[i + 1]
            lines[i] = lines[i][:-1]
    if len(lines) == max_lines and _tw("".join(lines), size) < _tw(text, size):
        last = lines[-1]
        lines[-1] = last[:-1] + "…" if len(last) > 1 else last + "…"
    return lines or [""]


# ---------- 布局 ----------

LEVELS = [
    # (字号, 最大文字宽, 左右内边距, 上下内边距, 节点间距)
    (25, 300, 30, 22, 18),   # 0 中心
    (20, 240, 26, 17, 15),   # 1 分支
    (17, 290, 22, 15, 12),   # 2 论点
    (15, 230, 16, 10, 10),   # 3 叶子（金句/补充，不画框）
]
COL_GAP = 46
ROW_GAP = 14


def _node_box(text: str, level: int) -> tuple[list[str], float, float]:
    size, maxw, padx, pady, _ = LEVELS[level]
    lines = wrap(text, size, maxw)
    w = max(_tw(x, size) for x in lines) * 1.04 + padx * 2
    h = len(lines) * size * 1.45 + pady * 2
    return lines, w, h


def layout(tree: dict) -> dict:
    nodes: list[dict] = []
    cursor = [0.0]          # 纵向游标
    col_x = [0.0] * 4
    widths = [0.0] * 4

    def place(text: str, level: int, branch: int) -> dict:
        lines, w, h = _node_box(text, level)
        widths[level] = max(widths[level], w)
        return {"lines": lines, "level": level, "branch": branch, "w": w, "h": h,
                "text": text}

    def subtree(text: str, level: int, branch: int, kids):
        me = place(text, level, branch)
        if not kids:
            me["y"] = cursor[0]
            cursor[0] += me["h"] + ROW_GAP
            nodes.append(me)
            return me
        placed = [subtree(k["text"], level + 1, branch, k.get("leaves") and
                          [{"text": x, "leaves": []} for x in k["leaves"]] or [])
                  for k in kids]
        top = placed[0]["y"]
        bottom = placed[-1]["y"] + placed[-1]["h"]
        me["y"] = (top + bottom) / 2 - me["h"] / 2
        nodes.append(me)
        return me

    root = place(tree["title"], 0, 0)
    placed_branches = [subtree(b["text"], 1, i, b["children"]) for i, b in enumerate(tree["branches"])]
    if placed_branches:
        top = placed_branches[0]["y"]
        bottom = placed_branches[-1]["y"] + placed_branches[-1]["h"]
        root["y"] = (top + bottom) / 2 - root["h"] / 2
    else:
        root["y"] = 0
    nodes.append(root)

    # 横坐标：每层起点 = 上一层最大宽 + 间隔
    x = 0.0
    for lv in range(4):
        col_x[lv] = x
        x += (widths[lv] or LEVELS[lv][1]) + COL_GAP
    for n in nodes:
        n["x"] = col_x[n["level"]]

    pad = 44
    miny = min(n["y"] for n in nodes)
    for n in nodes:
        n["y"] -= miny
    W = max(n["x"] + n["w"] for n in nodes) + pad * 2
    H = max(n["y"] + n["h"] for n in nodes) + pad * 2
    for n in nodes:
        n["x"] += pad
        n["y"] += pad
    return {"nodes": nodes, "w": W, "h": H, "title": tree["title"]}


def _parent_child_pairs(nodes: list[dict]) -> list[tuple[dict, dict]]:
    """按层级推父子：同分支的 level n 节点，父是它上方最近的一个 level n-1 节点（居中就近）。"""
    if nodes and "node_id" in nodes[0]:
        by_id = {node["node_id"]: node for node in nodes}
        return [(by_id[node["parent_id"]], node) for node in nodes if node["parent_id"] is not None]
    pairs = []
    for n in nodes:
        if n["level"] == 0:
            continue
        cands = [m for m in nodes if m["level"] == n["level"] - 1
                 and (n["level"] - 1 == 0 or m["branch"] == n["branch"])]
        if not cands:
            continue
        cy = n["y"] + n["h"] / 2
        parent = min(cands, key=lambda m: abs((m["y"] + m["h"] / 2) - cy))
        pairs.append((parent, n))
    return pairs


# ---------- SVG ----------

def to_svg(lo: dict) -> str:
    nodes, W, H = lo["nodes"], lo["w"], lo["h"]
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:.0f}" height="{H:.0f}" '
           f'viewBox="0 0 {W:.0f} {H:.0f}">',
           f'<rect width="{W:.0f}" height="{H:.0f}" fill="{PAPER}"/>',
           '<g font-family="Songti SC, Source Han Serif SC, Noto Serif CJK SC, serif">']

    for p, c in _parent_child_pairs(nodes):
        x1, y1 = p["x"] + p["w"], p["y"] + p["h"] / 2
        x2, y2 = c["x"], c["y"] + c["h"] / 2
        mid = (x1 + x2) / 2
        color = CENTER if c["level"] == 1 else COLORS[c["branch"] % len(COLORS)]
        w = 2.2 if c["level"] == 1 else 1.5
        op = 0.65 if c["level"] == 1 else 0.42
        if abs(y2 - y1) < 0.6:
            d = f"M{x1:.1f},{y1:.1f} H{x2:.1f}"
        else:
            r = min(14.0, abs(y2 - y1) / 2, max(6.0, (x2 - x1) / 2))
            sgn = 1 if y2 > y1 else -1
            d = (f"M{x1:.1f},{y1:.1f} H{mid - r:.1f} Q{mid:.1f},{y1:.1f} {mid:.1f},{y1 + sgn * r:.1f} "
                 f"V{y2 - sgn * r:.1f} Q{mid:.1f},{y2:.1f} {mid + r:.1f},{y2:.1f} H{x2:.1f}")
        out.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-opacity="{op}" '
                   f'stroke-width="{w}" stroke-linecap="round"/>')

    for edge in lo.get("edges", []):
        x1, y1, x2, y2, left, right, track_y = edge["route"]
        label = html.escape(edge["relation_label"])
        out.append(f'<g id="{html.escape(edge["id"], quote=True)}"><title>{label}</title>'
                   f'<path d="M{x1},{y1} H{left} V{track_y} H{right} V{y2} H{x2}"'
                   f' fill="none" stroke="{edge["color"]}" stroke-dasharray="5 4"'
                   ' stroke-width="1.4"/>'
                   f'<text x="{(left + right) / 2:.1f}" y="{track_y - 4}" text-anchor="middle"'
                   f' font-size="14" fill="{INK}" stroke="{PAPER}" stroke-width="4"'
                   f' paint-order="stroke">{label}</text></g>')

    for n in nodes:
        lv = n["level"]
        size = LEVELS[lv][0]
        color = CENTER if lv == 0 else COLORS[n["branch"] % len(COLORS)]
        if "node_id" in n:
            attrs = f'id="{html.escape(n["node_id"], quote=True)}"'
            if n["parent_id"] is not None:
                attrs += f' data-parent-id="{html.escape(n["parent_id"], quote=True)}"'
            if lv == 1:
                attrs += f' data-collapsed="{str(n["collapsed"]).lower()}"'
            out.append(f'<g {attrs}><title>{html.escape(n["text"])}</title>')
        if lv == 0:
            out.append(f'<rect x="{n["x"]:.1f}" y="{n["y"]:.1f}" width="{n["w"]:.1f}" '
                       f'height="{n["h"]:.1f}" rx="14" fill="{color}"/>')
            fill, weight = "#FFFFFF", "600"
        elif lv == 1:
            out.append(f'<rect x="{n["x"]:.1f}" y="{n["y"]:.1f}" width="{n["w"]:.1f}" '
                       f'height="{n["h"]:.1f}" rx="12" fill="{color}" fill-opacity="0.92"/>')
            fill, weight = "#FFFFFF", "600"
        elif lv == 2:
            out.append(f'<rect x="{n["x"]:.1f}" y="{n["y"]:.1f}" width="{n["w"]:.1f}" '
                       f'height="{n["h"]:.1f}" rx="10" fill="#FFFFFF" stroke="{color}" stroke-opacity="0.55"/>')
            out.append(f'<rect x="{n["x"]:.1f}" y="{n["y"] + 6:.1f}" width="4" height="{n["h"] - 12:.1f}" '
                       f'rx="2" fill="{color}"/>')
            fill, weight = INK, "400"
        else:
            fill, weight = SOFT, "400"
        ty = n["y"] + (n["h"] - len(n["lines"]) * size * 1.45) / 2 + size * 1.02
        for i, ln in enumerate(n["lines"]):
            out.append(f'<text x="{n["x"] + (n["w"] - _tw(ln, size)) / 2:.1f}" '
                       f'y="{ty + i * size * 1.45:.1f}" font-size="{size}" fill="{fill}" '
                       f'font-weight="{weight}" xml:space="preserve">{html.escape(ln)}</text>')
        if "node_id" in n:
            out.append("</g>")
    out += ["</g>", "</svg>"]
    return "\n".join(out)


def _map_layout(root, connections):
    """Lay out each subtree in its own vertical band and route edges in a gutter."""
    columns = [0.0] * 4
    nodes = []

    def place(node, level, branch, top):
        size, max_width, pad_x, pad_y, _ = LEVELS[level]
        lines = [line for part in node["display_label"].split("\n")
                 for line in wrap(part, size, max_width, 8 if level == 0 else 2)]
        width = max(_tw(line, size) for line in lines) * 1.12 + 2 * pad_x
        height = len(lines) * size * 1.45 + 2 * pad_y
        columns[level] = max(columns[level], width)
        start = len(nodes)
        cursor = top
        children = [] if node.get("collapsed") else node["children"]
        for i, child in enumerate(children):
            cursor += place(child, level + 1, i if level == 0 else branch, cursor) + ROW_GAP
        children_height = cursor - top - ROW_GAP if children else 0
        band = max(height, children_height)
        shift = (band - children_height) / 2
        for child in nodes[start:]:
            child["y"] += shift
        nodes.append({**node, "text": node["label"], "branch": branch, "level": level,
                      "w": width, "h": height, "y": top + (band - height) / 2, "lines": lines})
        return band

    top = 44 + len(connections) * 29
    height = place(root, 0, 0, top) + top + 44
    left = 44 + columns[0] + COL_GAP
    x = [44, left + 370, 0, 0]
    for level in (2, 3):
        x[level] = x[level - 1] + columns[level - 1] + COL_GAP
    by_id = {}
    for node in nodes:
        node["x"] = x[node["level"]]
        by_id[node["node_id"]] = node
    width = max(node["x"] + node["w"] for node in nodes) + 44
    edges = []
    port_usage = {}
    for i, edge in enumerate(connections):
        a, b = by_id[edge["from"]], by_id[edge["to"]]
        a_port, b_port = (port_usage.get(branch["node_id"], 0) for branch in (a, b))
        port_usage[a["node_id"]] = a_port + 1
        port_usage[b["node_id"]] = b_port + 1
        ay = round(a["y"] + a["h"] - 8 - a_port * 5, 1)
        by = round(b["y"] + b["h"] - 8 - b_port * 5, 1)
        edges.append({**edge, "color": COLORS[a["branch"]],
                      "route": [a["x"], ay, b["x"], by, left + 7 + i * 8,
                                left + 342 - i * 8, 44 + i * 29]})
    if width > 1840 or height > 7600:
        raise ValueError("导图画布超出全图渲染上限")
    return {"nodes": nodes, "w": math.ceil(width), "h": math.ceil(height),
            "title": root["label"], "edges": edges}


def render_book_map(result, *, collapsed=(), source_index=None):
    """Render the output of induction, retaining metadata even for hidden nodes."""
    from .induction import check_public

    structure, report = result["structure"], result["report"]
    if report["errors"] or report["dropped_count"] or not report["coverage"] or not all(
            row["covered"] for row in report["coverage"]):
        raise ValueError("导图尚未通过机器校验")
    if source_index is not None and source_index["source_revision"] != structure["source_revision"]:
        raise ValueError("导图与出处索引版本不同")
    titles = {row["chapter_id"]: row["title"] for row in report["coverage"]}
    branches = structure["branches"]
    closed = set(collapsed)
    if closed - {branch["id"] for branch in branches}:
        raise ValueError("未知折叠分支")
    metadata = {}

    def append(node_id, parent_id, label, kind, branch_id, sources, children, **extra):
        locations = []
        for ref in sources:
            cid, aid = ref["chapter_id"], ref["anchor_id"]
            passage = source_index["anchors"][cid][aid] if source_index else {}
            location = {**ref, "chapter_title": titles[cid], "block_index": passage.get("block_index")}
            if type(passage.get("page")) is int:
                location["page"] = passage["page"]
            locations.append(location)
        display = label
        if kind in ("concept", "event", "example", "scene", "quote"):
            level = 2 if kind in ("concept", "event") else 3
            size, max_width, *_ = LEVELS[level]
            lines = wrap(label, size, max_width, 1)
            if kind in ("example", "scene", "quote") or lines[0] != label:
                ref = locations[0]
                place = f'第 {ref["block_index"]} 段' if ref["block_index"] else ref["anchor_id"]
                if "page" in ref:
                    place = f'第 {ref["page"]} 页'
                label_lines = wrap(f'{ref["chapter_title"]} · {place}', size, max_width, 1)
                display = "\n".join([lines[0], label_lines[0]])
        info = {"node_id": node_id, "parent_id": parent_id, "label": label,
                "display_label": display, "branch_id": branch_id, "kind": kind,
                "sources": locations, "child_ids": [child["node_id"] for child in children], **extra}
        metadata[node_id] = info
        return {**info, "children": children}

    def evidence_node(node, branch_id, children):
        return append(node["node_id"], node["parent_id"], node["label"], node["kind"],
                      branch_id, node["sources"], children)

    themes = []
    for i, branch in enumerate(branches):
        bid = branch["id"]
        children = [evidence_node(node, bid, [evidence_node(leaf, bid, []) for leaf in node["leaves"]])
                    for node in branch["nodes"]]
        refs = {}
        for node in branch["nodes"]:
            for child in [node, *node["leaves"]]:
                for ref in child["sources"]:
                    refs[tuple(ref[k] for k in ("item_id", "chapter_id", "anchor_id"))] = ref
        themes.append(append(bid, "root", branch["name"], "theme", bid, refs.values(), children,
                             collapsed=bid in closed, collapsible=True, color=COLORS[i],
                             chapters=branch["chapters"]))
    root = append("root", None, structure["book_title"] + "\n" + structure["thesis"],
                  "root", None, [], themes)
    root["display_label"] = "\n".join(["\n".join(wrap(structure["book_title"], 25, 300, 4)),
                                      "\n".join(wrap(structure["thesis"], 25, 300, 4))])
    check_public([structure, metadata])
    lo = _map_layout(root, structure["connections"])
    svg = to_svg(lo)
    check_public(svg)
    return {"svg": svg, "nodes": metadata, "connections": deepcopy(structure["connections"]),
            "visible_node_ids": [node["node_id"] for node in lo["nodes"]],
            "collapsed": [branch["id"] for branch in branches if branch["id"] in closed],
            "w": lo["w"], "h": lo["h"], "report": deepcopy(report)}


# ---------- PNG ----------

def _covers(font, text: str) -> bool:
    """这个字面有没有这些字：没有的字 PIL 会画出空白，看着就像漏字。"""
    for ch in set(text):
        if ch.isspace():
            continue
        try:
            if font.getmask(ch).getbbox() is None:
                return False
        except Exception:
            return False
    return True


def _font(size: int, need: str = ""):
    from PIL import ImageFont
    for path, idx in FONT_CANDIDATES:
        if not os.path.exists(path):
            continue
        try:
            f = ImageFont.truetype(path, size, index=idx)
        except Exception:
            continue
        if need and not _covers(f, need):
            continue
        return f
    return ImageFont.load_default()


def to_png(lo: dict, path: str, scale: float = 2.0) -> bool:
    try:
        from PIL import Image, ImageDraw
    except Exception:
        return False
    nodes, W, H = lo["nodes"], lo["w"], lo["h"]
    img = Image.new("RGB", (int(W * scale), int(H * scale)), PAPER)
    d = ImageDraw.Draw(img)
    fonts: dict[tuple, object] = {}

    def f(size: float, need: str = ""):
        key = (int(size * scale), need)
        if key not in fonts:
            fonts[key] = _font(key[0], need)
        return fonts[key]

    for p, c in _parent_child_pairs(nodes):
        x1, y1 = (p["x"] + p["w"]) * scale, (p["y"] + p["h"] / 2) * scale
        x2, y2 = c["x"] * scale, (c["y"] + c["h"] / 2) * scale
        mid = (x1 + x2) / 2
        color = CENTER if c["level"] == 1 else COLORS[c["branch"] % len(COLORS)]
        if abs(y2 - y1) < 1:
            pts = [(x1, y1), (x2, y2)]
        else:
            r = min(14.0, abs(y2 - y1) / 2 / scale, max(6.0, (x2 - x1) / 2 / scale)) * scale
            sgn = 1 if y2 > y1 else -1
            pts = [(x1, y1), (mid - r, y1), (mid, y1 + sgn * r),
                   (mid, y2 - sgn * r), (mid, y2), (mid + r, y2), (x2, y2)]
        rgb = tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
        pale = tuple(int(v * 0.5 + 255 * 0.5) for v in rgb) if c["level"] > 1 else rgb
        d.line(pts, fill=pale, width=max(2, int((2.2 if c["level"] == 1 else 1.5) * scale)), joint="curve")

    for n in nodes:
        lv = n["level"]
        size = LEVELS[lv][0]
        color = CENTER if lv == 0 else COLORS[n["branch"] % len(COLORS)]
        box = [n["x"] * scale, n["y"] * scale, (n["x"] + n["w"]) * scale, (n["y"] + n["h"]) * scale]
        r = int((14 if lv == 0 else 12 if lv == 1 else 10) * scale)
        if lv in (0, 1):
            d.rounded_rectangle(box, radius=r, fill=color)
            tcolor = "#FFFFFF"
        elif lv == 2:
            d.rounded_rectangle(box, radius=r, fill="#FFFFFF", outline=color, width=max(1, int(1.4 * scale)))
            d.rounded_rectangle([box[0], box[1] + 6 * scale, box[0] + 4 * scale, box[3] - 6 * scale],
                                radius=int(2 * scale), fill=color)
            tcolor = INK
        else:
            tcolor = SOFT
        ty = n["y"] + (n["h"] - len(n["lines"]) * size * 1.45) / 2 + size * 1.02
        for i, ln in enumerate(n["lines"]):
            w = _tw(ln, size)
            xy = ((n["x"] + (n["w"] - w) / 2) * scale,
                  (ty + i * size * 1.45 - size * 0.2) * scale)
            d.text(xy, ln, font=f(size, ln), fill=tcolor)
    img.save(path, "PNG", optimize=True)
    return True


def build(outline_path: str, out_svg: str, out_png: str | None = None) -> dict:
    tree = parse_outline(open(outline_path, encoding="utf-8").read())
    lo = layout(tree)
    open(out_svg, "w", encoding="utf-8").write(to_svg(lo))
    png = None
    if out_png:
        if to_png(lo, out_png):
            png = out_png
    return {"svg": out_svg, "png": png, "branches": len(tree["branches"]),
            "nodes": len(lo["nodes"]), "w": lo["w"], "h": lo["h"], "title": lo["title"]}
