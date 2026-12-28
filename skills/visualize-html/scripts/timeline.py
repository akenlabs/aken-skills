#!/usr/bin/env python3
"""Generate a static timeline SVG from date ranges. Python 3.9+, standard library only."""
from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from datetime import date, timedelta
from html import escape
from pathlib import Path

WIDTH = 720
RIGHT = 710
FG = "var(--vh-foreground,var(--foreground,#1f2328))"
MUTED = "var(--vh-muted,var(--muted-foreground,#666666))"
BORDER = "var(--vh-border,var(--border,#e5e5e5))"
BG = "var(--vh-background,var(--background,#ffffff))"
DANGER = "var(--vh-destructive,var(--destructive,#dc2626))"
CHARTS = [
    f"var(--chart-{i},{color})"
    for i, color in enumerate(
        ["#3b82f6", "#14b8a6", "#f59e0b", "#8b5cf6", "#ec4899", "#22c55e"], 1
    )
]


def parse_date(value):
    if not isinstance(value, str):
        raise ValueError(f"日期必须是 YYYY-MM-DD 字符串：{value!r}")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"无效日期：{value!r}，应为 YYYY-MM-DD") from None
    if parsed.isoformat() != value:
        raise ValueError(f"无效日期：{value!r}，应为 YYYY-MM-DD")
    return parsed


def width_of(text, size=12):
    return sum(
        size if unicodedata.east_asian_width(ch) in ("W", "F") else size * 0.58
        for ch in str(text)
    )


def wrap(text, limit, size=12):
    lines, current = [], ""
    for ch in str(text):
        if ch == "\n":
            lines.append(current)
            current = ""
        elif current and width_of(current + ch, size) > limit:
            lines.append(current)
            current = ch
        else:
            current += ch
    if current or not lines:
        lines.append(current)
    return lines


def check_keys(obj, allowed, where):
    if not isinstance(obj, dict):
        raise ValueError(f"{where} 必须是对象")
    unknown = set(obj) - set(allowed)
    if unknown:
        raise ValueError(f"{where} 含未知字段：{', '.join(sorted(unknown))}")


def interval(item, where, allowed):
    check_keys(item, allowed, where)
    if "start" not in item:
        raise ValueError(f"{where} 缺少 start")
    start = parse_date(item["start"])
    end = parse_date(item.get("end", item["start"]))
    if end < start:
        raise ValueError(f"{where} 的 end 早于 start")
    return start, end


def add_months(d, n):
    index = d.year * 12 + d.month - 1 + n
    year, month = divmod(index, 12)
    return date(year, month + 1, 1)


