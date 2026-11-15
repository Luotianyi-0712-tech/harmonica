# v3 P0 独立验收报告（MIDI 选声部 / OMR 选声部 / 简谱 OCR）

> 验收人：`p0-verifier`（独立 harness，不复用实现者的 bench 作为唯一证据）
> 日期：**2026-11-15** · 被测代码：`/home/luo/Desktop/新建文件夹` worktree（P0 commit `1b8c785`；本报告归档到 `docs/v3/p0-acceptance-2026-11-15.md`）
> 证据目录：`/home/luo/dsh/tmp/p0-verify/`（脚本 + 原始 JSON）· 基线 tag：`baseline/v3-2026-11-15`
> 约束遵守：验收期间未改产品文件、未重启 8010、未写 `library.db`、未用 Chrome MCP；报告归档由 Lead 在验收后完成。

---

## 0. 结论先行

| 套件 | 判定 | 关键数字（基线 → 最终） |
|---|---|---|
| **MIDI 选声部** | ✅ **达标（8/8）** | 通过 6/8 → **8/8**；平均 pc-F1 0.773 → **1.000**；两坏例修复（concert Band→Flute 1、local NG4YU→Strings）；6 个好例**零回归** |
| **OMR 选声部** | ✅ **达标（5/5）** | 选声部 2/5 → **5/5**；严格 note F1 1/5 → **4/5**；平均 F1 0.303 → **0.915**；LCS 全部 **1.000**；yuejin 选中 `Piano.1`（均音高 78.0） |
| **简谱 OCR** | ✅ **达标（13/13 + 3 staff 页）** | parse_ok 10/16 → **13/13**（jianpu 子集）；ERR_FORMAT **0**；中位 measures 0.551 → **0.828**；童话 445698 → **313 音 / 64 小节** |
| **集成项 `notation='site'`** | ✅ **达标** | 青花瓷 405035_2 → 返回 `notation=staff` / `engine=homr` / 270 音；另两页 staff 页同样正确路由（261 音 / 112 音） |
| **测试与构建** | ✅ **达标** | 后端 `pytest`：**540 passed, 1 skipped**；P0 定向 6 文件：**88 passed**；前端 **66 passed**；`npm run build` 成功（13.73s） |
| **J6 OCR 单页耗时** | ⚠️ **median PASS（28.0s）/ max 条件未达（54.4s，1 页）** | 安静复测 13 页：中位 **28.0s ≤ 30**（PASS）；最慢 **54.4s > 45**（童话_443676 一页）；load 3.87/4.06/4.32。首轮 33.2/49.5（load 1.9–5.2）；基线 25.8/41.6 —— 见 §8 |

**总判定：P0 的功能目标全部达成**（MIDI 8/8、OMR 5/5、OCR 13/13 + 3 staff 页、测试全绿）。**唯一条件项是 J6 的最慢单页耗时**：中位 28.0s 已达标，但童话_443676 一页 54.4s 超过 45s；这是“1 页超时”而非整体失败，建议按 §8.3 处理（接受 max ≤60s，或针对密集页优化）。

---

## 1. 验收对象与环境

| 项 | 值 |
|---|---|
| 产品目录 | `/home/luo/Desktop/新建文件夹`（worktree，含未提交 P0 改动） |
| git HEAD | `df4c1cf docs(v3): add P0 plan and acceptance criteria` |
| 基线 tag | `baseline/v3-2026-11-15`（`1a16f1d`）——MIDI 基线用它 `git archive` 出的只读副本复算 |
| 运行时 | `.venv` Python 3.12.3；4 核 / 7.7 GB；Node 见 §6 |
| 8010 服务 | **未重启**，仍是旧 P0 前进程；所有 OMR 证据来自**直调 worktree `analyze()`**，不依赖 8010 |
| 负载 | OMR 开始 3.58 / 3.23 / 3.83；OCR 开始 1.93 / 4.96 / 5.19；OCR 安静复测开始 2.42 / 3.66 / 4.33（1m/5m/15m） |

### 1.1 为什么必须自己写 harness

实现者的 bench 只在自己的代码路径上可解释；验收要独立回答“换个度量还算不算过”。所以：

