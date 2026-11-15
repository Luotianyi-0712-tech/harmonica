# v3 P0 规划：MIDI/OMR 选声部 + 简谱 OCR

> 日期：2026-11-15 · 基线 commit `1a16f1d` · tag `baseline/v3-2026-11-15`
> 原则：先验收、后实现；TDD 垂直切片；三套工作流文件不重叠；每套都要有可复现基准。
> 说明：当前会话技能目录里**没有名为 `implement` 的技能**（只有 tdd / codebase-design / code-review 等）。本计划按 `tdd` 的 red→green 循环 + `codebase-design` 的 seam 纪律执行；若主人指的是某个插件技能，请告知，我再按那个技能重跑。

## 0. 目标与边界

| 工作流 | 目标 | 不做 |
|---|---|---|
| MIDI P0 | 选声部 6/8 → **8/8**；两个坏例落到正确音区；不回归 6 个好例 | 音符级 skyline/DP、学习模型、改 `extract_melody` 折叠语义 |
| OMR P0 | 图片选声部 2/5 → **5/5**；4/5 严格 F1 ≥ 0.8；平均 F1 ≥ 0.90 | 改 homr/oemer/Audiveris 识别器、逐音置信度/符干 |
| 简谱 OCR | 简谱之家真实整页的“可解析率/小节完整度”显著提升；不再因单个坏 token 整体失败 | 重训 OCR 模型、接入外部付费 API、做五线谱 OMR |

## 1. 基线（实现前必须记录）

### 1.1 MIDI（报告 `research/harp-midi-melody-separation-2026-11-15.md`）

- 当前：8 个有 GT 的案例通过 **6/8**；pc-F1 平均 0.773。
- 坏例 1：concert Band → Mallet Percussion（89–101）而非 Flute 1（65–77）。
- 坏例 2：local NG4YU → Mtd Guita riff（4 个音高值）而非 Strings。
- 通过判据：选中声部 ∈ 接受集 **且** pc-F1 ≥ 0.85。

### 1.2 OMR（报告 `research/harp-omr-voice-guitar-2026-11-15.md`）

- 当前：5 例严格 note F1 **1/5**；选声部正确 2/5；平均 F1 0.301。
- yuejin：默认 `Voice.1`（103 音、均音高 48、单音率 0.573）≠ `Piano.1`（70 音、C5–D6、均 78、单音率 1.0）。
- Easter 的 0.510 是识别节奏漂移，不是选声部错误（LCS=1.000）。

### 1.3 简谱 OCR（本次新建 16 图基准）

- 语料：简谱之家 8 个关键词 × 前 2 张图（童话/后来/小星星/海阔天空/稻香/青花瓷/起风了/千千阙歌），保存于 `/home/luo/dsh/tmp/jianpu-bench/src/`。
- 记录字段：`parse_ok`（parse_number_text 得到 ≥1 音）、`notes`、`measures_ok/checked`、`partial`、`low_conf`、文本非法 token、耗时。
- 基线结果（2026-11-15 21:41，16 图）：**parse_ok 10/16（62.5%）**；中位 `measures_ok/checked` **0.551**；`ERR_FORMAT` 失败 6 图（童话 445698、海阔天空 436337、青花瓷 405035×2、起风了 345095、千千阙歌 295743_1）；单页耗时 13.6–41.6s（中位 ~25s）；干净 fixture 另计。

## 2. 验收标准（硬性）

### 2.1 MIDI P0

| # | 标准 | 检查方式 |
|---|---|---|
| M1 | 8 个有 GT 案例全部声部正确且 pc-F1 ≥ 0.85 | `tools/bench_midi_voice.py`（离线，读 library.db immutable） |
| M2 | concert Band 选中 Flute 1/Clarinet 3/Trumpet 2 之一；主旋律均音高在 65–77 | 基准 JSON + 断言 |
| M3 | local NG4YU 选中 Strings；输出连续音程匹配 `tune_block` ≥ 15/19（目标 19） | 基准脚本独立校验 |
| M4 | 其余 6 个好例不回归（pc-F1 不下降 > 0.02） | 基准 JSON 对比 |
| M5 | 解析器保留 `program/channel/velocity/is_drum`；旧构造点不炸 | `tests/test_midi_metadata.py` |
| M6 | `chosen_voice` 手选永远优先；UI 下拉按分数排序并标注自动/打击乐/低音/伴奏 | `tests/test_midi_p0.py` + `frontend/tests/paramBar.test.js` |
| M7 | 20 声部选声部 < 50ms；不出现 O(V²) 爆炸（60 声部剪枝） | 基准耗时断言 |
| M8 | 全量后端/前端测试通过 | `pytest` + `npm test` |

