#!/usr/bin/env python3
"""Offline smoke test: render every built-in preset plus one custom spec with Chinese labels."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "structure_sketch.py"
PRESETS = ["demo-wave-4layer", "demo-arch-modular", "demo-flat-stack"]
OUTPUTS = ["exploded_clean", "exploded_patent", "side_dimensions"]

try:
    import matplotlib  # noqa: F401
    import numpy  # noqa: F401
except ImportError:
    sys.exit("缺少依赖：先在本 skill 根目录运行 python3 -m pip install -r requirements.txt")

SPEC = {
    "name": "测试样品",
    "length_mm": 400.0,
    "width_mm": 300.0,
    "layers_top_to_bottom": [
        {"part_no": "1", "type": "flat_pad", "thick_mm": 30.0, "label": "上层垫片", "side_label": "1 上层"},
        {"part_no": "2", "type": "flat_pad", "thick_mm": 20.0, "label": "下层垫片", "side_label": "2 下层"},
    ],
    "side_configs": [{"title": "两层", "include_parts": ["1", "2"]}],
}


def render(args, out, prefix):
    r = subprocess.run([sys.executable, str(SCRIPT), *args, "--out-dir", str(out), "--prefix", prefix],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert r.returncode == 0, r.stderr
    for name in OUTPUTS:
        for ext in ("png", "svg"):
            f = out / f"{prefix}_{name}.{ext}"
            assert f.is_file() and f.stat().st_size > 1000, f"缺少或为空：{f.name}"
    return r.stderr


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    for preset in PRESETS:
        err = render(["--preset", preset], tmp, preset)
        assert "Warning" not in err, err
    spec = tmp / "spec.json"
    spec.write_text(json.dumps(SPEC, ensure_ascii=False), encoding="utf-8")
    err = render(["--spec", str(spec)], tmp, "zh")
    if "Glyph" in err or "missing from" in err:
        print("提示：本机没有可用的中文字体，中文标签会显示成方块；安装任一中文字体后重跑。")
    assert not list(ROOT.glob("**/*.png")), "不应向 skill 目录写入输出"

print("offline tests passed")
