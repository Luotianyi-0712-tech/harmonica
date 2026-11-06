# v2 共享契约（多智能体并行真相源）

> 版本：**v2.0**（M0 冻结）。任何跨切片接口变更先改本文件并 bump 版本，再改代码。
> 模块名/字段名以本文件为准；切片里的文件路径只是写作用域提示。
> 约定：JSON 一律 snake_case；时间单位统一为**四分音符 = 1.0 拍**；MIDI 音高为整数；id 为字符串。

---

## 1. 分层与依赖方向

```
parsing/* ──> model(Score/Note/Measure) ──> score.normalize ──> melody.pick
                                                   │
                                                   ├─> keys.detect
                                                   ├─> pipeline.convert_score ──> Result
                                                   │        │
                                                   │        ├─> textmarks (tab/jianpu text)
                                                   │        └─> jianpu (IR → layout → render)
                                                   │
library/* ──> parsing/*                            │
omr/* ──────> parsing/* (MusicXML) / jianputext     │
audio/* ────> model(Score) ─────────────────────────┘
backend/* ──> pipeline / library / omr / audio / jobs
frontend/* ─> backend HTTP only（不解析中文串）
```

**禁止反向依赖**：`model` 不 import `pipeline`；`jianpu` 不 import `backend`；`frontend` 不 import `engine`。

---

## 2. Score v2（`harp-score/v2`）

```json
{
  "schema": "harp-score/v2",
  "title": "Minuet in G",
  "composer": "J.S. Bach",
  "fifths": 1,
  "mode": "major",
  "meter": "3/4",
  "tempo": 120,
  "pickup_beats": 0.0,
  "measures": [
    {"number": 1, "start": 0.0, "beats": 3.0, "pickup": false,
     "barline": "single", "ending": 0}
  ],
  "voices": [
    {"name": "melody", "notes": [
      {"id": "n0", "midi": 67, "start": 0.0, "duration": 1.0,
       "measure": 1, "voice_index": 0,
       "tie_to_next": false, "tie_from_prev": false,
       "is_rest": false, "confidence": 1.0, "source_span": null,
       "tuplet": null}
    ]}
  ],
  "rests": [],
  "source": {"kind": "midi", "name": "minuet.mid", "url": null, "license": null},
  "warnings": []
}
```

规则：
- `measures` 必须覆盖全曲；`Σ measures[i].beats == max(note.start+note.duration)`（弱起首小节例外，`pickup=true`）。
- `Note.id` 稳定且唯一；同一 Score 的多次渲染 id 不变。
- `Note.measure` 必须对应 `measures[].number`；休止可以是 `is_rest=true` 的事件，也可以由空隙推导，但规范化后必须显式。
- `fifths` 用 MusicXML 的 fifths（-7..+7）；`mode` 为 `major|minor`；小调内部保留 minor。
- `tempo` 为 BPM；MIDI tempo map 只取首值，变化写 warning（P1 支持 map）。
- `source` 仅元数据，不参与转换；导出署名用。
- 旧字段（`midi/start/duration/measure`）保持同义；新增字段都有默认值。

### 2.1 规范化（`score.normalize`）
输入任意 Score，输出满足：
1. 补 `measures`（按拍号 + 首音/弱起）；2. 补全休止（含整小节休止）；3. 稳定 id；4. 清理重叠同音（保留最高/最长，记 decomposition）；5. 可选量化（1/16 或三连音网格）；6. 拍号/调号校验；7. 调性检测（无 fifths 时）。

### 2.2 旋律选择（`melody.pick`）
- 默认按（轨道名关键词、独立起音数、重叠率、平均音高）打分；不选和弦最多的伴奏声部。
- 同 onset 和弦折叠为最高音（或用户指定根音/三音）；记录 `decomposition`。
- 返回 `(melody_notes, chosen_voice_index, decompositions)`；简谱/指法/试听/MIDI 全用这一份。

---

## 3. Textmarks v2（文本互转）

