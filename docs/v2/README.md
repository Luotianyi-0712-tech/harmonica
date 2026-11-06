# 口琴谱转换网站 v2 — 计划、契约与切片（修订版）

> 状态：**P0 已实施并部署（2026-11-06）；P1 增强未做。**
> 依据：2026-11-06 的五路调研（曲库 / 图片 OMR / 简谱规范 / 音频 / 架构）+ 主人当天的三条修改意见。
> 本文件是总入口。产品 spec 见 `spec.md`，共享契约见 `contracts.md`，完整测试见 `test-plan.md`，M1–M9 切片见 `slices/`，P0 验收见 `acceptance-report.md`；中文/流行搜索返工见 `library-search-rework-plan.md`。
> `to-spec` 技能在本机是 `disable-model-invocation`，模型不能直接调用；本目录按它的模板与流程手工落地，且按主人要求**不发布到 issue tracker**。
> `spec.md` 是 to-spec 主 spec；`slices/M1–M9` 是执行切片，按 to-spec 的"实现决策/测试决策/不做"精神展开为**写作用域/并行子切片/验收/DoD**，不逐片重复 9 份用户故事。

---

## 1. 这次相对上一版计划改了什么

| # | 主人意见 | 本版处理 |
|---|---|---|
| 1 | A 级 22 万是不是太多、会不会超过 100GB | **实测后确认不大**：PDMX `mid.tar.gz` 214.4MB，254,035 个 MIDI，解包总共 **1.27GB**；只存 MIDI、跳过 1.89GB 的 MXL 和 9.6GB 的 PDF；用 SQLite BLOB 单文件库，稳态 **约 3–5GB**，硬上限 20GB。22 万保留，另提供 `lite` 模式（5,000 首，约 150MB）。 |
| 2 | B 端最好用户点击就能下载，不用抓取 | B 级不再服务端抓取，也不做 C 级 URL 抓取。B 级 = **精选外链目录 + 原站搜索深链 + 浏览器直接下载**；下载完拖回"已下载？拖进来转换"即可。移除 SSRF/反爬风险。 |
| 3 | 音频 L1 主旋律就好，不做副歌 | L1 只做**单声部主旋律**（8–60 秒、单人声/单乐器/口哨），明确提示"只保留一段主旋律，不要整首带副歌/伴奏"；不做副歌/段落切分、不做 demucs 分轨（L2 以后再说）；复音只提取主旋律并标低置信。 |
| 4 | 验收不能只用小星星，要完整链条测试 | 新增 `test-plan.md`：smoke 只做冒烟；验收用 **8 首真实 MIDI + 5 张钢琴谱图 + 3 张简谱图 + 6 段音频 + 5 份文本**（另含 5 个负例/边界，共 **32 条**），每条都从输入走到导出/回读，带真值 JSON 与量化指标。 |
| 5 | 按 to-spec 发 M1–M9 切片，适配多智能体并行 | `slices/M0–M9` 每片都有：目标/非目标、共享契约、**互斥写作用域**、可并行子切片、依赖、验收命令、DoD；`contracts.md` 冻结跨片接口；`README` 给依赖图与并行规则。 |

---

## 2. 关键决策（本版定稿）

1. **三页**：`#/midi`（曲库/MIDI）、`#/image`（图片）、`#/audio`（音频）。"口琴谱互转"是全局抽屉，不占页；每条结果都能切换半音阶/十孔/复音。
2. **C 调半音阶是固定映射基准**，不是把全曲移 C；只有显式"转调"才改发声音高；"换琴/把位"只改映射根。保留 ADR-0001/0002/0003。
3. **小调简谱**：1=关系大调、主音 6（A 小调写 `1=C`），和声小调导音写 `#5`；依据 GB/T 46845-2025《音乐曲谱出版 简谱 通用规范》。
4. **单一旋律源**：简谱、指法、试听、MIDI 导出全部用同一个 `melody`（和弦折叠后）；修掉 homr 230 音 vs 指法 126 音的错位。
5. **曲库 A/B 分层**：A 级（PDMX/Mutopia/Open Hymnal）站内下载/缓存/转换；B 级（MuseScore/IMSLP/BitMidi/CPDL）只做精选外链+原站搜索+浏览器下载，不服务端抓取；无 C 级服务端抓取。
6. **音频 L1 单声部主旋律**；复音/整首歌明确限制，L2 demucs 不进本轮。
7. **六线谱图片 MVP 不自动识别**；检测到就引导。五线谱/简谱不需要用户选钢琴/吉他。
8. **测试主接缝是 HTTP API + 真值语料**，不是内部函数堆砌；PR 跑快速契约测试，慢的 OMR/音频/全链跑 nightly/manual。

