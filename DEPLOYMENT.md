# 项目迁移部署与新增冰川数据预处理指南

本文档面向 **泛第三极冰川历史演化可视化平台（`glacier-viewer`）** 的跨设备 Git 迁移部署、生产运维，以及后续接入新冰川模拟结果时的标准数据预处理流程。

---

## 一、架构总览：代码与大数据分离

本平台为纯静态前端 WebGIS 应用（Vue 3 + TypeScript + OpenLayers 10 + ECharts 5 + Vite），**无后端数据库依赖**。代码与静态数据采用分离式设计：

| 资产目录 | 当前规模 | 内容说明 | 是否纳入 Git |
| :--- | :--- | :--- | :--- |
| `src/`、`scripts/`、`vite.config.ts` 等 | ~0.3 MB | 前端源码、外挂数据中间件、并行 ETL 脚本、启动脚本 | **是** |
| `public/data/` | **4.73 MB**（209 文件） | 5 条示例冰川 × 2000–2099 年演示资产 | **是**（Clone 后开箱即用） |
| `data/` | **2.87 GB**（1,391 文件） | 1,187 条全量冰川 × 2000–2099 年 COG 与分片统计 | **否**（`.gitignore` 已排除） |

### 自动挂载机制（见 `vite.config.ts`）

使用 `npm run dev` 或 `npm run preview` 启动时，`localDataMountPlugin()` 会按以下优先级自动解析 `/data/*` 请求，并原生支持 COG 必需的 **HTTP 206 Range 分片读取**与 `Cache-Control: no-transform`：

1. **环境变量 `GLACIER_DATA_DIR`**（当该目录下存在 `manifest.json`）
2. **项目根目录 `<repo>/data/`**（当存在 `data/manifest.json`）
3. **内置演示数据 `<repo>/public/data/`**（前两者均不存在时自动回退）

> **优势**：执行 `npm run build` 时不会把数 GB 的 `data/` 重复拷贝进 `dist/`；后续更新或替换 `data/` 目录时，**无需重新构建前端**。

---

## 二、使用 Git 将系统迁移部署到新设备

### 2.1 目标设备环境要求

| 用途 | 必需软件 | 版本要求 |
| :--- | :--- | :--- |
| **运行可视化平台（展示 / 部署）** | Git、Node.js（含 npm） | Node.js `>= 18.19`（推荐 20 LTS 或 22 LTS） |
| **执行新增冰川数据预处理（可选）** | Python + GDAL（含 `gdalinfo`）+ NumPy | Python `3.10–3.13`，GDAL `>= 3.6`（推荐 `3.13.x`） |

> 仅部署运行前端展示系统时，**无需安装 Python 或 GDAL**。

### 2.2 Clone 代码并快速启动（先跑通演示数据）

```bash
# 1. 拉取仓库（若为 Private 仓库，请先配置 SSH Key、gh auth login 或 PAT）
git clone https://github.com/GISERlp/glacier-evolution-platform.git glacier-viewer
cd glacier-viewer

# 2. 安装前端依赖（基于 package-lock.json 精确还原）
npm ci
# 如需宽松安装，也可用 npm install

# 3. 生产构建（TypeScript 类型检查 + Vite 打包）
npm run build

# 4. 启动生产预览服务（默认 http://127.0.0.1:4178）
npm run preview
```

浏览器打开 `http://127.0.0.1:4178`，确认内置的 5 条示例冰川可正常加载和播放。

* 本地开发调试：`npm run dev`（默认 `http://127.0.0.1:5178`）。
* Windows 一键构建并启动生产服务（自动检测端口占用，不会误杀已有服务）：
  ```powershell
  .\scripts\start-glacier-public.ps1
  # 已构建过 dist/ 时可跳过构建：
  .\scripts\start-glacier-public.ps1 -SkipBuild -Port 4178
  ```

### 2.3 局域网 IP 或自定义域名访问

1. **允许局域网 / 远程 IP 访问**：
   `package.json` 的默认脚本包含 `--host 127.0.0.1`（命令行参数优先级高于 `vite.config.ts`）。如需其他设备通过局域网 IP 访问，启动时需显式指定 `--host 0.0.0.0`：
   ```bash
   npm run preview -- --host 0.0.0.0 --port 4178
   ```
   同时确保目标机防火墙放行 `4178` 端口。