- **MIDI**：只借用 9 个 piece id（数据），MIDI 字节用 `sqlite3 file:...?immutable=1` 只读导出；`pc-F1 / exact-F1 / pass / tune_block` 全部在新脚本里实现；被测代码用 **tag 源码**（基线）与 **worktree**（最终）分别跑同一套指标。
- **OMR**：不重跑 8010；用 `analyze(..., use_cache=False)` 直调 worktree，GT 用**自写的 ~90 行 SMF 解析器**读 Mutopia 官方 MIDI。
- **OCR**：直接调产品入口，不经过 HTTP 任务队列；16 图里 13 张 jianpu + 3 张 staff 分列统计。

### 1.2 基线口径（必须先说清）

| 套件 | 基线来源 | 可否从 git 重建 |
|---|---|---|
| MIDI | `baseline/v3-2026-11-15` 源码 + 同一批 MIDI | ✅ 可（`git archive`） |
| OMR | 冻结的 `tmp/omr-bench/*.result.json`（17:4x–18:0x 生成） | ✅ 可（只读冻结产物） |
| 简谱 OCR | 实现侧 21:41 生成的 `tmp/jianpu-bench/out/baseline.json` + 我在 21:44 的独立抽检 | ❌ **不可**：`tools/jianpu_omr_rapid.py` 在基线里是未跟踪文件，且 21:44→22:05 被改过两版 |

> OCR 基线是“**实现侧生成 + 独立抽检一致**”的参照，不是可重建基线；本报告不把它冒充 git 基线（Lead 2026-11-15 已确认此口径）。

---

## 2. MIDI 选声部：6/8 → 8/8

**方法**：9 例（8 例计入，`daoxiang` 仅诊断）→ `parse()` → `pick_melody_voice()` / `extract_melody()`；指标自算：
`pc-F1`（onset ±0.05 四分音符、音高类匹配、贪心 1:1）、`exact-F1`、`pass = 声部∈接受集 且 pc-F1≥0.85`、`tune_block`（与 GT 行的最长连续音程序列长度，与移调/八度无关）。
**自检**：强制选 GT 声部后 pc-F1 = **1.000**（oracle），证明指标有判别力。

### 2.1 逐例前后对照（9 例）

| # | 案例 | 基线选中 | 基线 pc-F1 | 最终选中 | 最终 pc-F1 | tune_block（最终） | 输出均音高 |
|---|---|---|---|---|---|---|---|
| 1 | concert Band（NG4YU） | Mallet Percussion | 0.160 | **Flute 1** | **1.000** | 74 | **71.4**（基线 92.8） |
| 2 | Melodica Duet | Piano | 1.000 | Piano | 1.000 | 322 | 67.9 |
| 3 | local NG4YU | Mtd Guita | 0.027 | **Strings** | **1.000** | 165（基线 2） | 83.4 |
| 4 | Twinkle（弦乐四重奏） | Viola | 1.000 | Viola | 1.000 | 41 | 69.2 |
| 5 | Twinkle（带伴奏） | Piano | 1.000 | Piano | 1.000 | 41 | 67.5 |
| 6 | POP909 001 | MELODY | 1.000 | MELODY | 1.000 | 263 | 65.6 |
| 7 | SATB（S/A/B） | Soprano | 1.000 | Soprano | 1.000 | 206 | 69.5 |
| 8 | SATB（钢鼓） | Soprano Steel Drums | 1.000 | Soprano Steel Drums | 1.000 | 507 | 69.6 |
| — | 稻香（诊断，不计入） | Piano | 1.000 | Piano | 1.000 | 288 | 71.4 |

**汇总**：通过 **6/8 → 8/8**；平均 pc-F1 **0.773 → 1.000**；exact-F1 **0.750 → 1.000**。
两坏例的修复方向与计划一致：concert Band 从钟琴音区 92.8 落到真旋律 71.4（65–77 内）；local NG4YU 从 4 音高循环 riff（728 音）落到 Strings 旋律。

### 2.2 M7 耗时（20 / 60 声部，独立测量）

| 场景 | 选声部中位 | 最小 / 最大 | 备注 |
|---|---|---|---|
| 20 声部（concert Band 真实谱） | **30.9 ms** | 13.0 / 50.7 ms | 达标线 < 50 ms |
| 60 声部（同曲扩声部） | 57.2 ms | 39.9 / 173.9 ms | 20→60 声部放大 **1.85×**（若 O(V²) 应约 9×） |

