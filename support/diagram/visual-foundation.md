# Raccoon Research Chart Design System · P2 · Gallery 定稿

漏斗样板已通过人工验收。唯一来源为 theme.py 中的 P2_COLORS、P2_TYPE、P2_FONT、P2_LAYOUT。SVG 直接读取，HTML 用 p2_css() 输出同名 CSS 变量（点转连字符）。旧主题与正式报告样式保留。Gallery 的 15 个组件通过 p2=True 和局部 CSS 使用这套视觉规范，正式报告默认主题保持原样；`support.reports.launch_comparison --p2` 可按次 opt-in 将 P2 应用到完整两期报告及双列排名、矩阵组件。

## 色彩与排版

- 本期 #D27349，基期 #B8B8B2，100% 参照底色 #EDECE7。品牌 #174A7C 留给章节。变化采用深灰箭头，需强调整体方向时才取 delta。数据完整性独立使用 status 和文字。
- 白底 #FFFFFF，主文 #404040，次文 #6B6B6B，网格 #E8E8E5。白字与橙底对比度 3.34∶1，限大号粗体。浅灰只做图形参照。颜色之外同时保留对象名、原值、占比和方向箭头。
- 本地 Noto Sans CJK SC、苹方、微软雅黑、sans-serif 回退，数字 tabular-nums。标题 22/600，副标题 15/400，主值 18/600，常规数值和分类 14/500，坐标、图例、注释 12/400。漏斗反白值 19/700，环节 16/500，原值 16/400。
- 几何单位为 CSS px。无边框、阴影、渐变，直角。主线 3、参考线 2、网格 1、点半径 4。普通条填充率 72%。内边距 16，标题间距 24，标签 8，图例 16，注释 20，行距 16，数值右对齐。漏斗条高 52。
- 数值复用 spec.number 和 Metric.format。整数分组，比例和 pp 默认一位，精度由 metric.precision 覆盖，原值计算后再格式化。真实零保留，缺失为 —。

## 漏斗

五列比例 16/44/14/14/12。各行 r = 本期 / 基期，变化 = (r − 1) × 100%。全图基准宽取绘图区宽度除以 max(1, 所有有效 r)，前景宽为基准宽乘 r，两者共用中心。无效或零基期不绘前景，指数、变化均为 —。本期为零且基期为正时变化为 ↓100.0%。极小值保留几何宽度，标签外置。窄屏环节名上移，原值和变化下置。各行独立比较，不推算逐客转化。

## 重现

从根目录执行 `.venv/bin/python -m support.diagram.tests.visual_review` 生成 outputs/diagram/v2-p2 下的离线验收页、业务样例、边界页、截图和 validation.json。D6、D7 使用任务给定固定样本，不随生产表变化。旧版快照保留在 tests/fixtures/funnel_current.svg。Gallery 在新增 faceted_frequency_distribution 前已按 13 个组件更新 1440px 和 390px 的 26 个截图散列；新增组件的截屏基线尚未重写。另检查 1200、1040、768px 视口。