2. **通过自定义域名访问（反代 / Cloudflare Tunnel 等）**：
   Vite 会校验请求 `Host` 头。若启用新域名，请将其加入 `vite.config.ts` 中的 `ALLOWED_TUNNEL_HOSTS` 数组（当前已内置 `glacier.ptpe.cloud`）后重启服务。

### 2.4 迁移全量数据目录（`data/`，2.87 GB）

将源设备上的 `glacier-viewer/data/` 完整目录传输至目标设备。因 COG 文件内部已经采用 DEFLATE 压缩，归档传输时建议**不重复压缩**（速度最快）：

```powershell
# 源设备：归档打包（不压缩），打包完成后拷贝至目标设备
cd D:\a_lp\冰川\glacier-viewer
tar -cf ..\glacier_data.tar data
```

```bash
# 若目标设备为 Linux 服务器，推荐直接使用 rsync 增量同步（支持断点续传）
rsync -avh --progress ./data/ user@target-server:/srv/glacier-viewer/data/
```

传输完成后，在目标设备任选以下一种方式挂载（**无需重新 `npm run build`**）：

* **方式 A（推荐，最省事）**：直接解压/放置到仓库根目录 `glacier-viewer/data/`（确保存在 `glacier-viewer/data/manifest.json`），重启 `npm run preview` 即可自动切换为全量 1,187 条冰川数据。
* **方式 B（数据存放在独立磁盘/路径）**：通过环境变量 `GLACIER_DATA_DIR` 指定数据目录后启动：
  ```powershell
  # Windows PowerShell
  $env:GLACIER_DATA_DIR = "E:\glacier-data"
  npm run preview -- --host 0.0.0.0 --port 4178
  ```
  ```bash
  # Linux / macOS
  GLACIER_DATA_DIR=/mnt/ssd/glacier-data npm run preview -- --host 0.0.0.0 --port 4178
  ```

### 2.5 生产环境常驻运行方案

#### 方案 1：PM2 守护 `vite preview`（配置最简，推荐中小并发）

直接复用 `vite.config.ts` 中已封装好的 HTTP 206 Range 中间件与外挂数据能力：

```bash
npm install -g pm2
pm2 start npm --name "glacier-viewer" -- run preview -- --host 0.0.0.0 --port 4178
pm2 save
```

#### 方案 2：Nginx 静态托管（标准 Linux 服务器 / 高并发）

由 Nginx 托管 `dist/`，并将 `/data/` 指向外挂全量数据目录。**关键要求：对 `*.cog.tif` 必须关闭 `gzip` 并保留 `Accept-Ranges` 与 `no-transform`，否则会破坏 OpenLayers 的 COG HTTP 206 字节分片加载。**

```nginx
server {
    listen 80;
    server_name your-domain.example.com;

    root /srv/glacier-viewer/dist;
    index index.html;

    location / {
        try_files $uri $uri/ /index.html;
    }

    # 外挂数据目录（若数据在其他磁盘，可在 /srv/glacier-viewer/data 建立软链接指向目标目录）
    location ^~ /data/ {
        root /srv/glacier-viewer;
        add_header Cache-Control "public, max-age=3600";
        add_header Accept-Ranges bytes;

        location ~* \.cog\.tif$ {
            gzip off;
            add_header Cache-Control "public, max-age=3600, no-transform";
            add_header Accept-Ranges bytes;
        }
    }
}
```

### 2.6 日常代码迭代更新

在开发机提交并推送代码后，目标设备执行：

```bash
git pull origin main
npm ci          # 仅当 package.json / package-lock.json 变更时需要
npm run build
# 重启服务（如 pm2 restart glacier-viewer）；本地 data/ 不会受 git pull 影响
```

---

## 三、后续加入新冰川的预处理工作流

前端读取的是经统一网格镶嵌、金字塔构建与全区统计汇总后的 v2.0 静态资产。本节完整说明**接入新冰川时的数据准备规范、合并重建流程与性能调优要点**。

### 3.1 三个核心原则（务必先读）

1. **必须“原冰川 + 新冰川”合并全量重建，不能只跑新冰川增量覆盖**
   * `cog/basin_<YYYY>.cog.tif` 是所有冰川在统一空间范围（`unified_bounds`）上的镶嵌栅格；
   * `manifest.json` 的全局锁定色标分位数（`min` / `max` / `p2` / `p98`）、`basin_summary.json`、`stats/years/<YYYY>.json` 与 `vectors/glacier_outlines_2000.geojson` 均为全区汇总结果。
   * **务必长期归档保存原始冰川模拟目录或原始 `.zip` 归档**（不可仅保留生成后的 `data/`，因为 `data/` 无法反推合并）。