def make_ticks(start, end):
    span = (end - start).days
    ticks = []
    if span <= 62:
        step = 1 if span <= 10 else 2 if span <= 21 else 7 if span <= 49 else 10
        current = start
        while current <= end:
            label = f"{current.month}-{current.day:02d}"
            if start.year != end.year and (current == start or (current.month == 1 and current.day <= step)):
                label = f"{current.year}-{current.month:02d}-{current.day:02d}"
            ticks.append((current, label))
            if (end - current).days < step:
                break
            current += timedelta(days=step)
        return ticks

    months = (end.year - start.year) * 12 + end.month - start.month + 1
    step = 1
    for candidate in (1, 2, 3, 6, 12, 24, 60, 120):
        step = candidate
        if months / candidate <= 12:
            break
    current = date(start.year, start.month, 1)
    if current < start:
        if current.year == 9999 and current.month == 12:
            return ticks
        current = add_months(current, 1)
    while current <= end:
        index = current.year * 12 + current.month - 1
        aligned = (current.month - 1) % step == 0 if step <= 12 else (
            current.month == 1 and current.year % (step // 12) == 0
        )
        if step > 12:
            aligned = current.month == 1 and (index // 12) % (step // 12) == 0
        if aligned:
            if step >= 12:
                label = f"{current.year}年"
            elif start.year != end.year and (not ticks or current.month == 1):
                label = f"{current.year}年{current.month}月"
            else:
                label = f"{current.month}月"
            ticks.append((current, label))
        if (end.year - current.year) * 12 + end.month - current.month < 1:
            break
        current = add_months(current, 1)
    return ticks


def render(data):
    if isinstance(data, list):
        data = {"rows": data}
    check_keys(data, ["title", "start", "end", "rows", "milestones", "shutdowns"], "时间线")
    rows = data.get("rows", [])
    milestones = data.get("milestones", [])
    shutdowns = data.get("shutdowns", [])
    for name, value in (("rows", rows), ("milestones", milestones), ("shutdowns", shutdowns)):
        if not isinstance(value, list):
            raise ValueError(f"{name} 必须是数组")
    if not rows and not milestones:
        raise ValueError("时间线至少需要一个 rows 或 milestones")

    parsed_rows = []
    all_dates = []
    for i, row in enumerate(rows):
        a, b = interval(row, f"rows[{i}]", ["label", "start", "end", "note", "color", "note_position"])
        if row.get("label") is None:
            raise ValueError(f"rows[{i}] 缺少 label")
        color = row.get("color", i % 6 + 1)
        if isinstance(color, bool) or not isinstance(color, int) or not 1 <= color <= 6:
            raise ValueError(f"rows[{i}].color 必须是 1–6 的整数")
        if row.get("note_position", "auto") not in ("auto", "right", "left", "below"):
            raise ValueError(f"rows[{i}].note_position 必须是 auto、right、left 或 below")
        parsed_rows.append((row, a, b, CHARTS[color - 1]))
        all_dates += [a, b]

    parsed_marks = []
    for i, mark in enumerate(milestones):
        check_keys(mark, ["date", "label", "type"], f"milestones[{i}]")
        if "date" not in mark or mark.get("label") is None:
            raise ValueError(f"milestones[{i}] 需要 date 和 label")
        kind = mark.get("type", "default")
        if kind not in ("default", "danger"):
            raise ValueError(f"milestones[{i}].type 必须是 default 或 danger")
        d = parse_date(mark["date"])
        parsed_marks.append((d, str(mark["label"]), DANGER if kind == "danger" else FG))
        all_dates.append(d)

    parsed_shades = []
    for i, shade in enumerate(shutdowns):
        a, b = interval(shade, f"shutdowns[{i}]", ["start", "end", "label"])
        parsed_shades.append((a, b, str(shade.get("label") or "停工")))
        all_dates += [a, b]

    start = parse_date(data["start"]) if "start" in data else min(all_dates)
    end = parse_date(data["end"]) if "end" in data else max(all_dates)
    if end < start:
        raise ValueError("时间线 end 早于 start")
    if any(d < start or d > end for d in all_dates):
        raise ValueError("存在超出时间线 start/end 范围的日期")

    labels = [str(row["label"]) for row, *_ in parsed_rows]
    longest = max([width_of(line) for label in labels for line in label.split("\n")] or [0])
    left = min(180, max(110, longest + 16))
    # Keep the original sample's label column when labels are moderately long.
    if 110 < longest + 16 <= 150:
        left = 150
    plot_width = RIGHT - left - 10
    span = (end - start).days

    def x(d):
        if span == 0:
            return left + plot_width / 2
        return left + plot_width * (d - start).days / span

    def text(tx, ty, content, fill=FG, size=12, anchor="start", weight=None):
        extra = f' font-weight="{weight}"' if weight else ""
        return (
            f'<text x="{tx:.1f}" y="{ty:.1f}" fill="{fill}" font-size="{size}" '
            f'text-anchor="{anchor}"{extra}>{escape(str(content))}</text>'
        )

    # Place milestone labels into separate lanes when they overlap.
    lanes = []
    placed_marks = []
    for d, label, color in sorted(parsed_marks, key=lambda m: m[0]):
        xx = x(d)
        label_lines = wrap(label, 220)
        # Keep each milestone to a single line by limiting width only through wrapping.
        w = max(width_of(line) for line in label_lines)
        candidates = [
            (xx, "middle", xx - w / 2),
            (xx - 4, "end", xx - 4 - w),
            (xx + 4, "start", xx + 4),
        ]
        candidates = [c for c in candidates if c[2] >= 0 and c[2] + w <= WIDTH]
        if not candidates:
            candidates = [(0, "start", 0)]
        lane = 0
        chosen = None
        while chosen is None:
            if lane == len(lanes):
                lanes.append([])
            for candidate in candidates:
                lo = candidate[2]
                hi = lo + w
                if not any(lo < b + 8 and hi > a - 8 for a, b in lanes[lane]):
                    chosen = candidate
                    break
            if chosen is None:
                lane += 1
        tx, anchor, lo = chosen
        hi = lo + w
        lanes[lane].append((lo, hi))
        placed_marks.append((xx, tx, anchor, label_lines, color, lane))

    lane_height = max([len(m[3]) for m in placed_marks] or [1]) * 15 + 3
    marks_top = 4
    axis_y = marks_top + len(lanes) * lane_height + 12
    top = axis_y + 12

    # Compute row layout before drawing backgrounds.
    layout = []
    y = top + 6
    for row, a, b, color in parsed_rows:
        xa, xb = x(a), x(b)
        label_lines = wrap(row["label"], left - 14)
        note = str(row.get("note") or "")
        position = row.get("note_position", "auto")
        nw = width_of(note, 11)
        fits_right = xb + 6 + nw <= WIDTH
        fits_left = xa - 6 - nw >= left
        if position == "auto":
            position = "right" if fits_right else "left" if fits_left else "below"
        elif position == "right" and not fits_right:
            position = "left" if fits_left else "below"
        elif position == "left" and not fits_left:
            position = "right" if fits_right else "below"
        note_lines = wrap(note, RIGHT - left, 11) if note and position == "below" else []
        height = max(40, len(label_lines) * 16 + 16)
        if note_lines:
            height = max(height, 32 + len(note_lines) * 15 + 8)
        layout.append(dict(row=row, a=a, b=b, color=color, xa=xa, xb=xb, y=y,
                           labels=label_lines, note=note, position=position,
                           note_lines=note_lines, height=height))
        y += height

    bottom = y + 2
    legend = []
    ly = bottom + 18
    for a, b, label in parsed_shades:
        legend.append(
            f'<rect x="{left:.1f}" y="{ly-10:.1f}" width="12" height="12" rx="2" '
            f'fill="{DANGER}" opacity="0.18"/>'
        )
        legend.append(text(left + 18, ly, f"{label}（{a.isoformat()} 至 {b.isoformat()}）", MUTED, 11))
        ly += 18
    height = int(ly - 8 if legend else bottom + 8)

    title = escape(str(data.get("title", "时间线")))
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" class="timeline" viewBox="0 0 {WIDTH} {height}" '
        f'width="100%" height="{height}" role="img" aria-label="{title}" '
        f'style="display:block;max-width:{WIDTH}px;height:auto" font-size="12">',
        f"<title>{title}</title>",
    ]

    for a, b, label in parsed_shades:
        out.append(
            f'<rect x="{x(a):.1f}" y="{top-4:.1f}" width="{max(1, x(b)-x(a)):.1f}" '
            f'height="{bottom-top+4:.1f}" fill="{DANGER}" opacity="0.09">'
            f"<title>{escape(label)}</title></rect>"
        )

    last_right = -1000
    axis_labels = []
    for d, label in make_ticks(start, end):
        xx = x(d)
        w = width_of(label, 12)
        if xx + 3 + w <= WIDTH:
            tx, anchor, lo = xx + 3, "start", xx + 3
        else:
            tx, anchor, lo = xx - 3, "end", xx - 3 - w
        out.append(
            f'<line x1="{xx:.1f}" y1="{top-6:.1f}" x2="{xx:.1f}" y2="{bottom:.1f}" stroke="{BORDER}"/>'
        )
        if lo >= last_right + 6:
            axis_labels.append(text(tx, axis_y, label, MUTED))
            last_right = lo + w

    for item in layout:
        row, yy = item["row"], item["y"]
        xa, xb = item["xa"], item["xb"]
        for j, line in enumerate(item["labels"]):
            out.append(text(0, yy + 15 + j * 16, line))
        tooltip = escape(f'{row["label"]}：{item["a"].isoformat()} 至 {item["b"].isoformat()}')
        if item["a"] == item["b"]:
            cy = yy + 11
            out.append(
                f'<path d="M {xa:.1f} {cy-7:.1f} L {xa+7:.1f} {cy:.1f} '
                f'L {xa:.1f} {cy+7:.1f} L {xa-7:.1f} {cy:.1f} Z" fill="{item["color"]}">'
                f"<title>{tooltip}</title></path>"
            )
        else:
            out.append(
                f'<rect x="{xa:.1f}" y="{yy:.1f}" width="{max(2, xb-xa):.1f}" height="22" rx="4" '
                f'fill="{item["color"]}" opacity="0.85"><title>{tooltip}</title></rect>'
            )

    for xx, tx, anchor, lines, color, lane in placed_marks:
        line_top = marks_top + lane * lane_height + len(lines) * 15
        out.append(
            f'<line x1="{xx:.1f}" y1="{line_top:.1f}" x2="{xx:.1f}" y2="{bottom:.1f}" '
            f'stroke="{color}" stroke-dasharray="4 3"/>'
        )
        for j, line in enumerate(lines):
            out.append(text(tx, marks_top + lane * lane_height + 12 + j * 15, line, color, 12, anchor, 600))

    # Draw notes last, with a background halo so vertical lines do not cut through text.
    out.append(
        f'<g style="paint-order:stroke;stroke:{BG};stroke-width:3px;stroke-linejoin:round">'
    )
    out.extend(axis_labels)
    for item in layout:
        note, yy = item["note"], item["y"]
        if not note:
            continue
        if item["position"] == "right":
            offset = 12 if item["a"] == item["b"] else 6
            out.append(text(item["xb"] + offset, yy + 15, note, MUTED, 11))
        elif item["position"] == "left":
            offset = 12 if item["a"] == item["b"] else 6
            out.append(text(item["xa"] - offset, yy + 15, note, MUTED, 11, "end"))
        else:
            for j, line in enumerate(item["note_lines"]):
                out.append(text(left, yy + 37 + j * 15, line, MUTED, 11))
    out.append("</g>")
    out.extend(legend)
    out.append("</svg>")
    return "\n".join(out)


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="JSON 文件；- 表示标准输入")
    parser.add_argument("-o", "--output", help="输出 SVG 文件；省略则输出到标准输出")
    args = parser.parse_args()
    try:
        raw = sys.stdin.buffer.read().decode("utf-8") if args.input == "-" else Path(args.input).expanduser().read_text(encoding="utf-8")
        svg = render(json.loads(raw))
        if args.output:
            Path(args.output).expanduser().write_text(svg + "\n", encoding="utf-8")
        else:
            print(svg)
    except (ValueError, OSError, TypeError, OverflowError) as exc:
        parser.exit(1, f"timeline: {exc}\n")


if __name__ == "__main__":
    main()
