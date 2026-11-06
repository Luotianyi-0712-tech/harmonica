# v2 完整测试计划（验收级，不是“小星星”）

> 目标：证明**完整链条**能从真实 MIDI / 钢琴谱图片 / 简谱图片 / 音频 / 旧 tab 出发，经过识别、规范化、简谱/指法、目标切换、试听、导出，再回读仍然正确。
> 本文是 M9 的发布门，也是 M1–M8 各切片验收的汇总。`小星星`只做 smoke，**不进入验收结论**。
> 契约见 `contracts.md`；切片见 `slices/`。

---

## 0. 验收主线（先看这两条）

**主线 A — MIDI 出发（T1/T6/T7）**
```
真实 MIDI（8 首，含 3/4、4/4、6/8、9/8、2/2、小调、多轨、弱起、tempo map）
→ /api/import → Score（调号/拍号/小节/旋律）
→ C 调半音阶基准（固定映射）→ 十孔（琴调/把位/弯音）→ 复音（换琴/改音）
→ 标准简谱 layout + 基准指法行 + 目标指法行
→ 试听（采样/合成）→ 导出 PNG(300dpi)/PDF/SVG/MIDI/文本
→ 重新导入导出 MIDI → 音高/时值序列与 melody 一致
```

**主线 B — 钢琴谱图片/PDF 出发（T2/T3/T7）**
```
真实钢琴谱图片/PDF（干净印刷、手机拍照、四声部密集、单行、两页、糊图负例）
→ /api/jobs/omr → 预处理 → 记谱族判定 → homr → MusicXML
→ 和弦折叠/旋律选择 → 与真值对比（P/R/F1、小节拍数、调号/拍号）
→ 简谱 + 指法（同源）→ 校正 1 个错音 → /api/render（不重跑 OCR）
→ 三 target → 导出 → 回读/打开
```

这两条主线必须真实跑通；只跑小星星/玩具谱不算验收。

---

## 1. 原则

1. **测外部行为**：HTTP 响应、Score/Result 结构、简谱 layout/SVG、导出文件可回读；不测私有实现细节。
2. **最高接缝优先**：优先用 `/api/import`、`/api/interchange`、`/api/render`、`/api/export`、`/api/jobs/*`、`/api/library/*` 做端到端；只有纯函数（解析/时值/排版）才做 unit。
3. **真值驱动**：每个验收用例都有 `ground_truth.json`（人工校对的音高/时值/小节/调号/拍号），不是“看起来对”。
4. **失败也要有断言**：糊图、复音、噪声、超限、取消、超时都必须返回可行动的 code/message，不能 500 或静默出谱。
5. **慢测试分层**：PR 只跑快速契约/单测；homr/RapidOCR/basic-pitch/全链跑 nightly 或手动；发布前跑完整 G9。
6. **数据合法**：只用公版/CC/自录/自生成素材，语料目录带 `LICENSE.md` 与来源 URL；不塞版权流行曲。

---

## 2. 测试层级与工具

| 层 | 范围 | 工具/命令 | 何时跑 | 目标时长 |
|---|---|---|---|---|
| L0 单测 | parsers、textmarks、durations、jianpu IR/layout、keys、melody、library DB | `pytest -m "not slow"` | 每次 PR | <3 分钟 |
| L1 契约/集成 | API v2、错误码、jobs（mock 引擎）、export、library（100 行假数据） | `pytest -m integration` | 每次 PR | <5 分钟 |
| L2 全链验收 | 真实 MIDI/图片/音频/文本 → 转换 → 导出 → 回读 | `pytest -m e2e` + `scripts/e2e/run_full_chain.py` | nightly/手动 | 45–90 分钟 |
| L3 UI/视听 | 三页、抽屉、校正器、播放、导出打开、移动端 | Vitest + 手动 + Playwright（P1） | 每个 M5 门 + 发布前 | 20–30 分钟 |
| L4 性能/内存 | OMR/音频耗时、峰值 RSS、并发、缓存、磁盘 | `scripts/e2e/perf.py` + `/usr/bin/time -v` | M9/发布前 | 20 分钟 |