2. **原生支持跨多 UTM 分带混合输入**
   * `scripts/build_public_data.py` 读取每条冰川 `run_metadata.json` 中的源投影（如 `EPSG:32645`、`EPSG:32646`、`EPSG:32647` 等），为每条冰川预计算精确的无 NoData 渗透重投影表，统一归算至目标投影（默认 `EPSG:3857`）。
3. **前端零代码改造**
   * 替换外挂 `data/` 目录后刷新页面（建议 `Ctrl+Shift+R` 清除 1 小时浏览器缓存），地图范围、色标刻度、统计图表与列表会自动适配；冰川总数 `> 40` 条时，前端自动开启边界缩放分级（LOD）与面积分级标注。

### 3.2 预处理 Python / GDAL 环境准备

`scripts/build_public_data.py` 仅依赖 Python 标准库、`numpy` 与 `osgeo`（GDAL/OGR/OSR 及 `gdalinfo` CLI）。推荐使用 Conda / Mamba / Micromamba 一键安装：

```bash
conda create -n glacier-etl -c conda-forge python=3.11 gdal numpy -y
conda activate glacier-etl

# 验证依赖与 gdalinfo CLI
python -c "import numpy; from osgeo import gdal, ogr, osr; print('NumPy:', numpy.__version__, 'GDAL:', gdal.__version__)"
gdalinfo --version
```

> Windows 下脚本内置的 `_bootstrap_gdal_path()` 会自动把当前 Python 环境的 `Library/bin` 加入 `PATH` 与 DLL 搜索路径，自动定位 `gdalinfo.exe`。

### 3.3 新冰川原始输入目录与字段规范

`--input` 支持传入**文件夹**或**单个 `.zip` 压缩包**（脚本直接流式读取 ZIP，无需解压到磁盘）。每条冰川占一个独立目录，**目录名即 `rgiId`**，外层允许按流域/批次嵌套子目录。

#### 标准目录结构

```text
all_glaciers_raw/                                 # 文件夹或 .zip 归档均可
├── RGI60-15.03733/                               # 文件夹名 = rgiId（全集唯一）
│   ├── accuracy_rank1.csv                        # [可选] NSGA-II 四时段验证表
│   ├── nsga2_calibration.json                    # [可选] 校准指标 RMSE / R²
│   └── future/
│       └── ssp126/                               # 情景名（纯历史数据可省略 future/<scen>，直接放 deltah/）
│           └── deltah/
│               ├── elevation_band/
│               │   ├── run_metadata.json         # [必需] 坐标系、范围、分辨率、行列数
│               │   └── initial_units.gpkg        # [可选] 2000 年初始精细边界矢量
│               └── raster/
│                   ├── pixel_delta_h_states.npz  # [必需] 初始矩阵 + 逐年冰厚/面积矩阵
│                   └── pixel_delta_h_annual.csv  # [强烈建议] 逐年物质平衡与面积统计
└── RGI60-15.XXXXX/                               # 新增冰川（结构与年份序列需与原冰川一致）
    └── ...
```

#### 各文件必需字段与强校验规则

| 文件 | 必需性 | 必需字段 / 键名与校验规则 |
| :--- | :---: | :--- |
| `elevation_band/run_metadata.json` | **必需** | 须包含 `thickness_extraction.raster` 对象，内含：<br>• `crs`：源 CRS 字符串（如 `"EPSG:32646"`）<br>• `resolution_m`：`[dx, dy]`（如 `[30.0, 30.0]`）<br>• `bounds`：`[xmin, ymin, xmax, ymax]`<br>• `shape`：`[rows, cols]`（必须与 NPZ 二维矩阵形状完全一致）<br>可选：`display_name`（缺省取 `rgiId`）、`summary.depletion_year`。 |
| `raster/pixel_delta_h_states.npz` | **必需** | 须包含与 `shape` 一致的二维数组：<br>• `initial_thickness_m`：至少 1 个有限且 `> 0` 的有效冰川像元<br>• `initial_area_m2`：初始像元面积（m²，NaN 自动回退为 `dx × dy`）<br>• `initial_surface_elevation_m`：初始高程（m，有效值需在 `[-500, 9000]`）<br>• `thickness_<YYYY>`、`area_<YYYY>`：逐年冰厚（m）与面积（m²）<br>**⚠️ 强校验**：所有冰川的 `thickness_<YYYY>` 年份列表必须**完全一致**（例如同为 `2000..2099`），混入不同起止年份将直接报错中止。 |
| `raster/pixel_delta_h_annual.csv` | 强烈建议 | 列名：`year`, `source_mass_balance_mmwe`, `area_start_m2`, `area_end_m2`, `volume_start_m3`, `volume_end_m3`, `mean_thickness_end_m`, `active_cells_end`。缺失时会按 `850 kg/m³` 由体积差分自动推算，可能与原模型输出略有偏差。 |
| `elevation_band/initial_units.gpkg` | 可选 | 2000 年初始边界矢量（任意 CRS，脚本自动转 `EPSG:4326` 融合并简化）。缺失时自动由 `initial_thickness_m > 0` 栅格矢量化生成轮廓。 |
| `accuracy_rank1.csv` | 可选 | 位于冰川根目录。列名：`window`, `observed_mwe_per_year`, `simulated_mwe_per_year`, `residual_mwe_per_year`, `observed_uncertainty_mwe_per_year`。 |
| `nsga2_calibration.json` | 可选 | 位于冰川根目录。读取 `best_metrics.four_window_rmse_mwe_per_year`、`best_metrics.twenty_year_rmse_mwe_per_year`、`plot_metrics.four_window_r2`（或 `all_five_positions_r2`）。 |