### 3.1 头（可选）
```
#harp v2 key=C mode=major meter=4/4 tempo=90 harp=chromatic harpkey=C pos=1 bend=L2 ob=0
```
- `harp` ∈ `chromatic|diatonic|tremolo`；`mode` ∈ `major|minor`（缺省 major）；`harpkey` 为琴调；`pos` 为把位；`bend` ∈ `L1|L2|L3`；`ob` 0/1。
- 旧文本没有头 → 默认 C/4/4/90/半音阶，并写 `fidelity.lost: ["缺少调号/拍号/速度，使用默认值"]`；minor 无 `mode` 时按 major 处理并 warning。

### 3.2 token
```
token := pitch marks? id?
pitch := tab | note_name | jianpu_digit | "0"
marks := ( "-" | "～" | "_" | "·" | "^" | "*" number )*
id    := "@" [A-Za-z0-9_-]+
```
- `-`：每加一个 +1 拍（旧 `～` 同义）；`_`：每加一个减半；`·`：附点 ×1.5；`^`：连到下一音（tie）；`*N`：显式 N 拍（可小数）；`@id`：事件 id。
- 时值计算：`base=1`；先按 `_` 次数除 2；`·` 乘 1.5；再按 `-`/`～` 加 1/个；`*N` 直接覆盖。示例：`5_`=0.5，`5__`=0.25，`5·`=1.5，`5_·`=0.75，`5-`=2，`5--`=3，`5---`=4，`5*1.25`=1.25。
- `|` 分小节；`||` 终止；`|:`/`:|` 反复；`0` 休止（可带 marks）。
- 双行块：`数字谱：...` 行与 `口琴指法（...）：...` 行；按 token 列对齐；数字谱行给时值/小节，指法行给音高；`0` 表示该列休止。
- 只有指法行：每音默认 1 拍，`fidelity.rhythm_exact=false`。

### 3.3 解析/格式化
- 解析器必须拒绝未知 token 并给 token 位置；不得静默跳过。
- 格式化输出 canonical v2 头 + 双行；旧格式仍可读。
- `parse(text, fmt=auto) -> Score`；`format(score, target) -> str`；`roundtrip` 断言。

---

## 4. Result v2（`harp-tab/v2`）

```json
{
  "schema": "harp-tab/v2",
  "result_id": "sha256:...",
  "input": {"kind": "midi", "name": "minuet.mid", "url": null, "license": null},
  "score": { "...": "Score v2" },
  "melody": [
    {"index": 0, "event_id": "n0", "midi": 67, "start": 0.0, "duration": 1.0,
     "measure": 1, "tie": false, "confidence": 1.0}
  ],
  "target": {"backend": "chromatic", "harp_key": "C", "position": 1,
              "bend_level": "L2", "overblow": false, "transpose_semitones": 0,
              "harp_note": "基准琴：12 孔 C 调半音阶"},
  "events": [
    {"index": 0, "event_id": "n0", "kind": "note", "midi": 67,
     "degree": "5", "acc": "", "oct": 0, "beats": 1.0,
     "underlines": 0, "dashes": 0, "dots": 0, "tie": false,
     "tab": "6↑", "baseline_tab": "6↑",
     "flags": [], "review_id": null}
  ],
  "layers": {
    "jianpu": {"ir": {}, "layout": {}, "pages": [{}, {}], "svg": "<svg…>"},
    "tab_text": "…",
    "number_text": "…",
    "baseline_tab": ["6↑", "6↑", "7↓"]
  },
  "fidelity": {
    "pitch_exact": true, "rhythm_exact": true, "key_preserved": true,
    "lost": [], "octave_shifts": 0, "substitutions": 0, "bends": 0,
    "measures_checked": 32, "measures_ok": 32
  },
  "warnings": [],
  "suggestions": [],
  "reviews": []
}
```

- `events` 与 `melody` 一一对应（不含休止时）；含休止时 `events` 多出 `kind:"rest"`，`melody` 不含 rest。
- `events[].tab` 是目标琴；`baseline_tab` 是 C 半音阶基准行；`tab` 可为 `null`（未解决音），此时 `flags:["unresolved"]` 且必须有 review。
- `layers.jianpu.layout` 见 §5；`svg` 是同一 layout 的渲染，供无 JS 预览/下载。
- 旧字段别名保留一版：`tabs/readable_tabs/positions/number_tokens/bends/substitutions/decompositions/key_label/harp_note/backend/voice_count/tonic_pc`。
- `result_id` 由输入 + 规范化 options + 引擎版本计算；同 id 可直接返回缓存。