依赖（dev）：`pytest`、`httpx`、`pytest-asyncio`、`Pillow`、`mido`（独立 MIDI oracle）、`pypdf`（PDF 页数）、`numpy`；音频真模型测试另装 `requirements-audio.txt`。
> 当前 `.venv` 没有 pytest；M0 先装 dev 依赖并记录基线。

---

## 3. 验收语料（acceptance corpus）

目录：`tests/e2e/corpus/`，每条一个子目录，含输入文件、`ground_truth.json`、`meta.json`。
所有素材：公版（Mutopia/IMSLP/Open Hymnal）、自录、自生成；`LICENSE.md` 写来源/许可/URL/生成方式。

### 3.1 MIDI（8 条）

| ID | 曲目/类型 | 调/拍 | 为什么选 | 期望 |
|---|---|---|---|---|
| `midi_bach_minuet` | Bach, Minuet in G, BWV Anh.114 | G / 3/4 | 最常用的入门古典，3/4、32 小节 | 音高/时值 100%；调号 G；小节 32 |
| `midi_ode_joy` | Beethoven, Ode to Joy | C / 4/4 | 单旋律基准 | 100%；无和弦 |
| `midi_jesu_joy` | Bach, Jesu, Joy of Man's Desiring | G / 9/8 | 密集 16 分/三连音、9/8 | 时值/三连音解析正确 |
| `midi_greensleeves` | Greensleeves | A minor / 6/8 | 小调、6/8、附点 | 小调 1=关系大调；6/8 分组 |
| `midi_bourree_emin` | Bach, Bourrée in E minor | E minor / 2/2 | 小调、2/2、快速 | 2/2 小节、调号 |
| `midi_multitrack_pop` | 自编/免版税，旋律+和弦+鼓 | C / 4/4 | 多轨、鼓轨、伴奏 | 选旋律轨；去鼓；和弦折叠 |
| `midi_tempo_map` | 自编，含 2 次 tempo change | C / 4/4 | tempo map | 首 tempo + warning；不崩 |
| `midi_pickup` | 自编/公版，弱起 | G / 3/4 | 弱起小节 | pickup_beats 正确；首小节不补满 |

### 3.2 钢琴谱图片/PDF（5 正 + 1 负）

| ID | 素材 | 类型 | 为什么选 | 期望 |
|---|---|---|---|---|
| `img_staff_minuet_clean` | Minuet in G 单页 300dpi PNG | 干净印刷 | 基准五线谱 | 音符 P/R/F1 ≥0.92/0.90/0.91；小节 ≥0.90 |
| `img_staff_minuet_photo` | 同页做透视/阴影/JPEG/旋转 | 手机拍照模拟 | 真实拍照 | P/R ≥0.85/0.82；小节 ≥0.85 |
| `img_staff_chorale_dense` | Bach 四声部圣咏，grand staff | 和弦密集 | 和弦折叠/声部选择 | 折叠后旋律 P/R ≥0.85；不 29/29 拍数失败 |
| `img_staff_ode_simple` | Ode to Joy 单行 | 简单旋律 | 低难度回归 | 100% 左右；小节 100% |
| `img_staff_sonatina_p1/p2` | 两页 sonatina（PD） | 多页 PDF | 页码选择 | page=1/2 分别识别；不乱页 |
| `img_staff_blurry` | 低分辨率/模糊 | 负例 | 失败可行动 | `ERR_OMR` 或明确 warning；不返回垃圾谱 |

### 3.3 简谱图片（3 正 + 1 负）

| ID | 素材 | 类型 | 为什么选 | 期望 |
|---|---|---|---|---|
| `img_jianpu_clean` | 独立 HTML/CSS 渲染（不是本引擎输出） | 印刷简谱 | 避免“自己测自己” | 数字准确 ≥0.95；小节 ≥0.85 |
| `img_jianpu_dense` | 29 小节密排，含减时线/附点/八度点 | 密集 | 现有 OrpheusNet 的退化场景 | 同上；减时线/八度点不丢 |
| `img_jianpu_photo` | 同页做透视/阴影 | 拍照 | 真实图 | 数字 ≥0.85；小节 ≥0.75；低置信高亮 |
| `img_jianpu_blank` | 空白/装饰图 | 负例 | 无音符 | `ERR_OMR`/`ERR_NO_NOTES` |