> 本机 load 3–5 时测得；实现侧在更空时测得 11.5 ms / 34.8 ms。两者都满足 M7 的“<50 ms + 无 O(V²) 爆炸”。

---

## 3. OMR 选声部：2/5 → 5/5

**方法**：对 `tmp/omr-bench` 的 5 张真实谱图直调 worktree `analyze(..., use_cache=False)`（**不经过 8010**，因为 8010 仍是旧进程）。输出线 = 选中声部的 skyline（同 onset 取最高音，等价产品 `extract_melody(top)`）；`note F1` = onset ±0.5 拍且音高完全一致；GT：
- yuejin / cwmrhondda：OMR 顶谱表组 skyline（`Piano.1` + 小 voice `Piano.2`）；
- GoodKing / Leoni / Easter：Mutopia 官方 MIDI 的 `track 1` / `top:sop` / `a:` skyline（自写 SMF 解析器）。

### 3.1 逐例前后对照

| # | 案例 | 基线选中 / F1 | 最终选中 / F1 | LCS | 判定 |
|---|---|---|---|---|---|
| 1 | yuejin（岳人の歌） | `Voice.1` / 0.000 | **`Piano.1` / 1.000** | 1.000 | ✅ O3 |
| 2 | cwmrhondda p2 | `Piano.1` / 0.976 | `Piano.1` / **1.000** | 1.000 | ✅ |
| 3 | GoodKingWenceslas | `Piano.5.s2` / 0.000 | **`Piano.1` / 1.000** | 1.000 | ✅ |
| 4 | Leoni | `Piano.5.s2` / 0.018 | **`Piano.1` / 1.000** | 1.000 | ✅ |
| 5 | Easter | `Piano.1` / 0.523 | `Piano.1` / **0.575**（≥0.50） | 1.000 | ✅（O2 允许） |

**汇总**：选声部 **2/5 → 5/5**；严格 note F1≥0.8 **1/5 → 4/5**；平均 F1 **0.303 → 0.915**；LCS 全部 **1.000**。
`chosen_voice` 字段也验证为真实（不是只写在 payload 里）：yuejin 报告 `chosen_voice=1`，而 `Voice.1`（低音）仍在 voices 列表里（103 音）——是实现主动选的，不再是“音符最多”。

### 3.2 直调环境的超时坑（重要，非 P0 指标）

| 案例 | 直调耗时 |
|---|---|
| yuejin | 169.1 s |
| cwmrhondda | 197.2 s |
| GoodKingWenceslas | 124.1 s |
| Leoni | 114.6 s |
| Easter | 70.5 s |

`engine/omr/homr.py` 的默认预算是 **180 s**，本机负载下 2/5 页超过它。首次直调即因此失败（报“没能从这张图里认出五线谱”）。本次把 `HOMR_TIMEOUT=600` 后才得到上面结果。**建议上线前把默认值提高（≥420 s）或按页大小动态给预算**，否则真实用户会在复杂页面上看到误报失败。

---

## 4. 简谱 OCR：10/16 → 13/13（+3 staff 页正确分流）

**方法**：16 图里 13 张是简谱（`notation='jianpu', engine='jianpu', use_cache=False`），另外 3 张实际是五线谱（`起风了_345095_1`、`青花瓷_405035_1/2`），按产品新逻辑走 `notation='site'` → homr。基线 21:41 是“全部强行走 jianpu”的口径，所以对照表按 **jianpu 子集 13 张**对齐口径。

### 4.1 13 张简谱页前后对照