---

## 5. Jianpu Layout v1（`harp-jianpu-layout/v1`）

坐标单位：**页面 px，300dpi，A4 = 2480×3508**；前端用 `viewBox="0 0 2480 3508"` 缩放。

```json
{
  "schema": "harp-jianpu-layout/v1",
  "page": {"width": 2480, "height": 3508, "dpi": 300,
            "margin": [236, 212, 236, 212]},
  "meta": {"title": "", "composer": "", "key_label": "1=C",
            "meter": "4/4", "tempo": 90, "page": 1, "pages": 1},
  "items": [
    {"type": "text", "x": 300, "y": 400, "text": "1", "size": 54,
     "class": "digit", "event_index": 0},
    {"type": "dot", "cx": 312, "cy": 372, "r": 5, "class": "octave"},
    {"type": "line", "x1": 300, "y1": 430, "x2": 354, "y2": 430,
     "class": "beam", "width": 3},
    {"type": "arc", "x1": 300, "y1": 340, "x2": 420, "y2": 340,
     "cx": 360, "cy": 300, "class": "tie"},
    {"type": "barline", "x": 700, "y1": 300, "y2": 460,
     "style": "single"},
    {"type": "tuplet", "x": 300, "y": 320, "text": "3", "width": 60}
  ],
  "hitboxes": [{"event_index": 0, "x": 290, "y": 350, "w": 60, "h": 80}]
}
```

规则：
- `items` 按绘制顺序；后端与前端都按同一坐标绘制，不做二次布局。
- `event_index` 对应 Result.events；`hitboxes` 用于点击/播放高亮。
- `class` 取值：`digit/acc/octave/dot/dash/beam/barline/tie/tuplet/header/meta/footer/lyric`。
- 文本类必须给 `size`；线类给 `width`；弧线给三个点/bbox。
- 字体：`class` 映射到 CSS；服务端 PNG/PDF 用 Noto Sans CJK + DejaVu Sans 数字；前端用同族 fallback。
- 布局必须无 NaN、无负宽高；行末误差 <0.5px。

---

## 6. Job API（`harp-job/v1`）

```
POST /api/jobs/omr      multipart: file, notation=auto|staff|jianpu, page=1,
                        engine=auto|homr|jianpu|audiveris,
                        source_instrument=auto|piano|guitar|harmonica,
                        capo=0, octave_mode=written|sounding
POST /api/jobs/audio    multipart: file, mode=mono, bpm=null,
                        grid=1/16|1/8|1/4|triplet, max_seconds=60
→ 202 {"job_id": "...", "status": "queued", "kind": "omr|audio"}
```

```
GET /api/jobs/{id}
→ {
  "schema": "harp-job/v1",
  "job_id": "...", "kind": "omr|audio",
  "status": "queued|running|succeeded|failed|cancelled",
  "stage": "preprocess|classify|recognize|normalize|render|decode|transcribe|quantize|key|score",
  "progress": 0.0,
  "message": "...",
  "partial": false,
  "result": { "...": "Result v2" },
  "error": {"code": "ERR_OMR", "message": "...", "detail": "...", "retryable": false},
  "created_at": "...", "expires_at": "..."
}
```

```
POST /api/jobs/{id}/cancel → {"cancelled": true}
```

规则：
- 状态机：`queued → running → succeeded|failed|cancelled`；终态不可变。
- `progress` 0..1；阶段变化必须更新 `stage/message`。
- TTL 1h；过期 `410/ERR_JOB_NOT_FOUND`；服务重启后 job 丢失 → 前端提示重试。
- 全局并发=1（OMR/音频互斥）；超出队列返回 `429 ERR_JOB_BUSY`。
- `partial=true` 表示识别出部分结果（如 MusicXML 成功但简谱失败）；`result` 仍可下载/修正。
- 取消协作式：引擎适配器定期检查 `cancel_event`；不保证立即杀死子进程，但必须停止后续阶段。