### 3.4 音频（6 + 2 负/边界）

| ID | 素材 | 时长 | 为什么选 | 期望 |
|---|---|---|---|---|
| `aud_hum_ode` | 自录哼唱 Ode to Joy | 30s | L1 主场景 | 旋律 F1 ≥0.85；八度错 ≤5% |
| `aud_whistle_greensleeves` | 自录口哨 | 20s | 气声/滑音 | F1 ≥0.85；时值误差 ≤0.5 拍 ≥80% |
| `aud_harmonica_solo` | 现有采样拼接的独奏 | 20s | 目标乐器音色 | F1 ≥0.85；不被气声骗 |
| `aud_flute_solo` | 合成长笛/竖笛 | 20s | 单声部乐器 | F1 ≥0.85 |
| `aud_polyphonic_pop` | 自编 旋律+和弦+鼓 | 15s | 复音误判 | 必须 warning/polyphonic 标记；不崩 |
| `aud_noise` | 白噪声/环境声 | 5s | 负例 | `ERR_NO_NOTES`/明确失败 |
| `aud_silence` | 静音 | 5s | 负例 | `ERR_NO_NOTES` |
| `aud_long_90s` | 90s 单旋律 | 90s | 超限 | 413 或截断 + warning；不 OOM |

### 3.5 文本（5 + 1 长）

| ID | 内容 | 期望 |
|---|---|---|
| `txt_legacy_tab` | `1b 2d 3d-2 4b \| 5d ...` | 音高 exact；`rhythm_exact=false` + lost 提示 |
| `txt_v2_block` | v2 头 + 数字谱/指法双行 | 往返 exact；头保留；小节正确 |
| `txt_diatonic_g` | G 调十孔/第 2 把位 | 源琴 key/pos 解析；目标半音阶音高 exact |
| `txt_jianpu_marks` | 八分/十六分/附点/三连音/延音/休止 | 时值反算 exact；三连音标记 |
| `txt_malformed` | 未知 token/括号不匹配 | 400 + token 位置，不静默 |
| `txt_long_200` | 200 小节重复旋律 | 性能 <300ms；无栈溢出 |

### 3.6 真值格式

`ground_truth.json`：
```json
{
  "case_id": "midi_bach_minuet",
  "source": {"title": "Minuet in G", "composer": "J.S. Bach",
             "license": "Public Domain", "url": "https://..."},
  "score": {
    "fifths": 1, "mode": "major", "meter": "3/4", "tempo": 120,
    "measures": 32, "pickup_beats": 0,
    "melody": [
      {"midi": 67, "start": 0.0, "duration": 1.0, "measure": 1}
    ]
  },
  "expected": {
    "key_label": "G", "note_count": 96,
    "measure_count": 32, "first_8_midis": [67, 69, 71, 72, 74, 76, 77, 79],
    "difficulty": "beginner"
  },
  "label_method": "manual_from_mutopia_musicxml",
  "notes": "和弦已折叠为最高音；连音合并；tempo 取首值"
}
```
- 图片/音频的真值必须来自**独立来源**（MusicXML/MIDI/人工标注），不能由被测引擎生成。
- 所有 note 的 start/duration 以四分音符为单位；tie 合并；伴奏/和弦折叠规则与 `melody.pick` 一致，并在 `notes` 说明。
- `meta.json` 存文件 sha256、尺寸、页号、生成脚本、许可。

---

## 4. 全链用例（T1–T10）

