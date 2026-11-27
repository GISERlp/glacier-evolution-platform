# 泛第三极冰川历史演化可视化平台

**Glacier Historical Evolution Visualization Platform for the Pan-Third Pole**

基于 **Vue 3 + TypeScript + OpenLayers 10 (`WebGLTileLayer` / GeoTIFF COG) + ECharts 5** 构建的泛第三极冰川百年演化（2000–2099）纯静态 WebGIS 科学可视化平台。直接读取云优化 GeoTIFF（COG）与 v2.0 分片统计资产，支持历史模拟（2000–2019）与未来情景预估（2020–2099，SSP1-2.6）连续演进展示，架构已针对 **2,000+ 条冰川 × 100 年** 大规模场景完成轻量化瘦身。

---

## 核心特性

- **高精度 COG 栅格 WebGL 渲染与全时序锁定色标**
  - 直接在 GPU 端渲染 30 m 分辨率 3 波段 Int16 COG：支持 **`剩余冰厚`（默认）** 与 **`累计减薄`（$\Delta H$）** 一键切换，自动高亮 **`已退缩消融区`**（暖珊瑚橙红 `#e85d3f`）与 100% 不透明无边框 **`当年冰川范围`**（无需逐年 GeoJSON 矢量文件）。
  - 全时序严格锁定全局色标刻度（`薄冰增强`、`等距固定`、`极值固定`、`手动范围`），播放与缩放时图例刻度纹丝不动；支持 6 套科学配色下拉切换（冰川经典蓝、深海冰青、消融暖红、蓝红对比、科学翠紫、高寒雪蓝）及一键反转色带。
- **5 套干净简洁底图与弱网隔离引擎**
  - 内置 **`极简浅灰`（默认）**、**`淡雅地形`**、**`极简深灰`**、**`卫星影像`** 与纯本地零外网请求的 **`离线格网`**，自动适配浅/深底图的冰川标注描边、2000 年细灰虚线边界与选中高亮对比度。
  - 远程底图接入独立并发门控（最大 6 并发 + 6.5 s 超时自动中止）与 `maxTilesLoading: 96` 队列隔离，即便弱网或断网也不阻塞本地 COG 逐帧加载；采用样式指纹缓存与 GPU Uniform 不透明度更新，播放期间零着色器重编译。
- **百年连续时间轴与 2019 / 2020 历史-预估分界**
  - 底部 100% 无背景悬浮时间轴支持 **2000–2099** 百年连续拖拽与步进（0.5× / 1.0× / 2.0× / 4.0×），在 `2019 | 2020` 处清晰分隔历史模拟与未来预估；左右直角毛玻璃侧边栏支持平滑飞出/飞入折叠。
- **研究区与单冰川统计分析（面向 2,000+ 条冰川优化）**
  - 全局采用 **Times New Roman（英文与数字）+ 黑体（中文）** 学术排版规范与直角边框风格。
  - 双轴面积/冰储量曲线（小流域自动切换 `Mt` / 大流域使用 `Gt`）与逐年物质平衡柱状图均标注 `2019 | 2020` 分界线与预估底纹，支持点击跳转任意年份；支持单冰川 **`预计消亡年份`** 提示与可搜索虚拟滚动冰川列表；远景低缩放自动按初始面积分级展示标注。

---

## 快速启动

### 环境要求

- Node.js `>= 18.19`（已锁定兼容 Node 18 的依赖版本）
- 现代浏览器（支持 WebGL2 / WebGL）

### 安装与运行

```bash
npm install
npm run dev
```

默认开发服务地址：`http://127.0.0.1:5178`（仓库已内置 5 条冰川 × 2000–2099 年的 `4.73 MB` 示例数据，克隆后开箱即用）。

### 类型检查与生产构建

```bash
npm run typecheck
npm run build
npm run preview
```

---

## 数据预处理与大规模扩展（GDAL 3.13）

前端静态资产位于 `public/data/`，由 `scripts/build_public_data.py` 从原始冰川模拟目录或 ZIP 归档一键生成，支持跨多个 UTM 分带与 2,000+ 条冰川规模。

### 标准输入目录架构（每条冰川仅需 4–6 个核心文件）

```text
冰川数据/                                   # 文件夹或 .zip 压缩包均可
└── RGI60-xx.xxxxx/                         # 文件夹名 = 冰川编号
    ├── accuracy_rank1.csv                  # [可选] NSGA-II 四时段精度验证
    ├── nsga2_calibration.json              # [可选] 校准指标 RMSE / R²
    └── future/ssp126/deltah/               # 或历史单目录 deltah/
        ├── elevation_band/
        │   ├── run_metadata.json           # [必需] 坐标系、范围、分辨率、行列数
        │   └── initial_units.gpkg          # [可选] 2000 年初始精细边界矢量
        └── raster/
            ├── pixel_delta_h_states.npz    # [必需] 逐年冰厚/面积/初始高程矩阵
            └── pixel_delta_h_annual.csv    # [必需] 逐年物质平衡与面积统计
```

### 一键构建 `public/data`

```powershell
python scripts/build_public_data.py `
  --input "D:\path\to\glaciers.zip" `
  --output "public/data" `
  --target-crs EPSG:3857
```

常用可选参数：
- `--scenario auto|historical|ssp126`：默认 `auto` 自动识别单情景百年序列；
- `--historical-end-year 2019`：历史期与预估期分界年份；
- `--future-step 1`：未来期空间 COG 抽帧步长（默认 `1` 逐年全量生成；大区域控盘可设为 `2` 或 `5`）。

### 生成的 v2.0 静态资产结构

```text
public/data/
├── manifest.json                         # v2.0 全局元数据、锁定波段分位数与帧索引
├── cog/
│   ├── basin_2000.cog.tif ... 2099       # 3 波段 Int16 COG (H_t×10, ΔH×10, 有效比例, NoData=-32768)
│   └── basin_elev_init.cog.tif           # 初始冰面高程 Int16 COG (m)
├── vectors/
│   └── glacier_outlines_2000.geojson     # 2000 年初始冰川外边界 (EPSG:4326)
└── stats/
    ├── basin_summary.json                # 轻量全区汇总 + 冰川索引 (2,000 冰川仅 ~0.9 MB)
    ├── years/<YYYY>.json                 # 按年紧凑元组快照 (2,000 冰川仅 ~64 KB/年)
    └── glaciers/<rgiId>.json             # 单冰川完整 100 年序列（点击按需加载）
```

> **提示**：接入 2,000+ 条冰川全量数据时，建议将 `public/data/` 加入 `.gitignore` 并在本地或对象存储独立托管，避免超出 GitHub 仓库体积限制。