---

## 7. Library（`harp-library/v1`）

### 7.1 DB
```sql
CREATE TABLE pieces (
  id TEXT PRIMARY KEY, provider TEXT NOT NULL, tier TEXT NOT NULL,
  title TEXT NOT NULL, title_pinyin TEXT, composer TEXT, genre TEXT,
  key TEXT, meter TEXT, duration REAL, difficulty TEXT, instruments TEXT,
  license TEXT, license_url TEXT, source_url TEXT,
  has_midi INTEGER, has_mxl INTEGER, popularity REAL DEFAULT 0,
  fetched_at TEXT, midi_sha1 TEXT, midi_size INTEGER
);
CREATE TABLE files (
  piece_id TEXT NOT NULL, format TEXT NOT NULL, data BLOB,
  sha1 TEXT, size INTEGER, PRIMARY KEY (piece_id, format)
);
CREATE VIRTUAL TABLE pieces_fts USING fts5(
  title, composer, genre, content='pieces', content_rowid='rowid'
);
CREATE TABLE external_links (
  id TEXT PRIMARY KEY, title TEXT, composer TEXT, source TEXT,
  page_url TEXT, file_url TEXT, license_note TEXT, query_url TEXT,
  tier TEXT DEFAULT 'B'
);
CREATE TABLE library_meta (key TEXT PRIMARY KEY, value TEXT);
```

### 7.2 API
```
GET /api/library/providers
GET /api/library/search?q=&provider=&tier=&genre=&key=&page=1&page_size=20
GET /api/library/pieces/{id}
GET /api/library/pieces/{id}/file          # 仅 A 级；B 级 403
POST /api/library/pieces/{id}/convert      # body: options
GET /api/library/attribution               # 许可/来源/统计
```

搜索响应：
```json
{
  "schema": "harp-library/v1",
  "query": "minuet",
  "total": 42, "page": 1, "page_size": 20,
  "results": [
    {"id": "pdmx:...", "tier": "A", "provider": "pdmx",
     "title": "Minuet in G", "composer": "Bach", "genre": "classical",
     "key": "G", "meter": "3/4", "license": "CC BY 4.0",
     "convertible": true, "has_midi": true,
     "download_url": "/api/library/pieces/pdmx:.../file",
     "page_url": null}
  ]
}
```
B 级结果：
```json
{"id": "ext:musescore:...", "tier": "B", "provider": "musescore",
 "title": "...", "composer": "...", "convertible": false,
 "page_url": "https://musescore.com/...", "file_url": null,
 "license_note": "原站许可/登录要求", "search_url": "https://musescore.com/sheetmusic?text=..."}
```
规则：
- B 级永不返回本站 `download_url`；不服务端抓取；只允许浏览器打开。
- C 级不存在；用户本地文件走 `/api/import`。
- 转换结果带 `input.source`（provider/license/url），导出页脚必须显示。
- 空查询返回热门/随包；离线时只返回 bundled/cached，B 级置灰。
- 搜索排序：FTS5 bm25 + popularity；同分按 title。

---

## 8. 错误契约

```json
{"code": "ERR_OMR", "message": "没找到五线谱", "detail": "...",
 "retryable": false, "stage": "classify", "request_id": "..."}
```

| code | HTTP | 场景 |
|---|---|---|
| `ERR_FORMAT` | 400 | 文件/文本格式不支持 |
| `ERR_VALIDATION` | 400 | 参数缺失/越界 |
| `ERR_NO_VOICES` | 422 | 解析后没有音符 |
| `ERR_TOO_LARGE` | 413 | 文件/音频超限 |
| `ERR_MEDIA` | 415 | 媒体类型不支持 |
| `ERR_OMR` | 422 | 识别失败（无可编辑结果） |
| `ERR_OMR_DISABLED` | 503 | 引擎未安装 |
| `ERR_OMR_TIMEOUT` | 504 | 识别超时 |
| `ERR_AUDIO_FORMAT` | 415 | 音频格式/解码失败 |
| `ERR_AUDIO_DECODE` | 422 | 解码后无音轨 |
| `ERR_NO_NOTES` | 422 | 音频/图片无音符 |
| `ERR_JOB_NOT_FOUND` | 404/410 | job 不存在/过期 |
| `ERR_JOB_BUSY` | 429 | 重活队列满 |
| `ERR_JOB_TIMEOUT` | 504 | job 超时 |
| `ERR_LIBRARY_NOT_FOUND` | 404 | 曲目不存在 |
| `ERR_LIBRARY_TIER` | 403 | B 级不允许站内下载 |
| `ERR_EXPORT` | 500 | 导出失败 |
| `ERR_RATE_LIMIT` | 429 | 限流 |
| `ERR_INTERNAL` | 500 | 兜底 |