### T1 MIDI 全链（8 条参数化）
```
POST /api/import (file=midi)
→ 断言 score：fifths/mode/meter/tempo/measures/pickup
→ 断言 melody：note_count/pitch/start/duration vs ground_truth（容差 1e-6）
→ POST /api/render (target=chromatic) → 断言 events == melody；baseline_tab 反查
→ POST /api/render (target=diatonic, bend=L2, harp_key=G/pos=2) → 断言 tab 反查；sub/bend 有 review
→ POST /api/render (target=tremolo) → 断言可达/改音/警告
→ POST /api/export (png/svg/pdf/midi/text) → 断言文件有效
→ 重新导入导出的 MIDI → 音高/时值序列 == melody（tie 合并，容差 1e-3）
→ 断言 fidelity：pitch_exact/rhythm_exact/key_preserved；lost 仅预期项
```
通过标准：8/8；小节和 100%；调号/拍号 100%；导出回读 100%。

### T2 钢琴谱图片/PDF 全链（5 正 + 1 负）
```
POST /api/jobs/omr (file, notation=auto, page=1)
→ 轮询：preprocess→classify→recognize→normalize→render；progress 单调
→ 断言 notation=staff、engine=homr、partial=false
→ 断言 score/melody vs ground_truth：note P/R/F1、measure_correctness、key/meter
→ 断言简谱/指法/事件数一致（I8）
→ 修改 1 个错音/时值 → POST /api/render → 断言更新且不重跑 OCR
→ 三 target → export → 回读 MIDI → 对比
→ 断言 jianpu layout 无 NaN、PNG 300dpi、PDF 页数正确
```
通过标准：
- clean：P/R/F1 ≥0.92/0.90/0.91；小节 ≥0.90；key/meter exact。
- photo：P/R ≥0.85/0.82；小节 ≥0.85；key/meter exact。
- dense：折叠后 P/R ≥0.85；不再 29/29 拍数失败。
- PDF：页码 1/2 正确；不串页。
- blurry：明确失败/警告；不产生可导出垃圾。

### T3 简谱图片全链（3 正 + 1 负）
```
POST /api/jobs/omr (notation=jianpu) → 轮询
→ 断言 text/score/melody；低置信 token 有 flag
→ 在 CorrectionEditor 改 1 个八度点/时值 → POST /api/render
→ 断言小节拍数、时值、调号；转三 target；导出
```
通过标准：clean 数字 ≥0.95、小节 ≥0.85；dense 同上；photo ≥0.85/0.75；blank 明确失败。

### T4 音频全链（6 正 + 2 负）
```
POST /api/jobs/audio (file, mode=mono, max_seconds=60)
→ 轮询 decode→transcribe→quantize→key→score→render
→ 断言 tempo/key/melody/confidence/polyphonic_suspected
→ 对比 ground_truth：旋律 F1、八度错误、时值误差
→ ±12 修正 1 个八度 → POST /api/render → 断言
→ 三 target → export
→ noise/silence → ERR_NO_NOTES；90s → 413/截断+warning
```
通过标准：F1 ≥0.85（三类单声部）；八度错 ≤5%；时值误差 ≤0.5 拍 ≥80%；复音有标记；负例不崩。

### T5 文本互转全链（5 + 1 长）
```
POST /api/interchange (text, source_harp, target)
→ 断言 Score（音高/时值/小节/调号）
→ 重新格式化 → 重新解析 → 断言往返
→ 断言 fidelity（旧 tab 要标 lost；v2 要 exact）
→ 目标切半音阶/十孔/复音 → tab 反查
```
通过标准：v2/简谱 marks/双行块 exact；legacy 音高 exact + 节奏 lost；malformed 400 定位；200 小节 <300ms。

### T6 目标切换与不变式
```
同一 Score → 3 target（含换琴/把位/转调组合）
→ I3 baseline tab 反查 MIDI
→ I4 target tab 反查 MIDI（未解决为 null + review）
→ I8 事件数/指法数/旋律数一致
→ 每个 sub/bend/octave_shift 都有 review
→ 未确认 review 时 export 被拒（现有 ADR-0003）
```
通过标准：全部不变式通过；无静默改音。

