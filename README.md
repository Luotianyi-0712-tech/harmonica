# 口琴谱工坊 · Harmonica Tab Studio

把 **MIDI / 乐谱图片 / 一段录音** 变成能直接吹的口琴谱——半音阶、十孔、复音三种目标琴，在线试听、逐音核对、导出。

自托管的单进程 Web 应用：**FastAPI 后端 + Vue 3 前端 + 纯标准库的确定性转换引擎**，自带 5 套真实口琴采样（116 个 wav，约 24 MB），克隆下来装好依赖即可跑。

```
MIDI / 图片 / 音频 ──▶ 旋律提取 ──▶ 确定性转换引擎 ──▶ 简谱 + tab 双视图
                                                      ├─ 播放（真实采样）
                                                      ├─ 人工校正（改音/弯音/拆解高亮）
                                                      └─ 导出（tab 文本 / 简谱 SVG·PNG·PDF / MIDI）
```

![MIDI 转口琴谱：左边简谱、下边指法对照](docs/screenshots/midi-to-tab.png)

---

## 目录

- [功能](#功能)
- [快速开始](#快速开始)
- [目录结构](#目录结构)
- [架构](#架构)
- [配置](#配置)
- [API 速查](#api-速查)
- [测试](#测试)
- [曲库与在线曲谱站](#曲库与在线曲谱站)
- [素材与许可](#素材与许可)
- [常见问题](#常见问题)
- [开发指引](#开发指引)
- [许可](#许可)

---

## 功能

### 三个入口

| 页面 | 输入 | 处理链路 |
|---|---|---|
| `#/midi` **MIDI → 口琴谱** | 上传 MIDI/MusicXML/ABC，或从曲库选曲 | 解析 → 自动选主旋律声部（可手动覆盖）→ 转换 |
| `#/image` **图片 → 口琴谱** | 上传五线谱/简谱图片或 PDF，或从在线曲谱站搜索取图 | OMR 识别 → 旋律 → 转换 |
| `#/audio` **音频 → 口琴谱** | 8–60 秒单声部人声/乐器/口哨 | 音高转录 → 主旋律 → 转换 |

另有全局「口琴谱互转」抽屉：把已有 tab / 音名谱在三种琴之间来回转换，不占独立页面。

### 三种目标琴

| `backend` | 琴型 | 特点 |
|---|---|---|
| `chromatic` | 半音阶口琴 | 12 孔 solo 调音，C4–C7 全半音可达，带滑键 |
| `diatonic` | 十孔口琴 | 里希特调音，弯音分 L1/L2/L3 技术等级，L3 含超吹/超吸（默认关） |
| `tremolo` | 复音口琴 | 双簧片，吹=主三和弦、吸=其余音级；无滑键、无标准弯音，转调只能换琴 |

### 结果工作台

- **双视图**：简谱（SVG 渲染）+ tab 谱（孔号×吹吸×滑键/弯音），点音符定位。
- **播放**：真实口琴采样（半音阶 24 音实录、十孔、复音），支持变速与真实采样开关。
- **人工校正**：逐音改音高/时值；**改音点、弯音点、拆解点必须显式确认**，引擎绝不静默替换。
- **导出**：口琴谱文本（tab）、简谱 SVG / PNG / PDF、MIDI。
- **转调 / 换琴换把位**：转调真的改发声音高；换琴只改映射，音高不变（见 `docs/adr/0001`）。

### 其它

- 曲库检索（中文/拼音），A 级曲目站内直接转换，B 级只给原站外链（不服务端抓站）。
- 在线曲谱站直取：**简谱之家**、**爱曲谱网**（搜索 → 详情 → 取图 → 识别，图片经白名单代理）。
- OMR 引擎自动回退：`homr → oemer → audiveris`；简谱 OCR 单独走 `jianpu` 引擎。
- 所有识别/音频任务走异步作业队列，可轮询进度、可取消。

---

## 快速开始

### 前置

- Python **3.12**（3.11+ 可用；OMR/音频可选项在 3.12 上验证过）
- Node.js **20+**（18 也能构建，CI 用 20）
- 可选：Java（Audiveris 引擎）、系统 ffmpeg（PyAV 没装时读 mp3/m4a）

### 三步跑起来

```bash
git clone https://github.com/Luotianyi-0712-tech/harmonica.git
cd harmonica

python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

npm --prefix frontend ci
npm --prefix frontend run build

python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

打开 <http://localhost:8000> 。`GET /api/health` 应返回 `{"status":"ok", ...}`。

**一键脚本**（只做「前端未构建就先构建 + 起 API」，重复装依赖请先按上面执行 `pip install`）：

```bash
./start.sh          # Linux / macOS
start.bat           # Windows
```

> `frontend/dist` 必须存在，否则根路径没有页面。改了前端源码要重新 `npm run build`，
> 或开发时单独跑 `npm --prefix frontend run dev`（Vite 5173，后端照旧 8000）。

### Docker

```bash
docker build -t harp-tab .                       # 核心（不含 OMR 重依赖）
docker run -d -p 8000:8000 harp-tab

docker build --build-arg WITH_OMR=1 -t harp-tab:omr .   # 含 homr + oemer
docker build --build-arg WITH_OMR=1 --build-arg WITH_JAVA=1 -t harp-tab:full .
```

### 可选重依赖

```bash
# OMR 识别（五线谱图片/PDF）
pip install homr            # 照片/手机拍摄效果最好
pip install oemer           # TensorFlow 版
# audiveris：装 Java 版并把 audiveris 放进 PATH

# 音频 → 旋律
pip install -r requirements-audio.txt
pip install --no-deps basic-pitch==0.4.0
```

**简谱 OCR（图片 → 简谱）开箱即用**：`rapidocr` + `onnxruntime` 已在 `requirements.txt` 里，
模型随 wheel 一起安装（约 33MB），不联网也能识别。

不装上面这些重依赖也能正常跑：`/api/omr/engines` 会如实报告哪个引擎不可用，相关页面给出提示，
其余功能（MIDI / 简谱图片 / 曲库 / 导出 / 试听）不受影响。

---

## 目录结构

```
harmonica/
├── backend/                  FastAPI 应用（API + 作业队列 + 曲库 + 曲谱站）
│   ├── main.py               路由与 /result 转换入口、静态前端挂载、采样集挂载
│   ├── jobs.py               异步作业（OMR / 音频）队列与状态
│   ├── routers/              v2 契约路由、library、score-sites
│   ├── library/              曲库（SQLite + FTS5）、在线曲谱站 provider
│   ├── omr_service.py        识别引擎编排与回退
│   └── audio_service.py      音频转录编排
├── engine/                   转换引擎（纯标准库，无 Web 依赖）
│   ├── chromatic.py / diatonic.py / tremolo.py   三套后端与可达性矩阵
│   ├── pipeline.py           转换主流程（选声部 → 映射 → 高亮点）
│   ├── melody.py             旋律提取与声部选择
│   ├── jianpu/               简谱模型、渲染（SVG）、解析
│   ├── omr/                  识别引擎适配（homr/oemer/audiveris/jianpu）
│   ├── audio/                音频转录（basic-pitch / pyin）
│   ├── transpose.py / keys.py 转调、调性判定
│   └── export.py             MIDI 导出
├── frontend/                 Vue 3 + Vite（源码；dist 需构建）
│   └── src/{pages,components,composables,synth,mock}
├── tests/                    后端测试 + fixtures（pytest：507 passed / 6 skipped）
│   └── fixtures/repo-samples  OMR 测试用的真实乐谱样张（约 2.5MB）
├── references/harmonica/     口琴采样集（应用运行需要，116 个 wav，约 24 MB）
├── data/                     运行时数据（.gitignore，首次运行生成）
├── examples/                 示例输入（twinkle / mary / ode_to_joy / happy_birthday）
├── scripts/library/          曲库导入脚本（PDMX / Mutopia / Open Hymnal / POP909）
├── scripts/e2e/              全链路验收脚本
├── tools/                    开发与诊断工具（基准、音频分析、索引）
├── docs/                     设计/契约/ADR/验收（v2、v3、plan、research、screenshots）
├── deploy/                   systemd 单元、部署说明
├── website/                  项目文档静态站（设计/规格/ADR/工单）
├── CONTEXT.md                领域术语表（先读这个，再读代码）
├── DEPLOY.md                 部署细节（Docker / systemd / Nginx / OMR 降级契约）
└── requirements{,-dev,-audio}.txt  运行 / 测试 / 音频识别依赖
```

---

## 架构

```
浏览器 (Vue 3, hash 路由三页)
   │  /api/convert · /api/omr · /api/jobs/* · /api/library/* · /api/score-sites/*
   ▼
backend/main.py ── routers/{v2,library,score_sites}
   │                    │
   │                    ├─ backend/library/   SQLite+FTS5 曲库、曲谱站 provider
   │                    └─ backend/jobs.py    异步作业（OMR/音频）
   ▼
engine/pipeline.py ── 旋律 → 目标琴映射 → 高亮点
   ├─ engine/{chromatic,diatonic,tremolo}.py   可达性矩阵
   ├─ engine/jianpu/                          简谱模型与 SVG
   └─ engine/{export,transpose,keys}.py
```

几条硬约定（改代码前请先看 `CONTEXT.md` 与 `docs/v2/contracts.md`）：

1. **单一旋律源**：简谱、tab、试听、导出全部用同一个 `melody`，不允许各自再选一次声部。
2. **C 调半音阶是固定映射基准**，不是把全曲移成 C；只有显式「转调」才改发声音高。
3. **不静默改音**：不可达音必须进高亮列表等待人工确认。
4. **降级契约**：OMR 出 MusicXML 后即使简谱生成失败也要返回五线谱结果，只有所有引擎都失败才报错。

---

## 配置

全部走环境变量，无配置文件、无密钥。

| 变量 | 默认 | 说明 |
|---|---|---|
| `HARP_DATA_DIR` | `<repo>/data` | 运行时数据根目录；下面两条默认值都由它派生 |
| `LIBRARY_DB` | `$HARP_DATA_DIR/library.db` | 曲库 SQLite 单文件（元数据 + FTS5 + MIDI BLOB） |
| `LIBRARY_MODE` | `standard` | `standard` 全量 / `lite` 只装 5000 首精选 |
| `LIBRARY_MAX_BYTES` | `20GB` | 曲库硬上限，超限停止入库并降级 |
| `SCORE_SITE_CATALOG_DB` | `$HARP_DATA_DIR/score_sites/2qupu.sqlite` | 爱曲谱网本地元数据索引 |
| `HARP_WARMUP` | `1` | 启动时预热音频引擎（numba/basic-pitch），设 `0` 关闭 |
| `OMR_TMPDIR` | 系统临时目录 | 识别中间产物目录 |
| `HOMR_CMD` / `OEMER_CMD` / `AUDIVERIS_CMD` | 按名字找 PATH | 覆盖识别命令 |
| `HOMR_TIMEOUT` / `OEMER_TIMEOUT` / `AUDIVERIS_TIMEOUT` | 各异（见 `backend/omr_service.py`） | 单次识别超时（秒） |
| `JIANPU_OMR_ENGINE` / `JIANPU_OMR_CMD` | 内置简谱 OCR | 简谱识别引擎 |
| `OEMER_ALLOW_BROKEN` | 空 | 允许使用自检失败的 oemer |

单进程即可对外服务：后端直接托管 `frontend/dist` 与 `/samples/<set>`。Nginx 反代示例见 `DEPLOY.md`。

---

## API 速查

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/api/health` | 健康检查 + 识别引擎状态 |
| POST | `/api/convert` | 主转换入口（musicxml/abc/midi/text → 口琴谱） |
| POST | `/api/parse-tab` · `/api/convert-tab` | tab 解析 / 琴型互转 |
| POST | `/api/import` | 上传 MIDI/MusicXML/ABC，返回转换后的 score + 结果图层 |
| POST | `/api/render` | 给定 score 重新渲染（换琴型/转调后刷新简谱与指法） |
| POST | `/api/export` | 导出：`format` = `svg` / `png` / `pdf` / `midi` / `text`（**没有** MusicXML 导出） |
| POST | `/api/jobs/omr` | 提交识别作业（图片/PDF） |
| POST | `/api/jobs/audio` | 提交音频转录作业 |
| GET | `/api/jobs/{id}` · POST `/cancel` | 作业进度 / 取消 |
| GET | `/api/omr/engines` | 各识别引擎可用性 |
| GET | `/api/library/providers` · `/search` · `/pieces/{id}` · `/pieces/{id}/file` | 曲库 |
| GET | `/api/score-sites/providers` · `/search` · `/detail` · `/image` | 在线曲谱站 |
| GET | `/api/samples` | 示例输入清单 |

完整契约与错误码：`docs/v2/contracts.md`；交互式文档：`http://localhost:8000/docs`。

---

## 测试

```bash
# 测试依赖（pytest / httpx / pypdf），已在运行依赖之上一层
pip install -r requirements-dev.txt

# 后端（不需要网络、不需要 OMR 模型）
pytest -q                      # 507 passed, 6 skipped（未装音频可选依赖时）
pytest -q -m "not slow"        # 更快，跳过真实模型

# 前端
npm --prefix frontend test     # 66 passed (14 files)
npm --prefix frontend run build

# 全链路验收（需要真实语料与已装引擎，慢）
python scripts/e2e/run_full_chain.py
```

标记：`unit` / `integration` / `slow` / `e2e` / `perf`（见 `pytest.ini`）。
测试主要接缝是 **HTTP API + 真值语料**，不堆内部函数单测。

音频相关测试（`test_audio_*`）需要 `requirements-audio.txt` 里的可选引擎；没装时这些模块
用 `pytest.importorskip` 自动跳过，不会把套件染红。想在本地跑全套音频测试：

```bash
pip install -r requirements-audio.txt
pip install --no-deps basic-pitch==0.4.0
```

---

## 曲库与在线曲谱站

**曲库是可选增强**：不导入数据时曲库页为空，转换功能照常可用。

```bash
# 站内 A 级曲目（各自带许可）
python scripts/library/ingest_mutopia.py
python scripts/library/ingest_open_hymnal.py
python scripts/library/ingest_local_midi.py --dir /path/to/midi
python scripts/library/ingest_pdmx.py          # PDMX 22 万首，需先下 mid.tar.gz
python scripts/library/build_index.py          # 重建 FTS 索引

# 爱曲谱网元数据索引（搜索不依赖上游站）
python tools/index_2qupu.py
```

在线曲谱站只做**取图代理**：`/api/score-sites/image` 校验来源主机白名单与 Referer，不抓全站、不绕过登录/付费。

---

## 素材与许可

- **口琴采样集** `references/harmonica/`：逐文件记录音名、实测基频、音分误差、来源站点与许可（`*/manifest.json`）。来源以 **CC0** 为主，含 CC-BY 素材，**再分发时请保留 `references/harmonica/README.md` 与各 `manifest.json` 中的署名信息**。
- 490 MB 一手素材池（`_sources/`）与评估切片（`_eval/`）不入库，重建见 `references/harmonica/README.md`。
- 曲库数据各自遵循来源许可：PDMX、Mutopia、Open Hymnal、POP909 的分发条款见各自来源页与 `data/bundled/**/LICENSE`。
- 代码：MIT（见 `LICENSE`）。

---

## 常见问题

| 现象 | 原因 / 处理 |
|---|---|
| 访问 `/` 404 或只有 JSON | 没构建前端：`npm --prefix frontend ci && npm --prefix frontend run build` |
| `/api/omr/engines` 里 homr/oemer 不可用 | 未安装重依赖；装 `homr`/`oemer` 或忽略（其余功能正常） |
| 图片页提示「简谱识别引擎未就绪」 | 缺 `rapidocr`/`onnxruntime`：`pip install -r requirements.txt`（精简安装漏了） |
| 音频页报「引擎未安装」 | `pip install -r requirements-audio.txt` + `pip install --no-deps basic-pitch==0.4.0` |
| 曲库搜索没结果 | 没导入曲库；见上文或忽略（`LIBRARY_MODE=lite` 可小量导入） |
| 播放没声音 / 很电子 | 检查 `/samples/chromatic_real/` 可访问；前端设置里「真实采样」开关是否关闭 |
| 端口被占 | `python -m uvicorn backend.main:app --port 8011` |
| 识别超时 | 调大 `HOMR_TIMEOUT`（默认 420s）或换 `oemer` |

---

## 已知事项

- **前端依赖告警**：`npm audit` 对 **devDependencies**（vite / esbuild / cross-spawn / brace-expansion）
  仍会报若干告警；生产依赖 `npm audit --omit=dev` 结果为 **0 vulnerabilities**（`vue` 已升到 3.5.47 修掉 SSR 那条）。
  要清干净需要升 Vite 大版本，目前保留在 5.x。
- **测试数字口径**：README 里的 `507 passed / 6 skipped` 是**只装 `requirements-dev.txt`** 的结果；
  装了 `requirements-audio.txt` 后音频模块会真正运行（约 552 条），跳过数降到 1（一条需要 `OMR_SLOW=1` 的慢测试）。
- **`start.sh` / `start.bat`**：只负责「构建前端 + 起 API」，不会创建 venv、也不会装依赖。

## 开发指引

**改前端**：`npm --prefix frontend run dev`（Vite 热更新，代理到 8000），改完 `npm run build` 生效。页面在 `frontend/src/pages/`，可复用组件在 `components/`。

**加一个目标琴型**：`engine/<name>.py` 提供可达性矩阵与 tab 渲染 → 在 `engine/pipeline.py` 的 backend 分派里注册 → 前端 `constants.js` 加选项 → 补测试。

**加一个在线曲谱站**：`backend/library/score_sites.py` 的 `_PROVIDERS` 加一项（图标/首页/分类/图片主机白名单），实现 search/detail 解析，补 fixture 单测；前端面板自动读取 `/api/score-sites/providers`，无需改页面。

**改契约**：先改 `docs/v2/contracts.md`，再改 `backend/routers/v2.py` 与 `frontend/src/api.js`，最后跑 `pytest -q && npm --prefix frontend test`。

**提交前**：`pytest -q`、`npm --prefix frontend test`、`npm --prefix frontend run build` 三件套全绿。

---

## 许可

代码以 MIT 发布（见 `LICENSE`）。第三方采样与曲库数据保留各自许可，详见 `references/harmonica/README.md` 与数据来源页。