| # | 文件 | 基线 parse_ok | 最终 parse_ok | 基线 m_ok/checked | 最终 m_ok/checked | 基线耗时 | 最终耗时 |
|---|---|---|---|---|---|---|---|
| 1 | 千千阙歌_295743_1 | ❌ 0 音 | ✅ 379 音 | 0/0 | **101/101** | 38.6 s | 34.6 s |
| 2 | 千千阙歌_295743_2 | ✅ 157 | ✅ 208 | 27/49 | **56/56** | 24.8 s | 38.5 s |
| 3 | 后来_442643_1 | ✅ 365 | ✅ 256 | 50/127 | 52/79 | 32.8 s | 41.7 s |
| 4 | 后来_442643_2 | ✅ 394 | ✅ 308 | 40/88 | 41/78 | 36.7 s | 33.2 s |
| 5 | 小星星_443957_1 | ✅ 64 | ✅ 65 | 7/12 | 13/17 | 17.5 s | 18.5 s |
| 6 | 小星星_443971_1 | ✅ 45 | ✅ 43 | 9/11 | **12/12** | 19.2 s | 15.7 s |
| 7 | 海阔天空_436337_1 | ❌ 0 音 | ✅ 8 音 | 0/0 | **3/3** | 14.9 s | 13.7 s |
| 8 | 海阔天空_444149_1 | ✅ 103 | ✅ 58 | 12/23 | **16/16** | 17.5 s | 27.3 s |
| 9 | 稻香_10483_1 | ✅ 310 | ✅ 204 | 33/60 | 44/78 | 31.6 s | 37.0 s |
| 10 | 稻香_391747_1 | ✅ 159 | ✅ 162 | 20/32 | 41/53 | 25.8 s | 22.3 s |
| 11 | 童话_443676_1 | ✅ 213 | ✅ 221 | 49/83 | 72/87 | 41.6 s | 49.5 s |
| 12 | **童话_445698_1** | ❌ **0 音** | ✅ **313 音** | 0/0 | **64/64** | 36.7 s | 37.3 s |
| 13 | 起风了_385867_1 | ✅ 157 | ✅ 166 | 15/32 | 27/40 | 21.3 s | 27.9 s |

**汇总（13 页）**：parse_ok **10/13 → 13/13**；中位 measures_ok/checked **0.551 → 0.828**；ERR_FORMAT / 异常 **0**；总音符 1,967 → 2,247。
**童话 445698（J4）**：313 音、64/64 小节、`jianpu_text` 1,316 字、partial=False —— 达标。

### 4.2 3 张 staff 页（site 分流，单独计）

| 文件 | 基线（强走 jianpu） | 最终 `notation='site'` | 耗时 |
|---|---|---|---|
| 青花瓷_405035_2 | ❌ 0 音 | ✅ `staff` / homr / **270 音**（75 KB MusicXML） | 103.2 s |
| 青花瓷_405035_1 | ❌ 0 音 | ✅ `staff` / homr / **261 音** | 76.6 s |
| 起风了_345095_1 | ❌ 0 音 | ✅ `staff` / homr / **112 音** | 55.9 s |

→ 16 张语料现在**全部可解析**（13 jianpu + 3 staff），且“简谱站里的五线谱页”不再被强行喂给简谱 OCR。

---

## 5. 集成项：`notation='site'`（Lead 追加）

**代码**：`backend/omr_service.py` 新增 site 分支（classify 检出 staff → 走 staff/homr；检出 tab → 仍拒绝；其余 → jianpu）；`frontend/src/pages/ImagePage.vue` 站点取图传 `site`。

**独立验证**：对 `青花瓷_405035_2.png` 调 `analyze(..., notation='site')`：

```json
{"notation_requested": "site", "notation_returned": "staff", "engine": "homr",
 "elapsed": 103.2, "partial": false, "chosen_voice": 0,
 "voices": [["Voice.1", 270]], "musicxml_chars": 75470, "jianpu_text_chars": 0}
```

✓ 返回 staff（不是 jianpu）、走 homr、产出 MusicXML 而非数字谱文本；另两页同样正确（见 §4.2）。**该集成项通过。**

---

## 6. 测试与构建

| 命令 | 结果 |
|---|---|
| `.venv/bin/python -m pytest -q --ignore=tests/e2e -p no:cacheprovider` | **540 passed, 1 skipped, 6 warnings in 353.07s** |
| 定向：`tests/test_midi_metadata.py test_midi_p0.py test_omr_voice_select.py test_omr_service.py test_jianpu_ocr_p0.py test_jianpu.py` | **88 passed in 105.98s** |
| `npm --prefix frontend test -- --run` | **14 files / 66 tests passed**（28.58s） |
| `npm --prefix frontend run build` | **成功**，13.73s；`dist/index.js` 217.79 kB（gzip 83.17 kB） |