### T7 导出有效性
| 格式 | 断言 |
|---|---|
| PNG | 宽高按 A4/300dpi（2480×3508 或对应裁剪）；DPI=300；可打开；无豆腐块（CJK 字体检查） |
| SVG | XML 解析成功；viewBox/宽高正确；items 数量与 layout 一致；无 NaN |
| PDF | 页数正确；A4；300dpi 图像；可打开 |
| MIDI | mido 可解析；音高/时值 == melody（tie 合并）；tempo/meter/key 正确 |
| 文本 | 重新 parse 后 events 一致；头保留 |
| 页脚 | 标题/调号/拍号/速度/来源/许可/生成时间存在 |

### T8 失败与边界
| 场景 | 期望 |
|---|---|
| 空文件/错误扩展名 | 400 `ERR_FORMAT` |
| 20MB 图片/10MB+ 音频 | 413 `ERR_TOO_LARGE` |
| 不支持的 MIME | 415 `ERR_MEDIA` |
| 图片无音符 | 422 `ERR_OMR`/`ERR_NO_NOTES`，给"换清晰图/裁单页" |
| 音频复音 | 200 + `polyphonic_suspected=true` + warning；不静默 |
| 音频静音/噪声 | 422 `ERR_NO_NOTES` |
| job 取消 | 状态 `cancelled`；不继续写结果 |
| job 过期 | 404/410 `ERR_JOB_NOT_FOUND` |
| 同时 OMR+音频 | 一个排队或 429 `ERR_JOB_BUSY`；不 OOM |
| 引擎未装 | 503 `ERR_OMR_DISABLED`；页面不 500 |
| 断网 | A 级缓存/随包可用；B 级置灰/提示 |

### T9 曲库全链
```
GET /api/library/search?q=minuet → A 结果可转换
POST /api/library/pieces/{id}/convert → Result v2
GET /api/library/pieces/{id}/file → MIDI 字节可解析
B 结果：convertible=false；GET file → 403；page_url 可打开
许可/来源字段存在；导出页脚含来源
离线：断网后 bundled/cached 可搜可转；B 置灰
```
通过标准：A 级 20 首抽检转换成功；B 级永不服务端下载；搜索 <200ms；`standard` 入库后磁盘 <12GB；`lite` <500MB。

### T10 性能/内存/并发
| 指标 | 阈值 |
|---|---|
| 1000 音 `render` | <300ms（CPU） |
| 60s 音频端到端 | ≤15s（basic-pitch ONNX，i3-2350M） |
| OMR 单页 | p50 ≤60s，p95 ≤120s（homr，1.2GB 峰值） |
| 峰值 RSS | OMR <2.5GB；音频 <2GB；全站 <5GB |
| 并发 | OMR/音频互斥；超出 429；不 OOM |
| 缓存 | 同 result_id 二次请求 <50ms |
| 磁盘 | 稳态 <12GB；硬上限 20GB |
| 长任务 | 取消在 5s 内生效；TTL 到期 410 |

---

## 5. 指标与阈值汇总

### 5.1 OMR（五线谱）
- 音符 precision/recall/F1：clean ≥0.92/0.90/0.91；photo ≥0.85/0.82；dense 折叠后 ≥0.85。
- 小节拍数正确率：clean ≥0.90；photo/dense ≥0.85；**这是 homr 实测 86% 的直接门槛**。
- 调号/拍号：clean/photo 100%；否则必须 warning。
- 可编辑率：100%（任何识别结果都能进校正器）。
- 失败可行动：100%（无空白 500）。

### 5.2 OMR（简谱）
- 数字准确率：clean/dense ≥0.95；photo ≥0.85。
- 八度点/减时线/附点：clean ≥0.90；photo ≥0.80。
- 小节拍数：clean ≥0.85；photo ≥0.75。
- 低置信 token 必须有 flag；用户改完可重渲染。

### 5.3 音频
- 旋律 F1：hum/whistle/solo ≥0.85；polyphonic 不设 F1 门槛但必须标记。
- 八度错误率 ≤5%；时值误差 ≤0.5 拍 ≥80%；tempo ±10%。
- 负例：noise/silence 必须 `ERR_NO_NOTES`。