#### 自动质检与物理边界校验

每个 COG 导出后，脚本都会自动执行 `gdalinfo -json -mm` 并逐级检查全部金字塔层级，确认无 NoData（`-32768`）渗透且数值处于合理范围：

* 剩余冰厚 $H_t$（Band 1，Int16 `×10`）：`0.0 ~ 2500.0 m`
* 累计厚度变化 $\Delta H$（Band 2，Int16 `×10`）：`-2500.0 ~ 2500.0 m`
* 冰川覆盖率 $A_t$（Band 3，Int16 `×10`）：`0.0 ~ 100.0 %`
* 初始高程（`basin_elev_init.cog.tif`，Int16）：`-500 ~ 9000 m`

### 3.4 新增冰川合并构建标准步骤

#### 第 1 步：合并原始数据池

将**原有全部冰川原始目录**与**新增冰川目录**汇总到同一个源目录（如 `E:\Data\glaciers_merged\`），或打包进同一个 `.zip` 归档，确认：
* 无重复的 `rgiId` 目录名；
* 所有冰川包含一致的情景路径（如 `future/ssp126/deltah/`）与完全一致的年份序列。

#### 第 2 步：输出到仓外临时目录执行预处理

为避免中途异常破坏正在服务的 `data/`，也避免在 Git 仓库内产生未忽略的临时目录，建议先输出到**仓库外的兄弟目录**（如 `..\glacier_data_next`），构建验证无误后再替换 `data/`：

```powershell
# Windows（在含 GDAL 的 Python 环境下运行）
cd D:\a_lp\冰川\glacier-viewer

python scripts/build_public_data.py `
  --input "E:\Data\glaciers_merged" `
  --output "D:\a_lp\冰川\glacier_data_next" `
  --target-crs EPSG:3857 `
  --resolution 30 `
  --scenario auto `
  --historical-end-year 2019 `
  --future-step 1
```

```bash
# Linux / macOS
cd /srv/glacier-viewer

python scripts/build_public_data.py \
  --input "/data/raw/glaciers_merged.zip" \
  --output "/srv/glacier_data_next" \
  --target-crs EPSG:3857 \
  --resolution 30 \
  --scenario auto \
  --historical-end-year 2019 \
  --future-step 1
```

#### 第 3 步：关键参数与大规模扩展调优

| 参数 | 默认值 | 说明与调优建议 |
| :--- | :--- | :--- |
| `--input` | （建议显式传入） | 原始冰川总文件夹或 `.zip` 路径（只读，不修改原文件） |
| `--output` | `public/data` | 输出目录。**全量数据请输出到仓外新目录或 `data/`，切勿覆盖提交进 Git 的 `public/data/`** |
| `--temp-dir` | `<output>` | 临时分片目录父路径（默认不写 C 盘系统 Temp，结束自动 100% 清理）；可指定高速 SSD |
| `--scenario` | `auto` | `auto`（优先 `ssp126`，其次按字母序第一个未来情景）、`historical` 或指定情景名（如 `ssp245`、`ssp585`） |
| `--historical-end-year` | `2019` | 历史模拟与未来预估分界年份 |
| `--future-step` | `1` | 未来期 COG 抽帧步长（年）。2,000+ 条冰川或磁盘受限时可设为 `2` 或 `5`（统计曲线仍保持逐年全量） |
| `--resolution` | `30` | 目标 COG 分辨率（m）。空间跨度极大时可适当调大（如 `60` 或 `100`）以控制像元数与文件体积 |
| `--workers` | `min(12, CPU/2)` | Phase 1 单冰川统计与重投影并行进程数 |
| `--cog-workers` | `min(6, CPU/4)` | Phase 2 COG 拼接导出并行进程数。**大范围构建若发生内存吃紧 / OOM，请降为 `--cog-workers 1` 或 `2`** |
| `--simplify-tol` | `0.00015` | 2000 年 GeoJSON 轮廓拓扑保真简化容差（度，约 15 m） |