---

## 3. 存储预算（实测，不是拍脑袋）

来源：`https://zenodo.org/api/records/15571083`（PDMX，2025-06-01 版）与本地 tar 清单实测。

| 项 | 数字 | 处理 |
|---|---|---|
| PDMX `mid.tar.gz` | 214.4 MB（205 MiB） | 下载一次，流式解包 |
| PDMX MIDI 文件数 | 254,035 个 | 过滤后 **222,804** 个实际入库（36 无 MIDI / 16 无标题） |
| PDMX MIDI 解包总量 | **1.27 GB（入库 1,017 MB）**，平均 5.2 KB/个 | 直接进 SQLite BLOB，不落 25 万个文件 |
| PDMX `PDMX.csv` | 225.4 MB | 只导入检索/许可字段，SQLite 约 400–700 MB |
| FTS5 索引 | — | 约 300–500 MB |
| `mxl.tar.gz` | 1.89 GB | **不下载**（MIDI 足够；MusicXML 只给随包精选） |
| `pdf.tar.gz` / `data.tar.gz` | 9.6 GB / 2.24 GB | **不下载** |
| 随包精选 2,000 首 | 约 80–120 MB | Mutopia + Open Hymnal，`data/bundled/`（gitignore） |
| 结果/导出缓存 | LRU 5 GB | `/home/luo/harp-tab-data/cache/`，7 天 TTL |
| **实测库文件** | **1.3 GB**（222,804 首 + 元数据 + FTS5） | 全量入库 213.7 秒 |
| **稳态合计** | **约 3–5 GB**（库 + 随包 + 缓存） | 远低于 100GB |
| **硬上限** | `LIBRARY_MAX_BYTES=20GB` | 超限停止入库并降级 `lite` |

**轻量模式**：`LIBRARY_MODE=lite` 只装 5,000 首精选（约 150MB）；默认 `standard` 装全部 222,804 首 MIDI（库文件 1.3GB）。因为 MIDI 文件极小，默认就选 `standard`，不牺牲效果。

SQLite 单文件库 `/home/luo/harp-tab-data/library.db` 同时放元数据、FTS5、MIDI BLOB：
- 避免 25 万个 inode 与小文件备份难题；
- 转换时按 id 取 BLOB，解压/解析 <10ms；
- `VACUUM` + WAL，备份只需拷一个文件；
- 不入库 MXL/PDF，版权与体积都更干净。

---

## 4. 曲库的三级模型（B 级不再抓取）

| 级别 | 来源 | 站内能做什么 | 用户动作 |
|---|---|---|---|
| **A** | PDMX、Mutopia、Open Hymnal | 搜索、下载、缓存、直接转口琴谱 | 点"转换"即可 |
| **B** | MuseScore、IMSLP、BitMidi、CPDL | 只展示精选条目/原站搜索卡片；**不在服务端抓取**；有直链的给"直接下载"，否则给"去原站页面" | 点"直接下载/去原站"→ 浏览器下载 → 拖回本站转换 |
| **C** | 用户自己的 URL/文件 | 不服务端抓取；只接受本地上传 | 浏览器下载后拖入 |

B 级实现：
- `external_links` 表放 **人工精选 200–500 条**（标题/作曲/来源/页面 URL/直链/许可说明），不是爬来的全量目录；
- 搜索没有命中精选时，显示 3 张"在原站搜索"卡片（MuseScore/IMSLP/BitMidi），带预填关键词，`target=_blank rel=noopener`；
- 有 `file_url` 的卡出现"直接下载"；只有页面 URL 的出现"去原站页面"；旁边永远有"已下载？拖进来转换"；
- 任意外站 URL 输入只做浏览器 `window.open`，不经过服务器；用户下载后拖回；
- 不做 C 级 URL 服务端抓取，移除 SSRF、反爬、版权再分发风险。

> 这与主人"曲库数量优先"的目标不冲突：A 级 22 万首已覆盖大量古典/公版；B 级保留流行曲的"点击下载"入口，只是不把文件搬进服务器。

