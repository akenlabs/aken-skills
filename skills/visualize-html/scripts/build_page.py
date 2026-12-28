#!/usr/bin/env python3
"""Assemble and validate a self-contained analysis HTML page."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from datetime import date
from html import escape
from html.parser import HTMLParser
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from timeline import render  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PREVIEW_BASE = "/tmp" if os.name != "nt" and os.path.isdir("/tmp") else None
CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:; base-uri 'none'; form-action 'none'"
URL_ATTRS = {"href", "xlink:href", "action", "formaction", "ping"}
# Comment forms that browsers close earlier than Python's HTMLParser does.
ODD_COMMENT = re.compile(r"<!---?>|--!>")
TIMELINE = re.compile(r"<!--\s*timeline:\s*(.*?)\s*-->")


class Checker(HTMLParser):
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.errors = []
        self.stack = []
        self.styles = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"script", "noscript", "iframe", "frame", "object", "embed", "link", "base", "video",
                   "audio", "source", "form", "math", "animate", "set"}:
            self.errors.append(f"不支持 <{tag}>；页面应为无外部依赖的静态 HTML")
        if tag == "meta" and (attrs.get("http-equiv") or "").lower() == "refresh":
            self.errors.append("不支持自动跳转")
        for key, value in attrs.items():
            value = value or ""
            if key.startswith("on"):
                self.errors.append(f"不支持脚本事件属性 {key}")
            if key in {"src", "srcset", "poster", "background"} and not value.startswith("data:"):
                self.errors.append(f"外部或本地资源未内嵌：{key}={value}")
            if key in URL_ATTRS:
                # Browsers drop tabs and newlines inside URLs.
                url = re.sub(r"[\t\r\n]", "", value).strip("".join(map(chr, range(33)))).lower()
                scheme = re.match(r"([a-z][a-z0-9+.-]*):", url)
                if tag == "a":
                    if scheme and scheme.group(1) not in {"http", "https", "mailto"}:
                        self.errors.append(f"不支持的链接协议：{scheme.group(1)}")
                elif not url.startswith(("#", "data:")):
                    self.errors.append(f"资源未内嵌：{key}={value}")
            if key == "style":
                self.styles.append(value)
        if tag == "table":
            scrollable = any(
                "tw" in (a.get("class") or "").split()
                or re.search(r"overflow(?:-x)?\s*:\s*(auto|scroll)", a.get("style") or "")
                for _, a in self.stack
            )
            if not scrollable:
                self.errors.append('表格需要包在 <div class="tw"> 中')
        if tag not in self.VOID:
            self.stack.append((tag, attrs))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break


def validate(page):
    checker = Checker()
    checker.feed(page)
    checker.close()
    errors = list(checker.errors)
    if ODD_COMMENT.search(page):
        errors.append("页面含不规范的 HTML 注释（<!--> 或 --!>）")
    policy = f'<meta http-equiv="Content-Security-Policy" content="{CSP}">'
    if policy not in page.split("<body", 1)[0]:
        errors.append("页面缺少内容安全策略（CSP）声明")
    if re.search(r"\{\{(?:TITLE|CONTENT)\}\}|%%SVG%%", page) or TIMELINE.search(page):
        errors.append("页面仍有未替换的占位符")
    styles = re.findall(r"<style\b[^>]*>(.*?)</style>", page, flags=re.S | re.I) + checker.styles
    for css in styles:
        if "\\" in css:
            errors.append("CSS 不支持反斜杠转义")
        if re.search(r"image-set\s*\(", css, re.I):
            errors.append("CSS 不支持 image-set")
        if re.search(r"@import\b", css, re.I):
            errors.append("CSS 不支持 @import")
        for url in re.findall(r"url\(\s*['\"]?([^'\")]+)", css, re.I):
            if not url.strip().startswith(("data:", "#")):
                errors.append(f"CSS 含未内嵌资源：{url}")
        if re.search(r"\b\d*\.?\d+(?:s|d|l)?v(?:h|b|max|min|w)\b", css, re.I):
            errors.append("CSS 不支持视口高度或宽度单位")
    if not re.search(r"<html\b", page, re.I) or not re.search(r"<body\b", page, re.I):
        errors.append("需要完整的 HTML 文档")
    if errors:
        raise ValueError("；".join(dict.fromkeys(errors)))


def filename_part(value, name):
    value = value.strip()
    if not value or value in {".", ".."} or re.search(r'[/\\:*?"<>|\x00-\x1f]', value):
        raise ValueError(f"{name} 不能为空，也不能包含路径分隔符或文件名禁用字符")
    return value


def assemble(content_path, title):
    content = content_path.read_text(encoding="utf-8")

    def replace(match):
        path = Path(match.group(1)).expanduser()
        if not path.is_absolute():
            path = content_path.parent / path
        if content_path.parent not in path.resolve().parents:
            raise ValueError("时间线 JSON 必须放在内容文件所在目录内")
        data = json.loads(path.read_text(encoding="utf-8"))
        return '<div class="tw timeline-wrap">' + render(data) + '</div><p class="scroll-hint">左右滑动查看完整时间线</p>'

    content = TIMELINE.sub(replace, content)
    template = (ROOT / "templates" / "page.html").read_text(encoding="utf-8")
    # Single pass so text inside content is not treated as a template.
    return re.sub(
        r"\{\{(TITLE|CONTENT)\}\}",
        lambda m: escape(title) if m.group(1) == "TITLE" else content.strip(),
        template,
    )


def write_output(path, page, overwrite):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not overwrite:
        with path.open("x", encoding="utf-8") as f:
            f.write(page)
        return
    fd, tmp = tempfile.mkstemp(prefix=".visualize-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(page)
        os.chmod(tmp, path.stat().st_mode & 0o777 if path.exists() else 0o644)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("content", help="内容 HTML 片段；配合 --check 时为完整页面")
    parser.add_argument("--title", help="页面标题")
    parser.add_argument("--project", help="项目目录")
    parser.add_argument("--topic", help="文件名中的主题")
    parser.add_argument("--author", help="本次生成页面的作者或模型标记")
    parser.add_argument("--output", help="指定输出文件，用于草稿或独立保存")
    parser.add_argument("--overwrite", action="store_true", help="覆盖已有输出文件")
    parser.add_argument("--check", action="store_true", help="检查已有完整页面并生成预览副本")
    args = parser.parse_args()

    try:
        source = Path(args.content).expanduser().resolve()
        if args.check:
            page = source.read_text(encoding="utf-8")
            validate(page)
            output = source
        else:
            if not args.title:
                raise ValueError("缺少 --title")
            page = assemble(source, args.title)
            validate(page)
            project_args = [args.project, args.topic, args.author]
            if args.output:
                if any(project_args):
                    raise ValueError("--output 不能与 --project、--topic、--author 同时使用")
                output = Path(args.output).expanduser().resolve()
            else:
                if not all(project_args):
                    raise ValueError("需要 --project、--topic、--author，或使用 --output")
                project = Path(args.project).expanduser().resolve()
                if not project.is_dir():
                    raise ValueError(f"项目目录不存在：{project}")
                topic = filename_part(args.topic, "topic")
                author = filename_part(args.author, "author")
                output = project / "doc" / f"{date.today():%Y%m%d}-{topic}可视化-{author}.html"
            if output == source:
                raise ValueError("输出文件不能覆盖内容源文件")
            write_output(output, page, args.overwrite)

        preview_dir = Path(tempfile.mkdtemp(prefix="visualize-html-", dir=PREVIEW_BASE))
        preview = preview_dir / "preview.html"
        preview.write_text(page, encoding="utf-8")
        print(json.dumps({"output": str(output), "preview": str(preview)}, ensure_ascii=False))
    except FileExistsError as exc:
        parser.exit(1, f"build_page: 文件已存在，未覆盖：{exc.filename}\n")
    except (ValueError, OSError, TypeError, OverflowError) as exc:
        parser.exit(1, f"build_page: {exc}\n")


if __name__ == "__main__":
    main()