> **⚠️ 超大空间跨度限制（`uint32` 画布上限）**
> 脚本内部采用 `uint32` 扁平索引，统一画布总像元数 `cols × rows` 必须 `< 2^32`（约 42.9 亿像元）。30 m 分辨率下若东西 × 南北跨度极大（如接近 2,000 km × 2,000 km）会触发 `exceeds uint32 flat index limit`，届时请通过 `--resolution 60`（或更高）降低分辨率，或按山系/流域拆分独立数据集。

#### 第 4 步：核验产物并切换上线

1. 确认脚本日志正常打印 `[ETL] Completed in ...` 且出现 `Cleaned temporary workspace ... 0 bytes retained.`。
2. 核查产物清单：
   ```text
   glacier_data_next/
   ├── manifest.json                         # 检查 years、frames 数量、bands 全局分位数、basinExtent4326
   ├── cog/
   │   ├── basin_elev_init.cog.tif
   │   └── basin_2000.cog.tif ... basin_2099.cog.tif
   ├── vectors/
   │   └── glacier_outlines_2000.geojson
   └── stats/
       ├── basin_summary.json                # 确认 glacierCount == 原冰川数 + 新增冰川数
       ├── years/<YYYY>.json
       └── glaciers/<rgiId>.json             # 确认新增冰川的详情 JSON 已生成
   ```
3. 先将旧 `data/` 移到仓外备份，再移入新数据（无需重新 `npm run build`）：
   ```powershell
   # Windows PowerShell（位于 D:\a_lp\冰川\glacier-viewer）
   Move-Item .\data ..\glacier_data_backup
   Move-Item ..\glacier_data_next .\data
   # 重启预览服务或在浏览器 Ctrl+Shift+R 强刷验证无误后，再决定是否清理 glacier_data_backup
   ```
   ```bash
   # Linux / macOS（位于 /srv/glacier-viewer）
   mv data /srv/glacier_data_backup && mv /srv/glacier_data_next data
   ```

---

## 四、常见问题排查

| 现象 / 报错 | 原因与解决方法 |
| :--- | :--- |
| 新设备 `npm run preview` 只看到 5 条冰川 | 未在 `<repo>/data/` 放置 `manifest.json`（或未设置 `GLACIER_DATA_DIR`），系统自动回退到仓库自带的 `public/data/`。检查 `data/manifest.json` 路径是否正确。 |
| 地图空白或浏览器控制台报 COG `206` / 解码错误 | 经过 Nginx / CDN 时开启了 `gzip` 或响应变换。对 `*.cog.tif` 关闭 `gzip` 并保留 `Cache-Control: no-transform` 与 `Accept-Ranges: bytes`。 |
| 局域网其他机器无法访问 `4178` 端口 | 默认脚本绑定 `127.0.0.1`。请用 `npm run preview -- --host 0.0.0.0 --port 4178` 启动并放行防火墙。 |
| 域名访问提示 `Blocked request. This host (...) is not allowed` | Vite 拦截了未授权域名。将域名添加到 `vite.config.ts` 的 `ALLOWED_TUNNEL_HOSTS` 后重启。 |
| 预处理报错 `year sequence ... != expected` | 某条新冰川的 NPZ 年份序列与其他冰川不一致。对齐所有冰川的 `thickness_<YYYY>` / `area_<YYYY>` 年份后再重跑。 |
| 预处理报错 `outside sane physical bounds — possible NoData bleed` | 源 NPZ 中存在未标记为 `NaN` 的异常填充值（如 `-9999` 落入有效冰川区）。清洗异常像元后再重跑。 |
| 预处理 Phase 2 内存占用过高或进程被杀 | 统一画布较大且并行 COG worker 过多。传入 `--cog-workers 1`（或 `2`）限制内存峰值。 |