---

## 5. 音频 L1 的边界（不做副歌）

- 输入：8–60 秒、≤10MB、mp3/wav/flac/m4a；**单人声/单乐器/口哨/独奏**，只保留一段主旋律。
- 不做：整首歌的副歌/主歌切分、伴奏/合唱分离、demucs 分轨、多声部转谱。
- 遇到复音：提取置信度最高的单声部线，明确提示"疑似多声部，已提取主旋律，请复核"；不承诺整首乐队谱。
- 输出：可编辑旋律表（音高/时值/±12 半音/低置信高亮）→ 同一套口琴转换链。
- 依赖：PyAV（自带 FFmpeg）+ basic-pitch ONNX（230KB）+ librosa + music21；basic-pitch 在 py3.12 用 `--no-deps`，失败则 librosa.pyin 兜底。

---

## 6. 里程碑、依赖与并行图

| 阶段 | 内容 | 估时（人日） | 依赖 |
|---|---|---|---|
| M0 | 基线/备份/分支/dev 依赖/契约冻结/语料骨架 | 0.5–1 | — |
| M1 | Score 模型、MIDI/MusicXML/ABC/Jianpu 解析、调性、旋律选择 | 3–4 | M0 |
| M2 | 文本记号 v2、tab/简谱互转、fidelity | 2–3 | M1 |
| M3 | 标准简谱 IR/排版/渲染/PNG/PDF/CJK | 5–6 | M1 |
| M4 | 统一 payload、API v2、异步 jobs、缓存、错误契约 | 3–4 | M1–M3 |
| M5 | 三页前端、工作台、互转抽屉、校正器、播放/导出/移动端 | 4–5 | M4 |
| M6 | 曲库 DB/FTS5、PDMX/Mutopia/Open Hymnal、B 级外链 | 3–4 | M4 |
| M7 | 图片预处理/记谱判定/PDF/homr/简谱 OCR/校正 | 4–5 | M4 |
| M8 | 音频解码/转录/量化/调性/校正 | 5–7 | M4 |
| M9 | 全链语料、性能/内存、部署/回滚/文档 | 2–3 | M5–M8 |

合计 **32–42 人日**（P1 增强另 15–20）。按人日表示复杂度，实际由多智能体并行压缩。

并行依赖：

```
M0 ──> M1 ──> M2 ──┐
        │           ├──> M4 ──> M5 ──┐
        └──> M3 ────┘        ├──> M6 ──┼──> M9
                             ├──> M7 ──┤
                             └──> M8 ──┘
```

可并行窗口：
- **W1**：M2 与 M3 在 M1 的模型冻结后并行；M4a（jobs/cache/errors）也可在 M1 后先起。
- **W2**：M5 壳层与 M6/M7/M8 后端并行；三个页面按 `contracts.md` 的 API 先接 mock，再接真。
- **W3**：M9 的语料/harness 与部署脚本可提前写，等 M5–M8 完成后跑。

---

## 7. 多智能体并行规则（硬性）

1. **`contracts.md` 是唯一跨片真相源**。任何跨片接口先改契约再改代码；契约版本号 +1，并在 PR 描述里写 diff。
2. **一个文件同一时间只有一个 owner**。共享文件（`engine/model.py`、`backend/main.py`、`frontend/src/api.js`、`contracts.md`）在切片里标了 owner；其他 agent 只读。
3. **写作用域互斥**。每个切片列了目录/文件前缀；重叠时以"先到先得 + 后到 rebase"处理，禁止静默覆盖。
4. **契约先行、mock 并行**。M5 可以在 M6/M7/M8 未完成时用 `contracts.md` 的响应样例 + mock server 开发；M6–M8 用同一份样例写测试。
5. **每个切片必须自带验收命令**（见各切片 §验收），不依赖"后面整体测"。
6. **集成负责人（Lead）**在每个门跑：契约测试 + 受影响切片测试 + 一条全链 smoke；失败打回，不进入下一门。
7. **不发布任务板**：本目录的切片就是源文件；需要派工时再把切片正文抄到任务板，附写作用域。
8. **功能开关**：M6/M7/M8 未完成时，后端用 `ENABLE_LIBRARY/OMR/AUDIO` 开关；前端入口显示"内测中"而不是 500。

### 推荐派工（3–5 人示例）