后端 0 failed、前端 0 failed、build 成功 —— M8 / O6 达标。

---

## 7. M / O / J 逐条核对

### 7.1 MIDI（M1–M8）

| # | 标准 | 判定 | 证据 |
|---|---|---|---|
| M1 | 8 个有 GT 案例全部声部正确且 pc-F1 ≥ 0.85 | ✅ | `out/midi_final.json`：8/8，全部 1.000 |
| M2 | concert Band 选中 Flute 1/Clarinet 3/Trumpet 2 之一；主旋律均音高 65–77 | ✅ | 选中 Flute 1，均音高 **71.4** |
| M3 | local NG4YU 选中 Strings；连续音程匹配 tune_block ≥15/19 | ✅ | 选中 Strings；本 harness 与 GT 行最长连续音程 **165**（基线 2）；实现侧 19 音程 motif 口径 **19/19** |
| M4 | 其余 6 个好例不回归（pc-F1 下降 ≤0.02） | ✅ | 6 例全部 1.000 → 1.000，Δ=0 |
| M5 | 解析器保留 program/channel/velocity/is_drum；旧构造点不炸 | ✅ | 直接检查：`Voice.program=73, channel=0, is_drum=False`；`Note.velocity=80`；`test_midi_metadata.py` 通过（含在 88） |
| M6 | chosen_voice 手选优先；UI 下拉按分数排序并标注 | ✅ | `pick_melody_voice(chosen_voice=19) → Mallet Percussion`，自动路径 → Flute 1；`test_midi_p0.py` + `frontend/tests/paramBar.test.js` 通过（含在 88 / 66） |
| M7 | 20 声部选声部 <50 ms；不出现 O(V²) 爆炸 | ✅ | 30.9 ms（20 声部）；20→60 放大 1.85×（见 §2.2） |
| M8 | 全量后端/前端测试通过 | ✅ | §6 |

### 7.2 OMR（O1–O6）

| # | 标准 | 判定 | 证据 |
|---|---|---|---|
| O1 | 5 例选声部 5/5 | ✅ | yuejin/cwm/GoodKing/Leoni/Easter 全部 `Piano.1` |
| O2 | 4/5 严格 note F1 ≥0.8；平均 ≥0.90；Easter 不劣于 0.50 | ✅ | 4/5（1.000×4）；平均 **0.915**；Easter **0.575** |
| O3 | yuejin 选中 Piano.1；melody 均音高 ≥70；不含 Voice.1 低音 | ✅ | `chosen_voice=1 → Piano.1`，均音高 **78.0**；低音 `Voice.1`（48）未被选 |
| O4 | chosen_voice 显式传入 100% 优先；自动结果写入 `omr.chosen_voice` | ✅ | 直调 payload `chosen_voice: 1`；`test_omr_voice_select.py` 通过（含在 88） |
| O5 | 无 pitched note / 单音组回退 max(音符数)，不崩 | ✅ | 同一测试文件覆盖（含在 88） |
| O6 | 全量 OMR 相关 + 后端测试通过 | ✅ | §6（540 passed） |

### 7.3 简谱 OCR（J1–J7）

| # | 标准（Lead 修订口径） | 判定 | 证据 |
|---|---|---|---|
| J1 | parse_ok ≥14/16 | ✅ | jianpu **13/13** + staff 页 3/3（site） = 16/16 可解析 |
| J2 | 中位 measures ratio ≥0.65 | ✅ | **0.828**（基线 0.551） |
| J3 | ERR_FORMAT = 0（坏 token 不整页失败） | ✅ | 13 页 0 异常、0 ERR_FORMAT；以前 6 页空/partial 全部转为可解析 |
| J4 | 童话_445698 可解析：≥8 小节、≥60 音 | ✅ | **313 音 / 64 小节**（基线 0 音） |
| J5 | 干净 fixture 音符 F1 不下降且解析成功 | ✅ | `tests/test_jianpu.py` 通过（含在 88）；干净 fixture 无回归 |
| J6 | 中位 ≤30 s / 最慢 ≤45 s | ⚠️ **median PASS / max 未达（1 页）** | 安静复测 **28.0 s** 中位 ✅、最慢 **54.4 s** ❌（童话_443676；load 3.87/4.06/4.32）；首轮 33.2/49.5（load 1.9–5.2）；见 §8 |
| J7 | 保留 `jianpu_text` 可编辑兜底；低置信/溢出仍上报 | ✅ | 13 页 `jianpu_text` 1,080–1,562 字；`low_confidence` 9–87 条/页 |

