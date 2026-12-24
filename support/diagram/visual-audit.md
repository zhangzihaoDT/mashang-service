# V2.0-P2 视觉审计 · 修改前

基于 main 工作树中尚未提交的 V2 和 13 张 Gallery 样图。D6 输入和旧版实际输出冻结于 tests/fixtures/funnel_d6.json 与 funnel_current.svg。旧图由 registry.render_chart 使用默认 standalone 生成，保留原始字节供逐次对照。未取得最初设计截图。

旧主题中蓝为 #174A7C，陶土为 #C06F45，墨为 #06213D，辅助灰蓝为 #6B7C8F。表中字号为 CSS 像素。

| chart_id | 渲染 | 主色 | 辅色 | 字号 | 布局 | 主题复用 | 问题 |
|---|---|---|---|---|---|---|---|
| compare_line | SVG | 蓝 | 陶土 | 12/14 | 同轴折线 | 部分 | line.py 写死线宽、字体与点半径，图例换行受限 |
| grouped_bar | SVG | 蓝 | 陶土 | 12/13/14 | 成对横条 | 是 | 单位同时出现在轴与标签 |
| grouped_ranked_bar | SVG | 蓝 | 陶土 | 12/13/14 | 同名同行 | 是 | 长标签挤压绘图区 |
| comparison_histogram | SVG | 蓝 | 陶土 | 12/13/14 | 分箱横条 | 是 | 复用分组条固定行高，分箱边界依赖文字 |
| diverging_bar | SVG | 青绿 | 珊瑚红 | 12/13/14 | 对称零轴 | 是 | 正负方向有箭头，颜色容易被解读为好坏 |
| dumbbell | SVG | 蓝 | 陶土 | 12/13/14 | 双点和右侧数值 | 部分 | 点半径独立设置，近值互遮 |
| kpi_comparison | SVG | 蓝 | 陶土及变化色 | 12/18 | 三列 | 是 | 大数字借用标题字级 |
| stacked_100 | SVG | 蓝 | 陶土 | 12/13/14 | 归一堆叠 | 是 | 短段和外置标签的对应依赖图例顺序 |
| indexed_comparison_funnel | SVG | 蓝 | 陶土及红绿 | 12/13/14 | 左对齐六列 | 部分 | 竖线与独立比例列分散视线，窄屏原值合并，零基期报错 |
| matrix_table | HTML | 蓝 | 陶土 | 12/13 | 表格横滚 | 部分 | 依赖报告 CSS，独立表格使用浏览器默认样式 |
| waterfall | SVG | 蓝 | 陶土及红绿 | 13/14 | 浮动横条 | 部分 | 接线和标签边距独立设置 |
| heatmap | SVG | 蓝 | 白 | 12/13/14 | 分块矩阵 | 部分 | 透明度与反白阈值单独设置 |
| dual_ranked_bar | HTML Grid | #F4D9CC | #EDEAE4 | 12–15 | 双列排名 | 否 | 色值、底线、字号与渐变数据条局部定义，当前组橙色与旧 SVG 角色相反 |

## 跨组件观察

- theme.py、report_style.css 重复品牌蓝、变化红绿与状态色。旧折线另有 RGB 色板。Canvas 使用半透明网格和 2px 圆角，HTML 表格使用实色边线。报告卡片阴影与图形白底属于不同层级。
- standalone 的标题、来源在 SVG 内，embedded 由 figcaption 和图注承接。HTML 正文采用系统字体，SVG 使用本地 Noto。报告窄屏已有 332px 单独排版，直接缩放独立 SVG 或打印仍可能缩小字号。
- raster.py 按固定 Chromium 截首个 SVG，2× 提升像素密度，不能补偿布局缩小。quality.py 检查文字边界。Gallery 旧基线为两种视口各 13 个散列。本轮仅漏斗允许变化。