### 2.2 OMR P0

| # | 标准 | 检查方式 |
|---|---|---|
| O1 | 5 例选声部 5/5 | `tools/bench_omr_voice.py`（5 个图像 fixture/临时语料） |
| O2 | 4/5 严格 note F1 ≥ 0.8；平均 F1 ≥ 0.90；Easter 不劣于 0.50 | 同基准 |
| O3 | yuejin 选中 Piano.1；melody 均音高 ≥ 70，且不含 Voice.1 低音（平均 < 55） | 断言 + 报告 |
| O4 | `chosen_voice` 显式传入时 100% 优先；自动结果写入 `omr.chosen_voice` | `tests/test_omr_voice_select.py` |
| O5 | 无 pitched note / 单音组时回退 max(音符数)，不崩 | 单测 |
| O6 | 全量 OMR 相关测试 + 全量后端测试通过 | `pytest` |

### 2.3 简谱 OCR P0

| # | 标准 | 检查方式 |
|---|---|---|
| J1 | 16 图 `parse_ok` ≥ **14/16（87.5%）**；至少 12/16（75%）且必须包含童话 445698 | 基准脚本 |
| J2 | 中位 `measures_ok/checked` ≥ **0.65**（基线 0.551） | 基准脚本 |
| J3 | 解析错误（ERR_FORMAT）为 0：任何非法 token 都被过滤/降级为可编辑文本，不再整页失败 | `tests/test_jianpu_ocr_p0.py` |
| J4 | `童话_445698`（当前必败）可解析出 Score，≥ 8 小节、≥ 60 音 | 基准断言 |
| J5 | 干净 fixture（`twinkle.jianpu.png`、`f01_all_durations.png`、`f03_triplet.png`）音符 F1 不下降，解析仍成功 | `tests/test_jianpu.py` / 新 fixture 测试 |
| J6 | 单页 OCR 中位 ≤ 30s、最慢 ≤ 45s（基线中位 ~25s）；无新增重型依赖 | 基准耗时 |
| J7 | 保留 `jianpu_text` 可编辑兜底；低置信/小节溢出仍上报 | API 响应字段 |

### 2.4 全局

- 后端全量：0 failed；前端：0 failed；build 成功。
- 服务 `harp-tab` health 200、Tailscale 8448 200。
- 浏览器 E2E：MIDI 两首 NG4YU 手选/自动；图片《岳人の歌》自动选中主旋律；简谱之家「后来」第 2 页成功、「童话」不再空白（至少可解析/可编辑）。
- 所有验证证据写入 `research/p0-acceptance-2026-11-15.md`，并在最终 artifact 中汇总。
- 代码提交到 git，tag `v3-p0-2026-11-15`；不提交 523MB references/、195MB .scratch。

## 3. 设计（seam 与接口）

### 3.1 MIDI

- **Seam 1**：`engine.parsing.midi.parse(bytes) -> Score`：新增 `Voice.program/channel/is_drum`、`Note.velocity`；只增字段。
- **Seam 2**：`engine.melody.voice_score(voice, context=None) -> float` 与 `pick_melody_voice(score, chosen_voice=None) -> int`：所有打分/叠奏检测藏在实现内；测试只断言选中结果与元数据，不断言权重。
- **UI seam**：`frontend/src/components/ParamBar.vue` 接收 `voices` + 可选的 `voiceHints`/`chosen`；排序逻辑在组件内，手选事件仍发 `chosen_voice`。
- 叠奏检测放 `engine/melody.py` 内部（或 `engine/voice_cluster.py`，若超过 ~150 行）；`pick_melody_voice` 入口不变。

### 3.2 OMR

- **新模块**：`engine/omr/voice_select.py::select_melody_voice(score, chosen_voice=None) -> int`
  - 输入 `Score.voices`（voice 名如 `Piano.5.s2` / `Voice.1`）；
  - 解析 `(part, staff)`；按组过滤 < 最大组 25%；取平均音高最高组；组内取音符最多；兜底 max(音符数)；显式 chosen_voice 优先。
- **Seam**：`backend.omr_service._score_payload` 只改一行调用；`tests/test_omr_voice_select.py` 直接测新模块（不需要跑 homr）。
- 不改 `extract_melody`；payload 结构不变。

### 3.3 简谱 OCR