### 5.4 简谱
- 每小节 Σbeats == 拍号：100%（弱起除外）。
- 时值反算（下加线/增时线/附点 → beats）：100%。
- 文本↔IR 往返：可表示范围内 100%。
- 三连音/延音线/休止/弱起：fixtures f01–f12 全过。
- 视觉：无 NaN、无重叠（最小间距）、行末误差 <0.5px、CJK 无豆腐。

### 5.5 转换/导出
- C 半音阶基准：音高 100%（八度折叠有记录）。
- 十孔/复音：所有 tab 可反查；所有改音/弯音有 review；未确认不可导出。
- 导出回读：MIDI 100%；PNG/PDF/SVG 结构有效 100%。
- 结果计数：I2/I8 100%。

### 5.6 发布门（G1–G9）

| 门 | 对应 | 退出标准 |
|---|---|---|
| G1 | M1 | 8 MIDI + MusicXML fixtures 解析真值 100%；小节和 100%；旋律选择测试过 |
| G2 | M2 | 5 文本 + 长文本往返；legacy/v2/简谱 marks；fidelity 断言 |
| G3 | M3 | f01–f12；golden SVG；PNG 300dpi/PDF/CJK；主接口出简谱 |
| G4 | M4 | API v2 契约；错误码；jobs mock 状态机/取消/超时；无阻塞 async |
| G5 | M5 | 三页可点通；抽屉；校正器；导出；移动端；无 console error |
| G6 | M6 | 搜索/转换 20 首；B 级 403；许可；离线；磁盘 <12GB |
| G7 | M7 | 5 图 + 1 负；P/R/小节阈值；PDF；校正；异步 |
| G8 | M8 | 6 音频 + 2 负；F1/八度/时值；复音标记；性能 |
| G9 | M9 | T1–T10 全过；性能/内存；部署/回滚；手工验收 |

**发布条件**：G1–G9 全绿；P0/P1 bug=0；P2 有清单与规避；回滚演练成功；文档更新。

---

## 6. 自动化组织

### 6.1 pytest markers
```ini
[pytest]
markers =
  unit: pure functions (fast)
  integration: API/db with fakes (fast)
  slow: real OMR/audio models (nightly)
  e2e: full-chain corpus (nightly/manual)
  perf: performance/memory
```
命令：
```bash
pytest -m "unit or integration"          # PR
pytest -m slow                           # nightly
pytest -m e2e                            # acceptance
pytest -m perf                           # M9
npm --prefix frontend run test           # Vitest
python scripts/e2e/run_full_chain.py --all --report artifacts/e2e/report.md
```

### 6.2 全链 harness 设计
`scripts/e2e/run_full_chain.py`：
- 读取 `tests/e2e/corpus/manifest.json`；
- 用 FastAPI `TestClient` 起应用（不单独起 uvicorn），可注入 fake 引擎；
- `--case` / `--all` / `--report` / `--keep-artifacts`；
- 每条用例执行 T1–T10 对应步骤，输出：
  - `artifacts/e2e/<run>/<case>/input.*`
  - `score.json`、`result_<target>.json`、`export.png/pdf/mid/svg/txt`
  - `metrics.json`（P/R/F1、小节、时值、性能）
  - `report.md`（人类可读 + 失败原因）
- 退出码：0 全过；1 有失败；2 环境缺失（引擎未装）。
- 真值对比函数独立实现（mido/Pillow/pypdf），不复用被测引擎的解析器。

### 6.3 CI 分层
| 触发 | 跑什么 | 时限 |
|---|---|---|
| PR | unit + integration + Vitest | ≤10 分钟 |
| nightly | slow（homr 1 页、简谱 1 张、音频 1 段）+ library 100 行 | ≤30 分钟 |
| release | e2e 全语料 + perf + 手工 | ≤120 分钟 |

