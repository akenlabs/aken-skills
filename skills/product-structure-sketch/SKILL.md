---
name: product-structure-sketch
description: >-
  生成产品打样与结构沟通用的参数化结构线稿（3D 等轴测爆炸线稿 + 专利风格标注版 + 2D 侧视多档尺寸剖面图，同步输出 PNG 与 SVG），并专为下游 AI 3D 渲染与批量配色优化。
  用户说 /product-structure-sketch、生成 CAD 示意图、结构线稿、画专利级爆炸图、打样结构示意图、参数化线稿、画个结构图方便后面配色 时必须使用。
  不做最终写实配色渲染（交给用户自己的图像生成模型），不做包装刀版图、不做商标或专利法律检索。
license: CC-BY-NC-4.0
metadata:
  version: "1.2.0"
allowed-tools:
  - Bash
  - Read
  - Write
---

# Product Structure Sketch（打样用参数化结构线稿）

文中所有文件引用一律相对本 skill 根目录解析，与 Agent 当前工作目录无关。

通过纯 Python 参数化建模脚本（不需要 CAD 软件，只依赖 `numpy + matplotlib`，见下方「环境准备」）按毫米参数等比例绘制中国实用新型专利附图风格的工程线稿，一次输出**审阅标注版 + 下游配色干净版 + 侧视尺寸剖面图**（PNG 300 DPI + 矢量 SVG）。

## 适用场景与边界

- **适用**：枕芯、床垫、模块化分层/插槽/波浪类家居与轻工产品打样前结构确认、工厂沟通、专利交底示意图、以及为下游 AI 3D 渲染与配色打样提供几何锁定的底图。
- **不适用**：复杂自由 3D 曲面（如深耳窝、蝴蝶翼、人体工学异形雕塑）或需要发工厂 CNC 开模的 `.STEP` 实体——遇到此类需求时，向用户说明改用独立 Python venv 的 `build123d` / `CadQuery` 或专业工业 CAD 软件。
- **禁止**：不要直接靠文生图从零生成「假 CAD 线稿」（易出现透视打架、上下层厚度比例失真）。
- **名称口径**：本 skill 产出的是**参数化矢量结构线稿**（PNG + SVG，比例真实但非 1:1 可量取），不是 `.dwg/.dxf/.step` 真 CAD 工程文件；也不是包装刀版图（dieline）。对外交付时说「结构线稿 / 等比例结构示意图」。

## 环境准备

需要 Python 3.9+，以及 `numpy`、`matplotlib`（3.6 或更新）：

```bash
python3 -m pip install -r requirements.txt   # 在本 skill 根目录执行
```

pip 自动装到用户目录（`--user`）也算装好，不用另建虚拟环境；可用 `python3 -c "import numpy, matplotlib"` 确认。装完可在本 skill 根目录运行 `python3 tests/test_offline.py` 自检（Windows 用 `py -3`）。

如果系统 Python 不允许直接安装，先建虚拟环境（`python3 -m venv .venv`，或 `uv venv`），再安装并用该环境的 python 运行脚本。

中文标签：脚本会按 PingFang SC、Microsoft YaHei、Noto Sans CJK SC 等顺序找中文字体。如果输出里中文变成方块，说明本机没有可用的中文字体，安装任一款后重跑。

## 标准工作流（4 步）

### 1. 确认结构与毫米参数

从用户描述、参考图或需求文档中提取并确认：
- 平面尺寸（长 `length_mm` × 宽 `width_mm`）；
- 从上到下的全部独立模块（形态、高度/厚度 mm、软硬度或功能名、是否带侧边织唛标签）；
- 侧视图需要对比哪些组合档位（如 4 层 / 3 层 / 2 层）。

信息齐全直接进入第 2 步；若缺少关键尺寸或模块形态，只问 1 次关键缺口。

### 2. 编写 JSON 规格并运行脚本

优先复用内置预设或生成一份项目内 `spec.json`（完整 schema 见 `references/spec-schema.md`），调用本 skill 的 `scripts/structure_sketch.py`：

```bash
# 使用内置预设快速出图（<skill 根目录> 为本 skill 所在目录）
python3 "<skill 根目录>/scripts/structure_sketch.py" \
  --preset demo-wave-4layer \
  --out-dir "<目标输出目录>" \
  --prefix "demo"

# 使用自定义 JSON 规格（支持任意尺寸/层数/结构）
python3 "<skill 根目录>/scripts/structure_sketch.py" \
  --spec "<项目目录>/spec.json" \
  --out-dir "<目标输出目录>" \
  --prefix "<文件前缀>"
```

若产品出现脚本尚未内置的新几何特征（如梯形槽、中间圆孔等），在项目本地复制扩展脚本并保留相同的「双版本输出规范」。

### 3. 必须视觉自检（不可跳过）

生成完成后，用图片查看工具按原尺寸逐张检查 3 张 PNG（线条质量以 SVG 为准）：
- `<prefix>_exploded_clean.png`：零编号、零虚线、层间距充足无粘连，轮廓线均匀锐利，无隐藏线穿帮；
- `<prefix>_exploded_patent.png`：编号、指引箭头、对齐虚线与底部图例无重叠裁切；
- `<prefix>_side_dimensions.png`：各档高度毫米数值加总无误、文字不压线。

发现标注压线或层距偏挤时，直接调 `explode_gap_mm` 或标注偏移后重跑（<1 秒）。

### 4. 下游衔接：出 3D 写实母图与批量配色

- 始终使用 **`<prefix>_exploded_clean.png`**（严禁用带编号的 `patent` 版！）搭配 1 张真实面料近景实拍图，交给用户自己有权限的、支持「参考图 + 文字指令」的图像编辑模型，出 3D 写实母图；本 skill 不绑定具体模型或网关；
- 母图验收通过后，再仅传母图做单部件同构图批量换色（HEX 色值 + 负向排除），详见 `references/spec-schema.md` 末尾的下游衔接规范。

## 输出目录规范

- 用户已指定目录就直接用；没指定就先问保存路径。禁止写入 skill 目录本身。

## 内置预设速查

以下预设是通用示例，尺寸为演示用，不对应任何真实产品。

| 预设名 | 结构说明 | 尺寸 (mm) |
| --- | --- | --- |
| `demo-wave-4layer` | 波浪顶层 (40–60mm) + 3 片平垫 (30 / 20 / 30mm)，侧视对比 4 / 3 / 2 层 | `500 × 300` |
| `demo-arch-modular` | 双拱槽波浪内芯 + 2 根可互换半圆拱形支撑棒 + 2 片 15mm 增高垫 | `480 × 300` |
| `demo-flat-stack` | 3 层平垫 (25 / 40 / 20mm)，最简单的入门例子 | `400 × 300` |
