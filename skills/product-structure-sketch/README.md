# product-structure-sketch

**按毫米尺寸画出产品的结构线稿，打样前和工厂、设计、配色沟通用。**

属于 [Aken Skills](https://github.com/akenlabs/aken-skills)：给管理者用的 Agent Skills。

[![License: CC BY-NC 4.0](https://img.shields.io/badge/license-CC%20BY--NC%204.0-lightgrey.svg)](https://github.com/akenlabs/aken-skills/blob/main/LICENSE)

告诉 Agent 产品的长宽和每一层的形状、厚度，它用 Python 脚本一次画出三张图（PNG + SVG）：

- 干净的爆炸线稿：没有编号和虚线，可以交给你自己的图像模型做写实配色图；
- 专利附图风格的标注版：给自己审阅，或者发给工厂沟通；
- 侧视尺寸图：几种叠放组合的总高度对比。

适合枕芯、床垫、分层垫片、插槽和波浪结构这类分层叠放的产品。复杂曲面和需要开模的 `.STEP` 文件不在范围内。

## 安装

```bash
npx -y skills add akenlabs/aken-skills --skill product-structure-sketch -g -y
```

然后在 skill 目录安装依赖并自检：

```bash
python3 -m pip install -r requirements.txt
python3 tests/test_offline.py
```

需要 Python 3.9+。Windows 把 `python3` 换成 `py -3`。

## 使用

> 帮我画一个 500 × 300 的枕头结构线稿：顶层波浪 40–60mm，下面三片平垫 30、20、30mm。

图片保存到你指定的目录。内置三个演示预设：`demo-wave-4layer`、`demo-arch-modular`、`demo-flat-stack`。

## 注意

- 线稿按毫米等比例绘制，但不是工程图，不能直接量取或作为开模、专利和侵权的依据。
- 没公开的产品尺寸和图纸，发给第三方之前先确认。
- 中文字体回退只在 macOS 上实测过。

## 许可证与使用边界

与仓根相同：[CC BY-NC 4.0](https://github.com/akenlabs/aken-skills/blob/main/LICENSE)。商业使用请联系 [ken@akenlabs.com](mailto:ken@akenlabs.com)。完整边界说明见仓根 [README](https://github.com/akenlabs/aken-skills/blob/main/README.md)。