| 工作流 | 负责切片 | 说明 |
|---|---|---|
| **W-Engine** | M1 → M2 → M4b | 模型/解析/文本/pipeline；M1 的 `model.py` 先冻结 |
| **W-Jianpu** | M3 | 依赖 M1；与 M2 并行 |
| **W-Backend** | M4a/c/d → M6 | API/jobs/曲库；M4 先建空壳 routers |
| **W-Frontend** | M5 | 按 `contracts.md` 先 mock；与 M6–M8 并行 |
| **W-Inputs** | M7 + M8 | 可再拆成两个 agent；依赖 M4 jobs |
| **Lead** | M0、契约、集成门、M9 | 不写业务切片，只做契约/合并/验收 |

> 5 个工作流已能覆盖 M0–M9；若只有 3 个 agent，按 W-Engine → W-Jianpu → W-Backend/Inputs 顺序串行，W-Frontend 可在 M4 契约后单独跑。

---

## 8. 交付物地图

| 文件 | 作用 |
|---|---|
| `spec.md` | 产品 spec（to-spec 模板：问题/方案/用户故事/实现决策/测试决策/不做） |
| `contracts.md` | 共享契约：Score/Result/Textmarks/Layout/Job/Library/Error/Fidelity |
| `test-plan.md` | 完整测试计划：语料、真值、全链用例、指标、命令、发布门 |
| `slices/M0.md` … `M9.md` | 可派发的实施切片（目标/非目标/写作用域/并行子切片/验收/DoD） |
| `README.md` | 本文件：修订说明、决策、存储预算、依赖图、并行规则 |

### 切片索引

| 切片 | 内容 | 主要写作用域 | 估算 |
|---|---|---|---|
| [M0](slices/M0.md) | 基线/备份/契约冻结/语料骨架 | `docs/v2/**`、`requirements-dev.txt`、`tests/e2e/corpus/**` | 0.5–1 |
| [M1](slices/M1.md) | Score 模型、MIDI/MusicXML/ABC、调性、旋律选择 | `engine/model.py`、`engine/score.py`、`engine/parsing/**` | 3–4 |
| [M2](slices/M2.md) | Textmarks v2、tab/简谱互转、fidelity | `engine/textmarks.py`、`engine/tabparse.py`、`engine/jianputext.py` | 2–3 |
| [M3](slices/M3.md) | 标准简谱 IR/排版/SVG/PNG/PDF | `engine/jianpu/**`、`engine/durations.py` | 5–6 |
| [M4](slices/M4.md) | API v2、payload、jobs、缓存、错误 | `backend/main.py`、`backend/jobs.py`、`backend/payload.py` | 3–4 |
| [M5](slices/M5.md) | 三页前端、工作台、抽屉、校正、导出 | `frontend/src/**` | 4–5 |
| [M6](slices/M6.md) | 曲库 A 级转换 + B 级点击下载 | `backend/library/**`、`scripts/library/**` | 3–4 |
| [M7](slices/M7.md) | 图片 OMR、PDF、简谱 OCR、校正 | `engine/omr/**`、`backend/routers/omr.py` | 4–5 |
| [M8](slices/M8.md) | 音频 L1 单声部主旋律 | `engine/audio/**`、`backend/routers/audio.py` | 5–7 |
| [M9](slices/M9.md) | 全链验收、性能、部署、回滚 | `tests/e2e/**`、`scripts/e2e/**`、`deploy/**` | 2–3 |

---

## 9. 批准后的第一步（M0，不动业务代码）

1. 建 `baseline/wip-2026-11-06` 分支，提交当前 77 个 WIP 修改；打 tar 备份。
2. 安装 dev 依赖（pytest/httpx/Pillow/mido/pypdf），跑现有测试记录基线。
3. 建 `tests/e2e/corpus/` 骨架与 `LICENSE.md`，先放 2 个 PD 曲目（Minuet in G / Ode to Joy）和 1 张钢琴谱图，验证下载/许可/真值流程。
4. 冻结 `contracts.md` 的 v2.0（Score/Result/Textmarks/Layout/Job/Library/Error）。
5. 按 M1→M2/M3→M4→M5/M6/M7/M8→M9 派工；每个门验收后再进下一门。

> 本目录只写计划与切片，没有改动业务代码、没有安装依赖、没有重启服务。当前工作树的 77 个未提交修改保持原样。