- 所有错误必须有 `message`（给人看）和 `detail`（给开发者/日志）；OCR/音频错误必须给下一步。
- 旧接口的 `{"code","message","detail"}` 继续兼容；新增字段可忽略。

---

## 9. 保真（Fidelity）

```json
{"pitch_exact": true, "rhythm_exact": true, "key_preserved": true,
 "lost": [], "octave_shifts": 0, "substitutions": 0, "bends": 0,
 "measures_checked": 32, "measures_ok": 32}
```

定义：
- `pitch_exact`：源 melody 的每个音高 == 目标基准 melody 的音高（转调按显式 offset 比较；八度折叠记 `octave_shifts`，仍算 pitch class exact）。
- `rhythm_exact`：每个音的 start/duration 误差 ≤1e-6；文本输入缺时值时 false。
- `key_preserved`：输出调号/主音 == 输入（除非显式转调，此时按转调后比较）。
- `lost[]`：人话，如 `"缺少调号/拍号，使用默认值"`、`"tab 输入每音 1 拍"`、`"复音输入已折叠为单旋律"`。
- 导出前 UI 必须展示 `lost` 和未解决音；不得静默。

---

## 10. 不变式（测试必须覆盖）

- **I1** 每小节 `Σ event.beats == measures[].beats`（弱起首/末例外），误差 ≤1e-6。
- **I2** `len(events 中 note) == len(melody)`；rest 不进 melody。
- **I3** 每个 `baseline_tab` 能反查回同一 MIDI（C4–C7 内；八度折叠有记录）。
- **I4** 每个目标 `tab` 能反查回 `events[].midi`（十孔 L1/L2/L3、复音按琴调；未解决为 null + review）。
- **I5** 文本 ↔ Score ↔ 文本：可表示时值范围内 events 全等；否则 `fidelity.lost` 明确。
- **I6** 导出 MIDI 再解析：音高/时值序列 == melody（连音合并后）；导出 PNG/PDF 可打开且尺寸/页数正确。
- **I7** 每个 `substitution`/`bend`/`octave_shift`/`low_confidence` 都有 review 项，且未确认前不能导出（现有 ADR-0003）。
- **I8** 简谱事件数 == 指法数 == melody 数（rest 除外）。

---

## 11. 契约冻结与 owner

| 契约 | owner | 说明 |
|---|---|---|
| `engine/model.py`（Score/Note/Measure） | M1 | 其他切片只读；变更需 M1 owner + Lead 同意 |
| `contracts.md` §3 Textmarks | M2 | M0 先冻结语法；M2 只能加兼容字段 |
| `contracts.md` §5 Layout | M3 | M0 冻结字段；M3 实现 |
| `contracts.md` §4 Result / §6 Job / §8 Error | M4 | M4 冻结；M5/M6/M7/M8 按此 mock |
| `contracts.md` §7 Library | M6 | M4 只定路由形状；M6 定 schema |
| `frontend/src/api.js` | M5 | 唯一 HTTP 客户端；其他切片不改 |
| `backend/main.py` | M4 | 只做路由装配；业务在 routers/services |

版本规则：
- 破坏性变更：主版本 +1（v2 → v3），旧字段保留一版。
- 兼容新增：次版本 +0.1，更新本文件并在切片 PR 描述里写 diff。
- 任何 agent 不得私自改共享文件；需要时先发消息给 owner/Lead。