### 6.4 mock 引擎
- `FakeOMR`：返回固定 MusicXML/简谱文本，用于 API/jobs/前端测试，不加载 torch。
- `FakeAudio`：返回固定 melody，用于 jobs/性能。
- `FakeHomr` 可配置 sleep/失败/超时/取消，测状态机。
- 真模型测试只在 `slow/e2e`，不阻塞 PR。

---

## 7. 手工验收（UI/视听）

### 7.1 三页
- 1440×900 与 390×844 各走一遍：无横向滚动（谱面除外）、按钮可点、无 console error。
- 曲库：搜索/筛选/详情/转换/去原站/拖回转换。
- 图片：上传/自动判定/PDF 选页/识别进度/校正/重渲染/转换。
- 音频：上传/进度/播放/改音/±12/转换/复音提示。
- 抽屉：旧 tab、v2 块、简谱文本、G 调十孔；fidelity 展示。
- 结果：链路 stepper、简谱、基准行、目标行、警告、复核、导出。

### 7.2 试听
- 真实采样 vs 合成兜底；tempo 与谱面一致；节拍器；高亮跟随；连音不重复触发；点击单音；移动端解锁 AudioContext。

### 7.3 导出
- PNG 打开清晰、A4 可打印、CJK 正常、无裁切。
- PDF 多页顺序、页脚、来源/许可。
- SVG 在浏览器打开正常。
- MIDI 在外部软件（MuseScore/DAW）能播，tempo/meter/key 正确。
- 文本复制回抽屉能往返。

### 7.4 失败体验
- 糊图/复音/超限/断网/引擎未装：页面给具体下一步，不白屏、不 500、不静默。

---

## 8. 测试数据许可与维护

- 只用 PD/CC/自录/自生成；每条 `meta.json` 记录 `license/source_url/generated_by`。
- 不提交版权流行曲/商业扫描件；B 级测试只用 URL 字符串，不下载。
- 图片做小：单页 300dpi 裁剪到版心，PNG/JPEG <500KB；音频 OGG 单声道 22.05k，30s <500KB；总语料 <100MB。
- 生成脚本可复现（透视/阴影/JPEG 参数固定 seed），放 `scripts/e2e/make_fixtures.py`。
- 语料更新必须同步 `ground_truth.json` 与 `manifest.json`；CI 校验 sha256。
- 若某素材许可存疑，立即下架并换 PD 替代。

---

## 9. 已知不可完全自动化的部分

- 简谱“好看”是视觉判断：用 golden SVG + 人工对比参考谱；自动只断言结构/间距/无重叠。
- 口琴音色主观：自动断言音频非静音/时长/音高，音色由人工试听。
- 手写简谱/复杂六线谱：不在 MVP 门槛；只做 best-effort/明确拒绝。
- 真实手机拍照千变万化：用固定 3 类模拟 + 人工补 2 张真拍；不承诺 100%。

---

## 10. 附录

### 10.1 全链报告 schema
```json
{
  "run_id": "2026-11-06T12:00:00+08:00",
  "commit": "...",
  "cases": [
    {"case_id": "midi_bach_minuet", "status": "passed",
     "metrics": {"note_exact": 1.0, "measure_ok": 1.0, "key_ok": true,
                 "export_midi_ok": true, "elapsed_ms": 420},
     "artifacts": ["artifacts/e2e/.../result_chromatic.json"]}
  ],
  "summary": {"total": 32, "passed": 32, "failed": 0, "skipped": 0}
}
```

### 10.2 用例命名
`<type>_<piece>_<variant>`：`midi_bach_minuet`、`img_staff_minuet_photo`、`aud_hum_ode`、`txt_v2_block`。
产物目录同名；报告按 case_id 排序。

### 10.3 与切片的关系
- M1 门跑 T1 的解析部分 + MusicXML fixtures；
- M2 跑 T5；
- M3 跑简谱 f01–f12 + T7 的 PNG/PDF；
- M4 跑 T6/T8 的 API/job 部分；
- M5 跑 L3 手工 + Vitest；
- M6 跑 T9；
- M7 跑 T2/T3；
- M8 跑 T4；
- M9 跑全量 T1–T10 + 性能 + 部署。