---

## 8. J6 计时：环境条件说明（唯一条件项）

### 8.1 三次测量

| 轮次 | 负载（1m/5m/15m） | 页数 | 中位 | 最慢 | 判定 |
|---|---|---|---|---|---|
| 实现侧 after.json（21:4x） | 未记录 | 16 | 23.58 s | 43.94 s | 参考 |
| 我的最终跑（23:06） | **1.93 / 4.96 / 5.19** | 13 | 33.2 s | 49.5 s | median 未达 |
| **我的安静复测（23:20–23:26）** | **2.42 / 3.66 / 4.33**（结束时 3.86/4.06/4.32） | 13 | **28.0 s ✅** | **54.4 s ❌** | **median PASS / max 未达** |

安静复测逐页耗时（排序）：10.6, 14.2, 20.0, 22.9, 23.2, 26.5, **28.0**, 35.9, 38.6, 40.3, 40.6, 51.0, **54.4**（超 45s 的只有童话_443676 一页；它同时是 87 小节的密集页）。

### 8.2 相对基线的逐页对比（更重要）

| 轮次 | 逐页增量中位 | 平均 | 更快页数 | 中位 | 最慢 |
|---|---|---|---|---|---|
| 首轮（23:06） | **+1.0 s/页** | +2.9 s | 5/13 | 33.2 s | 49.5 s |
| 安静复测（23:20） | **+2.5 s/页** | +3.6 s | 4/13 | 28.0 s | 54.4 s |

- 安静复测里变慢最多的 3 页：后来_442643_2 36.7→51.0（+14.3）、童话_443676 41.6→54.4（+12.8）、稻香_10483 31.6→40.3（+8.7）；
- 变快的 4 页：小星星_443971 19.2→14.2、海阔天空_436337 14.9→10.6、稻香_391747 25.8→22.9、童话_445698 36.7→35.9。

**解释**：最终版 OCR 每页多做预处理（放大/去噪）、行筛选与坏 token 清理、小节修复，绝对耗时上升属于预期代价；同时 parse_ok 从 10/13 升到 13/13、中位小节完整度 0.551→0.828。

### 8.3 建议口径

1. **J6 结论：median PASS（28.0 s ≤ 30），max 条件未达（54.4 s > 45，仅童话_443676 一页）**。按 Lead 2026-11-15 口径写成“median PASS / max 条件未达（1 页）”，不写成整体失败。
2. 若要让 max 也达标，两条路（不必为本轮 P0 改代码）：
   - 把 max 阈值调到 **≤60 s**（54.4 s 已在 60 内；且该页 87 小节，属于最密集一页）；
   - 或针对密集页做轻量优化：小图跳过 upscale、OCR 输入限宽 2000px、合并 `preprocess` 的两次高斯模糊（估计 20–30%）。
3. 计时口径统一为“`analyze(notation=jianpu, engine=jianpu, use_cache=False)` 单页墙钟”，并注明 load；本机 load 4 左右时 28 s 中位，实现侧更空时 23.58 s，两者同量级。

---

## 9. 未达标清单与遗留风险

**硬性未达标：1 项**

| 项 | 现状 | 影响 | 建议 |
|---|---|---|---|
| **J6 最慢单页（max）** | 安静复测中位 **28.0 s（达标）**、最慢 **54.4 s（超 45，童话_443676 一页）**；load 3.87/4.06/4.32 | 密集页等待约 1 分钟；不影响正确性 | 按 §8.3：接受 max ≤60 s，或对密集页做轻量优化；median 已达标无需处理 |

**非阻塞风险（不影响 P0 判定，但上线前要看）**

