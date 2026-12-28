# Spec JSON Schema & 下游配色衔接规范

## JSON 规格字段说明

```json
{
  "name": "产品名称",
  "length_mm": 600.0,
  "width_mm": 360.0,
  "explode_gap_mm": 86.0,
  "layers_top_to_bottom": [
    {
      "part_no": "1",
      "type": "b_wave",
      "low_mm": 38.0,
      "mid_mm": 28.0,
      "high_mm": 58.0,
      "arch_cavities": { "centers_ratio": [0.22, 0.78], "radius_mm": 42.0 },
      "label": "顶层图例说明",
      "side_label": "1 (侧视短标)",
      "tag": true,
      "tag_pos": 0.22
    },
    {
      "part_no": "2",
      "type": "arch_bars",
      "centers_ratio": [0.22, 0.78],
      "radius_mm": 42.0,
      "label": "双半圆拱形支撑棒",
      "side_label": "2 (Arch Bars)"
    },
    {
      "part_no": "3",
      "type": "flat_pad",
      "thick_mm": 30.0,
      "label": "增高垫片 (30mm)",
      "side_label": "3 (Pad, 30mm)",
      "tag": true,
      "tag_pos": 0.45
    }
  ],
  "side_configs": [
    { "title": "4 Layers", "include_parts": ["1", "2", "3"] }
  ]
}
```

### 支持的层原语（`type`）

| `type` | 必填字段 | 可选字段 | 用途 |
| --- | --- | --- | --- |
| `b_wave` | `low_mm`, `mid_mm`, `high_mm` | `arch_cavities`, `tag`, `tag_pos` | 非对称波浪轮廓枕芯主体（可选底侧半圆拱槽） |
| `flat_pad` | `thick_mm` | `tag`, `tag_pos` | 长方形平垫片 / 增高垫 / 薄垫层 |
| `arch_bars` | `centers_ratio`, `radius_mm` | — | 与 `arch_cavities` 配对的可互换半圆拱形支撑棒 |

---

## 下游 3D 渲染与配色打样衔接

下面是与具体模型无关的做法。使用哪个图像编辑模型由用户决定，本 skill 不提供也不绑定。

1. **输入组合**：`<prefix>_exploded_clean.png`（必须用无数字干净版）+ 1 张真实面料近景图，一起交给支持「多张参考图 + 文字指令」的图像编辑模型。
2. **母图提示词骨架**：
   - 首句锁几何：`Convert this parametric CAD exploded drawing (Image 1) into an ULTRA-REALISTIC, 100% GEOMETRICALLY FAITHFUL 3D commercial product exploded render (studio style), using Image 2 strictly for fabric micro-texture.`
   - 逐层写清颜色（**名称 + HEX + 负向排除**，如 `#1B2A4A, NOT bright royal blue, NOT black`）；
   - 面料参考图只取纹理，在提示词里写明忽略它的颜色，否则成品会被参考图的颜色带偏；
   - 浅色或白色产品的背景用浅暖灰哑光台面 `#ECEAE6`，不用纯白底；
   - 结尾强制：`Strictly NO text, NO numbers, NO labels, NO lines, NO arrows.`
3. **批量试色**：母图验收合格后，仅以母图作为唯一输入图，下达「除目标部件外保持所有像素不变，仅把该部件颜色替换为目标 HEX」的指令，得到同构图的对比变体。
4. **验收**：逐层核对数量、相对厚度和长宽比例是否与线稿一致。AI 渲染图只用于配色沟通，结构以线稿为准，屏幕色不等于实物色。
