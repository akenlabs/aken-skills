#!/usr/bin/env python3
"""Offline smoke tests with fictional data."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from timeline import render  # noqa: E402

ET.fromstring(render(json.loads((ROOT / "templates/timeline.json").read_text(encoding="utf-8"))))
for bad in ([{"label": "x", "start": "2027-02-30"}], [{"label": "x", "start": "2027-02-02", "end": "2027-01-01"}]):
    try:
        render(bad)
    except ValueError:
        pass
    else:
        raise AssertionError(bad)

# A legacy console encoding must not break Chinese output.
env = dict(os.environ, PYTHONIOENCODING="cp1252", PYTHONDONTWRITEBYTECODE="1")


def run(*args):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / args[0]), *args[1:]],
                          capture_output=True, env=env)


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    (tmp / "content.html").write_text("<h1>示例</h1>\n<!-- timeline: timeline.json -->", encoding="utf-8")
    (tmp / "timeline.json").write_bytes((ROOT / "templates/timeline.json").read_bytes())
    args = ["build_page.py", str(tmp / "content.html"), "--title", "示例页面",
            "--project", str(tmp), "--topic", "示例", "--author", "test"]
    first = run(*args)
    assert first.returncode == 0, first.stderr.decode("utf-8")
    result = json.loads(first.stdout.decode("utf-8"))
    assert "<svg" in Path(result["output"]).read_text(encoding="utf-8")
    assert Path(result["preview"]).is_file()
    shutil.rmtree(Path(result["preview"]).parent)
    assert run(*args).returncode != 0, "must not overwrite"

    # Every component in the template must pass the checker.
    (tmp / "all.html").write_bytes((ROOT / "templates/components.html").read_bytes())
    allc = run("build_page.py", str(tmp / "all.html"), "--title", "组件", "--output", str(tmp / "all-out.html"))
    assert allc.returncode == 0, allc.stderr.decode("utf-8")
    shutil.rmtree(Path(json.loads(allc.stdout.decode("utf-8"))["preview"]).parent)

    blocked = [
        "<script>alert(1)</script>",
        "<!--><script>alert(1)</script>-->",
        "<!-- a --!><script>alert(1)</script>-->",
        '<noscript><p title="</noscript><img src=x onerror=alert(1)>"></p></noscript>',
        "<div style='background:url(https://example.com/a)'>x</div>",
        "<div style=background:url(https://example.com/a)>x</div>",
        "<style>a{background:u\\72l(https://example.com/a)}</style>",
        '<style>@\\69mport "https://example.com/a.css";</style>',
        '<style>a{background:image-set("https://example.com/a" 1x)}</style>',
        '<svg><a xlink:href="javascript:alert(1)">x</a></svg>',
        '<a href="java&#9;script:alert(1)">x</a>',
        '<a href="java\nscript:alert(1)">x</a>',
        "<div style='height:100vh'>x</div>",
        '<svg><animate attributeName="href" values="javascript:alert(1)"/></svg>',
        "<!-- timeline: ../outside.json -->",
    ]
    for fragment in blocked:
        (tmp / "content.html").write_text(fragment, encoding="utf-8")
        result = run("build_page.py", str(tmp / "content.html"), "--title", "x",
                     "--output", str(tmp / "bad.html"))
        assert result.returncode != 0 and not (tmp / "bad.html").exists(), fragment

svg = run("timeline.py", str(ROOT / "templates/timeline.json"))
assert svg.returncode == 0, svg.stderr.decode("utf-8")
print("offline tests passed")