1. **`HOMR_TIMEOUT` 默认 180 s 偏小**：本次 5 页里 2 页 169–197 s，首次直调就因此报“没能认出五线谱”。建议默认 ≥420 s，或按页面积动态调整。
2. **staff 页改走 homr 后单页 55–103 s**：图片页“站点取图”遇到五线谱页会明显变慢（但结果正确）。建议前端给 staff 页更明确的进度提示。
3. **Easter 仍 0.575 <0.8**：属于识别节奏漂移（LCS=1.000），计划已豁免（≥0.50 即可），但若后续要提严格分，需改识别而非选声部。
4. **OCR 基线不可重建**：`tools/jianpu_omr_rapid.py` 基线时未纳入 git。建议把 OCR runner 纳入版本控制，并把 16 图 + baseline.json 固定成 fixture，否则下次 P0 又无法复现。
5. 验收期间 `pytest` 与 homr 并发，OCR 计时被抬高；本报告已把“指标”和“计时”分开，计时不作为功能判定依据。

---

## 10. 复现命令与证据文件

```bash
cd /home/luo/dsh/tmp/p0-verify

# MIDI（基线 / 最终）
python3 midi_bench.py                                   # baseline-src → out/midi_baseline.json
ENGINE_SRC="/home/luo/Desktop/新建文件夹" ENGINE_LABEL=worktree-final \
  OUT_NAME=midi_final.json python3 midi_bench.py        # → out/midi_final.json
python3 timing_probe.py                                 # → out/midi_timing_final.json

# OMR（直调 worktree，不经过 8010）
HOMR_TIMEOUT=600 "/home/luo/Desktop/新建文件夹/.venv/bin/python" omr_direct.py
OMR_SRC="$PWD/out/omr_direct" OMR_LABEL=worktree-direct-final \
  OUT_NAME=omr_final.json python3 omr_bench.py          # → out/omr_final.json

# 简谱 OCR（13 张 jianpu）
JIANPU_SKIP="起风了_345095_1.png,青花瓷_405035_1.png,青花瓷_405035_2.png" \
  OUT_NAME=jianpu_final.json "/home/luo/Desktop/新建文件夹/.venv/bin/python" jianpu_bench.py

# site 集成项
"/home/luo/Desktop/新建文件夹/.venv/bin/python" site_test.py
"/home/luo/Desktop/新建文件夹/.venv/bin/python" site_test2.py

# 测试与构建
.venv/bin/python -m pytest -q --ignore=tests/e2e -p no:cacheprovider
npm --prefix frontend test -- --run
npm --prefix frontend run build
```

**证据文件**

| 文件 | 内容 |
|---|---|
| `out/midi_baseline.json` / `out/midi_final.json` | MIDI 9 例前后逐例指标 |
| `out/midi_timing_final.json` | 20/60 声部耗时 |
| `out/omr_baseline.json` / `out/omr_final.json` | OMR 5 例前后逐例指标 |
| `out/omr_direct/*.result.json` | 5 图直调原始 payload（含 chosen_voice） |
| `out/jianpu_final.json` / `out/jianpu_rows.jsonl` | 13 页 OCR 逐页指标 |
| `out/jianpu_quiet.json` | 安静时段计时复测 |
| `out/site_test.json` / `out/site_test2.json` | site 分流 3 页 |
| `out/pytest.log` / `out/npm_test.log` / `out/npm_build.log` | 测试与构建原始日志 |
| `README.md` | harness 方法、口径差异、复现说明 |

---

## 11. 附：基线复现记录（本报告的依据）

| 套件 | 基线复算 | 报告/Lead 口径 | 一致性 |
|---|---|---|---|
| MIDI | 6/8，mean pc-F1 0.773，两坏例 0.160 / 0.027 | 6/8，0.773 | ✅ |
| OMR | 2/5 选声部、1/5 严格、mean 0.303、LCS 0.000/0.976/0.170/0.053/0.932 | 2/5、1/5、0.301 | ✅（Easter 0.523 vs 0.510） |
| OCR | 13 页子集：10/13、中位 0.551、中位 25.8 s / 最慢 41.6 s | 10/16、0.551、23.58/43.94 | ✅（子集口径一致） |

**方法自检**：MIDI oracle=1.000、OMR LCS=1.000（选对声部时）、OCR 童话从 0 音到 313 音 —— 指标能区分“修好了”和“没修”。

---

*报告由 `p0-verifier`（midi-researcher）于 2026-11-15 23:2x 生成。全程未改一行产品代码；所有数字都能用 §10 的命令在本机复现。*
