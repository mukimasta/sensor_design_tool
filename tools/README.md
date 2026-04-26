# `tools/` 脚本说明

| 文件 | 一句话 |
|------|--------|
| [`splice_fabric_slices_diagonal.py`](splice_fabric_slices_diagonal.py) | 16 / 32 两套 SVG 沿 viewBox 对角线拼接成一张（三角分区） |
| [`clip_svg_upper_left.py`](clip_svg_upper_left.py) | 只保留 `viewBox` 左上象限，裁切路径与圆/矩形描边 |

本目录放与 **SVG 几何处理** 相关的小工具：用 [Shapely](https://shapely.readthedocs.io/) 做与多边形的交集，把结果写回 `path` 的 `d`（以及把圆变成闭合路径），**不使用** `clipPath` / `mask` 做视觉裁剪。路径只支持 `M` / `L` / `Z`（与 `svg.path` 解析一致），复杂曲线需先在导出里折线化。

依赖与主项目一致（见仓库根目录的 `pyproject.toml`），其中这些脚本会用到 **`shapely`**、**`svg.path`**。

在仓库根目录执行：

```bash
uv run python tools/<脚本名>.py ...
```

---

## `splice_fabric_slices_diagonal.py`

**作用：** 把 **16 孔** 与 **32 孔** 两套导出的 SVG，按 **viewBox 正方形的「左上↔右下」对角线** 拼成一张图：

- **对角线右上侧（upper-right 三角形）**：取 **16** 文件里的几何；
- **对角线左下侧（lower-left 三角形）**：取 **32** 文件里的几何。

顶层 `g` 会按块写入（如 `fabric_slices_16_top_right` / `fabric_slices_32_lower_left`），子元素 `id` 会加前缀避免冲突。

**前提：** 两个输入 SVG 的 **`viewBox` 必须一致**（脚本会直接比较），否则退出并提示。

**默认输入 / 输出（无参数，写死相对仓库根的路径）：**

| 输入 | 输出 |
|------|------|
| `files/fabric_slices16.svg` + `files/fabric_slices32.svg` | `files/fabric_slices_16tr_32ll_diagonal.svg` |
| `files/board16.svg` + `files/board32.svg` | `files/board_16tr_32ll_diagonal.svg`（含 `board`、`fabric_slices`、`fiducials` 三块） |

```bash
uv run python tools/splice_fabric_slices_diagonal.py
```

---

## `clip_svg_upper_left.py`

**作用：** 按当前 SVG 的 **`viewBox` 四等分**，只保留 **左上象限**（`viewBox` 的 **min-x、min-y** 那一格），对指定顶层 `g` 内所有 `path` / `circle` / `rect` 做 **真实几何裁切**，并同步把根上的 `viewBox` 与 `width`/`height` 缩成半幅。

实现上 **import 同目录下的 `splice_fabric_slices_diagonal`**，复用其中的 `process_tree`、`clip_path_d`、`clip_circle_to_d` 等逻辑。

**用法：**

```bash
uv run python tools/clip_svg_upper_left.py <输入.svg> [输出.svg] [--id 顶层g的id]
```

- 省略 `输出.svg` 时 **覆盖输入文件**。
- 默认 `--id` 为 `fabric_rings`（需与文件里顶层 `g` 的 `id` 一致）。

**示例：**

```bash
uv run python tools/clip_svg_upper_left.py files/fabric_rings.svg
```

---

## 相关

- 批量把 `files/*.svg` 转成 PDF：见 `fabric_pattern/pdf_export.py` 的 `__main__`，例如  
  `uv run python -m fabric_pattern.pdf_export files`。