- **Seam 1**：`tools/jianpu_omr_rapid.recognize_image(path) -> dict`（`text/meta`）：内部做预处理、行筛选、token 清洗、约束；测试用 fixture 图片断言 text/parse。
- **Seam 2**：`engine.jianputext.parse_number_text(text) -> Score`：容忍坏 token（过滤/替换为 rest）还是仅在 runner 清洗？**选择 runner 清洗 + parser 保持严格**，避免放宽产品文本语法；但 runner 输出必须能 parse。
- 预处理扩展点：`engine/omr/preprocess.py::prepare` 增加 `upscale/denoise/deskew` 可选参数（默认不变，避免五线谱回归）；简谱 runner 调用专用 `prepare_jianpu`。
- 行筛选：在 `ocr_words` 后、`group_rows` 前过滤：
  - 文本归一化：全角→半角；只保留数字/`|`/`-`/`～`/括号；
  - 丢弃含 CJK/拉丁字母的歌词框、`8/9`（非简谱音级）框；
  - 用 y 带 + 高度识别歌词行（位于谱行下方、字高更小/更宽），不送 `build_rows`；
  - 对贴边/极小框丢弃。
- 小节修复：barline 检测失败时按拍数切分；单行内 overfull 先尝试切分，不行标 warning；不要生成非法 token。
- 输出：始终保留 `jianpu_text`；`low_confidence` 记录被丢弃的歌词/坏 token 数量。

## 4. 工作流与写权限

| 工作流 | owner | 写权限 | 交付 |
|---|---|---|---|
| 规划/git/集成 | Lead | `docs/v3/`、最终 merge、浏览器验收 | 本文件、最终报告、tag |
| MIDI P0 | `midi-p0-engineer` | `engine/model.py`、`engine/parsing/midi.py`、`engine/melody.py`、`frontend/src/components/ParamBar.vue`、`tests/test_midi_p0.py`、`tests/test_midi_metadata.py`、`frontend/tests/paramBar.test.js`、`tools/bench_midi_voice.py` | 代码 + 9 例基准 + 测试 |
| OMR P0 | `omr-p0-engineer` | `engine/omr/voice_select.py`（新）、`backend/omr_service.py`、`tests/test_omr_voice_select.py`、`tools/bench_omr_voice.py` | 代码 + 5 例基准 + 测试 |
| 简谱 OCR | `jianpu-ocr-engineer` | `tools/jianpu_omr_rapid.py`、`engine/omr/preprocess.py`、`engine/omr/jianpu.py`、`engine/jianputext.py`、`tests/test_jianpu_ocr_p0.py`、`tools/bench_jianpu_ocr.py`、`tests/fixtures/jianpu_p0/` | 代码 + 16 图基线/复测 + 测试 |
| 独立验收 | `p0-verifier` | `tmp/p0-verify/`、`research/p0-acceptance-2026-11-15.md` | 独立复跑、对照报告、回归清单 |

**依赖**：MIDI/OMR/OCR 三条互不共享文件；`backend/omr_service.py` 只归 OMR；OCR 不改 `backend/`。Lead 在三条都完成后做合并、全量测试、浏览器 E2E、最终 commit/tag。

## 5. 执行顺序（TDD 垂直切片）

1. **基线**：Lead 补 OCR 基线；三个 owner 各自跑一次自己的基准，确认起始数字。
2. **红**：每个工作流先加一个失败测试（MIDI：concert Band 断言 Flute1；OMR：yuejin 断言 Piano.1；OCR：童话 445698 parse_ok）。
3. **绿**：最小实现 → 跑单测 → 扩下一个用例（9 例/5 例/16 图）。
4. **回归**：全量测试；独立 verifier 复跑；Lead 浏览器。
5. **提交**：分三条 commit（midi/omr/ocr）+ 一条验收报告 commit；tag `v3-p0-2026-11-15`。

## 6. 风险与回滚

- **MIDI 权重过拟合**：9 例手调；落地前用 3 个额外曲库曲目做 hold-out（`twinkle_eyob`、`satb_steel`、`pop909:002`），任一回归 > 0.02 就回退该项。
- **OMR part/staff 命名不稳定**：`top_register_staff` 依赖 voice 名；若解析不到 `(part, staff)`，回退 max(音符数)。保留 `chosen_voice` 手选。
- **OCR 误删歌词/数字**：所有过滤只影响 runner 的 notation 行；`jianpu_text` 始终保留；低置信上报；干净 fixture 必须不回归。
- **git**：基线 tag 回滚；三条 commit 独立，可 `git revert` 单条；不提交大资产。
- **部署**：只重启 `harp-tab` 一次；回滚见 `MAINTENANCE.md`。
