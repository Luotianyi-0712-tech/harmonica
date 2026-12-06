# aidn.jp 原项目、哈基米三槽位与 1/2 音频扩展研究

> 研究日期：2026-08-15
> 研究对象：`https://aidn.jp/contents/`、其官方内容 `Mikutap`，以及与用户所说“哈基米相当于三声”直接相关的 `MarkCup-Official/Dagou-Tap-New` 发布包和仓库。
> 证据规则：页面行为、代码、资源字节和接口只引用拥有该事实的一手来源；本地 `ffprobe`/脚本输出是对一手资源的可复现测量，不冒充作者元数据；推断和建议显式标记。
> 仓库路径选择：本仓库已有根目录 `*-research.md`（如 `dagou-tap-research.md`、`harmonica-tab-conversion-research.md`），没有 `docs/research/`、`research/` 或 `notes/` 目录，因此本报告按既有约定写入根目录 `aidn-voices-and-tuning-research.md`，没有创建其他目录或修改应用代码。

## 执行摘要

- **aidn `/contents/` 不是一个单独的音频应用，而是 Daniwell 官方内容索引。** 官方索引 JSON 当前分为 `WEB`、`MV`、`OTHERS`，`WEB` 中的 `Mikutap` 链接到 `../mikutap/`；当前索引中没有 `Dagou`、`Hajimi` 或“哈基米”条目。【事实：S1、S2】
- **aidn 原项目能确认到的可运行对象是 Mikutap。** 它是一个静态网页包：HTML 加载 jQuery、PixiJS、GSAP、Daniwell 公共脚本和 `mikutap.js`；点击 `START` 后读取两个静态 JSON，JSON 中直接内嵌 base64 音频。【事实：S4、S5、S6、S7、S8】
- **Mikutap 的音高不是运行时实时变调。** 当前官方脚本把 32 个输入格映射到 32 个预制音频样本；`R.play` 传入的样本级数值是音量，代码没有为主音效设置 `playbackRate`/`detune`。因此每个样本的实际音高、音色和语音轮廓都来自资源本身；官方资源没有公开样本到音名的表。【事实：S5、S6、S8；证据缺口：S6】
- **“哈基米相当于三声”不能解释成普通话第三声。** 在 Dagou-Tap 作者仓库中，`hajimi` 是三个语义槽位 `da/gou/jiao` 到 `ha/ji/mi` 的映射；每个实际样本有四个固定目标音。源码没有普通话声调字段、声调识别或“三声”参数。因此可以确认“哈基米音效有三个样本/三个语义槽位”，不能确认“它按语言学第三声设计”。【事实：S14、S15、S18、S20】
- **Dagou-Tap 的三个主音效槽不是三个和弦声部。** 背景和声由代码显式合成的 `C-G-Am-F` 四小节循环承担；主音效是单个 `AudioBufferSourceNode` 的短样本，多个触发可以重叠后进入同一音效总线和动态压缩器。【事实：S14、S15】
- **对现有 Dagou-Tap，MVP 应保持十二平均律和固定目标音。** 代码已用 MIDI 与 `2^((targetMidi-sourceMidi)/12)` 计算变速，背景频率也按常规十二平均律数值写入。纯律若要正确，必须让同一个按键随当前和弦改变音高，这会破坏当前“同一按键始终同一倍率”的行为，属于重设计而不是加资源。【事实：S14、S18、S20；建议】
- **只有 1/2 个音频样本可以直接追加，但不能只复制文件。** 当前加载、打包、音高锚点、响度增益、延音区域、UI、网格和验证脚本都假设三槽位/九个运行时样本。最小兼容方案是保留三格 UI 并显式做重复映射；长期方案是把“音效集合”和“语义槽位数量”数据驱动化。【事实：S14、S15、S16、S19、S20、S21、S22；建议】

## 1. 项目身份与来源链

### 1.1 aidn 官方索引

**观察到的事实：**

- `https://aidn.jp/contents/` 的 HTML 标题是 `AIDN | CONTENTS`，元描述写明这是 `daniwell official website`，用于发布自作音乐、内容和应用；页面菜单包含 `SOUND`、`ABOUT`、`DISCOGRAPHY`。【S1】
- 页面主体只有空的 `<div id="contents"></div>`，脚本加载 `../shared/main/js/contents.js?7`；`body` 带 `data-cache="1" data-ver="18"`。这说明目录卡片由脚本运行时生成，而不是直接写在 HTML 中。【S1】
- 官方 `contents.js` 的 `initialize()` 把 JSON 地址组成为 `../shared/main/data/contents.json`，读取 `body[data-ver]` 后实际访问 `contents.json?18`；`_loadComplete()` 逐项构造分类对象。该脚本还按滚动位置懒加载目录图片。【S3】
- 官方 `contents.json?v=18` 的顶层 `datas` 当前包含 `WEB`、`MV`、`OTHERS` 三类；`WEB` 列表中的一项是 `{img:"mikutap.gif", title:"Mikutap", url:"../mikutap/", pick:3}`。【S2】
- 对当前 `contents.json?v=18` 的所有字符串做大小写不敏感搜索，命中只有 `mikutap.gif`、`Mikutap` 和 `../mikutap/`；没有 `Dagou`、`Hajimi`、`hajimi` 或“哈基米”。这是对当前数据快照的观察，不是对未来站点版本的保证。【S2】

**推断：**

- `aidn.jp/contents/` 的“原项目”若按官方站点可追溯性理解，应先落到 `Mikutap`，而不是把独立的 Dagou-Tap 当成 aidn 的官方子项目。Dagou-Tap 仓库文件头写的是“仿 Mikutap”，而官方 aidn 索引只证明 Mikutap 存在；没有发现 aidn 页面对 Dagou-Tap 的授权、合作或代码继承声明。【推断依据：S2、S14】

### 1.2 官方 Mikutap 页面

**页面事实：**

- 官方 Mikutap HTML 的元描述是“通过点击/触摸，配合运动图形来演奏声音的初音未来版本”；页面标题为 `Mikutap`，入口包含 `START`、`ABOUT`、`CLICK & DRAG or PRESS ANY KEY!`、`FEEDBACK: ON` 和 `BACKTRACK: ON`。【S4】
- `ABOUT` 页面片段明确写出 `Voiced by Hatsune Miku`、`Created by daniwell`，并注明灵感来源是 `Patatap`。这能证明 Mikutap 的官方内容身份和声源署名，但不能证明每个数字音频样本对应哪个音名。【S4】
- HTML 依赖 jQuery `2.2.4`、PixiJS `3.0.11`、GSAP `1.19.1`、`../shared/js/common.js?2` 和 `js/mikutap.js`；没有 package manager 配置、构建脚本或后端 API 声明。【S4】
- Mikutap 的浏览器支持判断由官方公共脚本中的 `aidn.util.webaudio` 完成，要求存在 `AudioContext` 或 `webkitAudioContext`，并排除少数设备标识；不满足时页面显示“不支持”。【S8、S4】

### 1.3 官方源码仓库边界

- Daniwell 官方 GitHub 账号页面显示两个公开仓库：`daniwell.github.io` 和 `aidn`；账号主页链接回 `https://aidn.jp/`。【S10】
- 官方 `daniwell/aidn` 仓库当前展示的是 `as2/src/...`、`as3/src` 等 ActionScript 源码目录；其仓库树没有当前 Mikutap 页面所需的 `mikutap/index.html`、`mikutap.js` 或 `data/main/main.json`。【S11】
- 当前 Mikutap HTML 本身没有 GitHub 链接；`ABOUT` 只链接 Daniwell、Twitter 和 Patatap。【S4】

**结论：** 当前能核验的“原始一手实现”是 aidn 线上发布包本身。没有足够证据把 `daniwell/aidn` 说成当前 Mikutap 的源码仓库，也没有足够证据把非官方提取仓库说成 Daniwell 官方仓库。

### 1.4 页面、资源和接口真实结构

| 层 | 实际路径/对象 | 作用 | 证据 |
|---|---|---|---|
| 官方索引页面 | `https://aidn.jp/contents/` | 显示内容卡片并链接到 `../mikutap/` | [S1](https://aidn.jp/contents/)、[S2](https://aidn.jp/shared/main/data/contents.json?v=18) |
| 索引数据 | `../shared/main/data/contents.json?18` | 分类、标题、缩略图名、链接 | [S2](https://aidn.jp/shared/main/data/contents.json?v=18) |
| 索引加载器 | `../shared/main/js/contents.js?7` | AJAX 读取 JSON、生成 DOM、懒加载图片 | [S3](https://aidn.jp/shared/main/js/contents.js?7) |
| Mikutap 页面 | `https://aidn.jp/mikutap/` | 启动页、说明、互动舞台 | [S4](https://aidn.jp/mikutap/) |
| Mikutap 运行代码 | `/mikutap/js/mikutap.js` | 输入、网格、音频调度、视觉效果 | [S5](https://aidn.jp/mikutap/js/mikutap.js) |
| 公共运行库 | `/shared/js/common.js?2` | `aidn.WebAudio`、设备检测、时间和输入工具 | [S8](https://aidn.jp/shared/js/common.js?2) |
| 主音效资源包 | `/mikutap/data/main/main.json` | 32 个 `data:audio/mp3;base64,...` 值 | [S6](https://aidn.jp/mikutap/data/main/main.json) |
| 背景音轨资源包 | `/mikutap/data/track/track.json` | 11 个 `data:audio/mp3;base64,...` 值 | [S7](https://aidn.jp/mikutap/data/track/track.json) |

**接口判断：** 这里的“接口”是浏览器对静态 HTML、JS 和 JSON 的 GET 请求；没有观察到业务后端、REST API、数据库查询或音频上传接口。`main.json` 和 `track.json` 是静态资源索引兼资源容器，不是返回音高或和弦的 API。【事实：S4、S5、S6、S7】

## 2. 如何启动和使用原项目

### 2.1 在线使用

1. 打开 `https://aidn.jp/contents/`。
2. 点击 `Mikutap` 卡片进入 `https://aidn.jp/mikutap/`。
3. 点击页面的 `START`，触发浏览器音频解锁并等待两个资源包加载。
4. 在舞台上点击、拖动或按键；`FEEDBACK` 控制格子反馈，`BACKTRACK` 控制背景音轨。【事实：S1、S2、S4、S5】

### 2.2 Mikutap 的启动顺序

官方 `mikutap.js` 的可定位运行路径如下：

```text
START click
  -> new aidn.WebAudio().load("")              // 解锁/建立 AudioContext
  -> C.init(...)                                // load data/track/track.json
  -> R.init(...)                                // load data/main/main.json
  -> i()                                        // 隐藏 loading，启动网格和背景调度
```

- 内部对象 `C` 的 `init()` 构造 `0.mp3` 到 `10.mp3` 的 11 个键，然后调用 `WebAudioManager.load("data/track/track.json", ...)`。【S5：`C.init`、`C.length=11`、`data/track/track.json`】
- 内部对象 `R` 的 `init()` 构造 `0.mp3` 到 `31.mp3` 的 32 个键，然后调用 `WebAudioManager.load("data/main/main.json", ...)`。【S5：`R.init`、`R.length=32`、`data/main/main.json`】
- `WebAudioManager.load()` 先读 JSON，再为每个 data URI 建立 `aidn.WebAudio` 并调用 `decodeAudioData`；加载完成后才进入交互态。【S5、S8】

### 2.3 本地复现边界

- 官方线上包没有公开的 Mikutap package/build 配置，不能从 `daniwell/aidn` 直接执行“官方源码构建”。可本地复现的是静态网页包：把官方文件或明确标注为非官方提取版放在目录中，然后用 HTTP 静态服务器提供，而不是直接把页面当成有后端的应用启动。【事实：S4、S10、S11；建议】
- GitHub `HFIProgramming/mikutap` 的 README 自称“从 `https://aidn.jp/mikutap` 提取的独立版本”，并明确要求保留原作者信息；它适合本地复现和查看目录，但不是 Daniwell 的一手仓库，不能用来证明官方实现以外的事实。【非一手复现辅助：S27】

## 3. “哈基米相当于三声”到底对应什么

### 3.1 先把 Mikutap 和 Dagou-Tap 分开

| 问题 | aidn 官方 Mikutap | Dagou-Tap 作者仓库 |
|---|---|---|
| 是否出现“哈基米” | 没有；官方页面写的是 Hatsune Miku | 有；`hajimi` 是音效集合 ID，UI 标签为“哈基米” |
| 主音效索引 | 数字 `0` 到 `31`，共 32 个预制样本 | 语义槽位 `da/gou/jiao` 映射到三个实际样本 |
| 每个槽位目标音 | 没有公开目标音表，代码不做运行时变调 | 每个实际样本有四个 `BARK_TARGET_MIDI` 目标 |
| 背景和声 | 11 个预制背景音轨按模式播放，代码没有和弦名称 | `CHORDS` 明确写出 C、G、Am、F 及频率 |
| “三声”可证实的含义 | 不可证实 | 三个样本/三个语义槽位可证实；普通话第三声不可证实 |

证据链是：官方 aidn 索引只链接到 Mikutap；Dagou-Tap 的作者仓库文件头明确写“仿 Mikutap”，且仓库自己的 UI 和音频代码才出现 `hajimi`。因此不能把 Dagou-Tap 的哈基米数据反投射成 aidn 官方 Mikutap 的内部机制。【S2、S4、S14、S15】

### 3.2 Dagou-Tap 的“哈基米”实际结构

**观察到的事实：**

- `SFX_SAMPLE_SETS` 明确声明：

  ```js
  dagou:   { da: 'da', gou: 'gou', jiao: 'jiao' }
  hajimi:  { da: 'ha', gou: 'ji', jiao: 'mi' }
  dingdong: { da: 'dingdongji_ding', gou: 'dingdongji_dong', jiao: 'dingdongji_ji' }
  ```

  这是一层“语义槽位到实际样本名”的路由，不是普通话声调解析器。【S14 `SFX_SAMPLE_SETS`、S14 `resolveSfxSample`】
- 普通横屏网格由 `rowMap = [{n:'da',s:'大'}, {n:'gou',s:'狗'}, {n:'jiao',s:'叫'}]` 生成；竖屏由同样三个 `colMap` 生成。非钢琴模式是三行或三列，每个语义槽有四个 `pitchTier`。【S14 `buildGrid`】
- `BARK_SOURCE_MIDI` 为 `ha`、`ji`、`mi` 分别保存 `72.6652936920031`、`67.55506219280217`、`65.47641325112846` 的源音高锚点；这些数字来自项目分析器结果，不是音频文件自身的 ID3 音高元数据。【S14 `BARK_SOURCE_MIDI`、S20 `analyze_pitch.py`】
- `BARK_TARGET_MIDI` 为哈基米三样本分别设置四档：

  | 语义槽位 | 实际样本 | 四档目标 MIDI | 音名 |
  |---|---|---|---|
  | `da` | `ha` | `81, 79, 76, 72` | A5, G5, E5, C5 |
  | `gou` | `ji` | `74, 72, 69, 67` | D5, C5, A4, G4 |
  | `jiao` | `mi` | `72, 69, 67, 64` | C5, A4, G4, E4 |

  【S14 `BARK_TARGET_MIDI`；S18 第 9 节】
- 项目自己的工具文档把这组三样本描述成 3 个音频，使用 4 个固定音高档；它没有把 `da/gou/jiao` 标作声部，也没有声调数字字段。【S18 第 3、9 节；S20 `SFX_SAMPLE_SETS`】
- UI 当前列出三个音效集合：大狗叫、叮咚鸡、哈基米；哈基米卡片的 `data-sfx="hajimi"` 与无障碍标签都在 HTML 中明写。【S15 第 1426-1448 行】

### 3.3 “三声”的可证实/不可证实解释

| 解释 | 结论 | 原因 |
|---|---|---|
| 三个可触发的语义样本/槽位 | **已证实** | `da/gou/jiao` 三行，`hajimi` 路由到 `ha/ji/mi` |
| 普通话第三声 | **未证实，且当前源码不支持该说法** | 没有 tone 字段、拼音声调数字、F0 语调识别或三声曲线算法 |
| 三个同时存在的和弦声部 | **未证实** | 三个槽位是触发源；和弦由独立 `CHORDS` 背景合成，非三个主声部 |
| 三个音高档位 | **不正确** | 当前每个样本是四档固定目标，不是三档 |

**建议的术语：** 在项目文档中把它写成“哈基米音效的三槽位/三样本集合”，不要写“相当于普通话三声”或“哈基米三声部”。这既符合代码，又避免把音频数量、语言声调和和声声部混为一谈。【建议，依据 S14、S15、S18】

### 3.4 当前和弦和混音机制

- `CHORDS` 是四个背景小节：C 的 `[261.63,329.63,392.00,523.25]`、G 的 `[196.00,246.94,293.66,392.00]`、Am 的 `[220.00,261.63,329.63,440.00]`、F 的 `[174.61,220.00,261.63,349.23]`，另有对应低音频率。【S14 `CHORDS`】
- `scheduleStep()` 每 16 分位置调度鼓、帽镲、反拍和弦刺、低音；四小节共 64 个 16 分步，BPM 为 128。用户输入则由 `quantize()` 吸附到下一个八分音符，默认 `rhythmSnap=true`。【S14 第 12-27、1899-1931 行】
- `stab()` 使用多个锯齿波振荡器，每个和弦频率再叠加 `-6` 和 `+5` cents 的轻微 detune，经过低通滤波器和 0.28 秒包络；`bass()` 使用方波并低通到 300 Hz；鼓组使用正弦振荡器和噪声滤波。【S14 `stab`、`bass`、`kick`、`snare`、`hat`】
- 主音效通路是 `sfxBus -> master -> DynamicsCompressorNode -> destination`；背景是 `bgmBus -> master`。master 默认增益为 `0.85`，压缩器参数为 threshold `-14`、knee `24`、ratio `5`、attack `0.004`、release `0.18`。【S14 `initAudio`】
- `playPressVoice()` 对无延音样本创建一次性的 `AudioBufferSourceNode`，设置该次播放的 `playbackRate` 和 `GainNode`；启用延音的样本才会构造循环纹理。多个触发源可以同时存在并在总线处混音。【S14 `playPressVoice`、S26 Web Audio §1.9、§1.20】

**结论：** “听起来好听”可由固定五声音高集合、节拍吸附、背景和声、音色/响度校准共同解释；不能从源码推出每一次点击都是当前和弦内音，也不能推出哈基米使用了普通话第三声。【推断：S14、S18】

## 4. 音频格式、采样率、声道、时长和音高处理

### 4.1 aidn Mikutap 官方资源的实际格式

官方 `main.json` 和 `track.json` 的值不是文件名到远程 MP3 的普通映射，而是以数字键命名的 `data:audio/mp3;base64,...` 字符串；Mikutap 运行时把它们交给 `decodeAudioData`。【事实：S5、S6、S7、S8】

以下是对 2026-08-15 抓取的官方 JSON data URI 解码后用 FFmpeg `ffprobe 8.1.1` 的本地测量。测量命令见第 8 节；它不是官方附加元数据。

| 资源包 | 键数量 | 解码格式 | 采样率 | 声道 | 时长测量 |
|---|---:|---|---:|---:|---:|
| `data/main/main.json` | 32，`0.mp3` 至 `31.mp3` | MP3 | 44,100 Hz | 2，stereo | 约 0.1386-0.4259 s |
| `data/track/track.json` | 11，`0.mp3` 至 `10.mp3` | MP3 | 44,100 Hz | 2，stereo | `0-9.mp3` 约 0.4375 s，`10.mp3` 约 0.2169 s |

所有被测主音效的 ID3/容器元数据只显示编码器信息 `AudioEncoder Copyright(C) 1999-2003 Kazuki Oikawa.`，没有 `TITLE`、音名、调号或声部字段。由此不能仅凭资源 JSON 证明每个数字样本的确切音名。【本地测量，源字节：S6、S7】

### 4.2 Dagou-Tap 当前运行资源的实际格式

Dagou-Tap 在固定提交 `695b3fa1204bb9f044c7c0d19cc71ffd270df22f` 的 `audio/` 目录中同时存在旧文件、`ha_new.wav`、`ji_new.wav` 和 `mi_new.wav`；但生产打包脚本把运行时键 `ha/ji/mi` 明确绑定到 `ha_new.wav/ji_new.wav/mi_new.wav`。【S17、S19】

下表是对固定提交 `audio-data.js` 中的运行时 base64 字节用 `ffprobe 8.1.1` 测量的结果。`audio-data.js` 的文件头写明它由 `audio` 文件夹中的运行时 WAV 自动生成；其 `ha`、`ji`、`mi` 键对应新文件而不是同名旧文件。【S16、S19】

| 运行时键 | 生产源文件 | WAV 编码 | 采样率 | 声道 | 时长 |
|---|---|---|---:|---:|---:|
| `da` | `da.wav` | PCM signed 16-bit little-endian | 32,000 Hz | 2 | 0.234656 s |
| `gou` | `gou.wav` | PCM signed 16-bit little-endian | 32,000 Hz | 2 | 0.188156 s |
| `jiao` | `jiao.wav` | PCM signed 16-bit little-endian | 32,000 Hz | 2 | 0.443250 s |
| `ha` | `ha_new.wav` | IEEE float 32-bit little-endian | 48,000 Hz | 2 | 0.120563 s |
| `ji` | `ji_new.wav` | IEEE float 32-bit little-endian | 48,000 Hz | 2 | 0.172521 s |
| `mi` | `mi_new.wav` | IEEE float 32-bit little-endian | 48,000 Hz | 2 | 0.515479 s |
| `dingdongji_ding` | `dingdongji_ding.wav` | PCM signed 16-bit little-endian | 32,000 Hz | 2 | 0.278531 s |
| `dingdongji_dong` | `dingdongji_dong.wav` | PCM signed 16-bit little-endian | 32,000 Hz | 2 | 0.212469 s |
| `dingdongji_ji` | `dingdongji_ji.wav` | PCM signed 16-bit little-endian | 32,000 Hz | 2 | 0.503219 s |

**重要边界：**

- 当前项目不是“所有音频必须同一采样率/位深”的管线。`build_audio_data.mjs` 只检查文件存在，然后 base64 编码；它不检查采样率、声道数、位深、峰值或音高。【S19】
- `loadSamples()` 将每个 base64 值解码为 `ArrayBuffer`，交给 `ctx.decodeAudioData()`；W3C 规范规定解码后如果源采样率与 `BaseAudioContext.sampleRate` 不同，结果要重采样到上下文采样率。因此表中的文件采样率是输入属性，不一定是浏览器 `AudioBuffer.sampleRate`。【S14 `loadSamples`；S25 Web Audio §1.1.2 `decodeAudioData`】
- `monoMix()` 只在构造 WSOLA 延音纹理时把多个声道平均成单声道来做波形相关搜索；正常播放仍把原始 `AudioBuffer` 接入音效总线，没有在播放前强制单声道化。【S14 `monoMix`、`buildSustainTexture`、`playPressVoice`】
- `analyze_pitch.py` 的读取器明确支持 PCM16 和 little-endian float32 WAV；它通过平均所有声道做 YIN 分析，输出的验证 WAV 会写成 PCM16。【S20 `read_pcm16_wav`、`write_pcm16_wav`】

### 4.3 音高处理和时长处理

- 项目为每个实际样本保存独立 `BARK_SOURCE_MIDI`，不能把 `ha`、`ji`、`mi` 共用一个倍率；因为源码明确注释“每段原音音高不一致”。【S14 `BARK_SOURCE_MIDI`】
- 普通模式目标音来自 `BARK_TARGET_MIDI`，`barkPlaybackRate()` 计算：

  ```text
  playbackRate = 2 ^ ((targetMidi - sourceMidi) / 12)
  ```

  这是按 MIDI 半音等间隔构造的十二平均律变速；当前代码没有纯律比值表，也没有按 `CHORDS[bar]` 改写主音效目标。【事实：S14 `barkPlaybackRate`、S18 第 5-6 节】
- W3C Web Audio 规范把 `AudioBufferSourceNode.playbackRate` 定义为播放速度倍率，并说明 `detune` 以 cents 参与播放速率计算；因此当前直接变速会同时改变音高和播放时长。Dagou 自己的文档也把“升调变快/变短，降调变慢/变长”列为既定听感。【S26 Web Audio §1.9.2、§1.9.6；S18 第 5 节】
- `jiao`、哈基米的 `mi`、叮咚鸡的 `dingdongji_ji` 启用延音纹理；`da`、`gou` 未启用。纹理在加载阶段从稳定音区以 WSOLA 风格的重叠拼接构造，长按后调整已有循环源的 `playbackRate`，松手时从 release point 接回原始尾音。【S14 `SUSTAIN_REGIONS`、`buildSustainTexture`、`playPressVoice`；S18 第 7、9-10 节】

### 4.4 音律和和弦音色选择

**现状事实：**

- 普通模式目标集合使用 A、C、D、E、G 五个音级；工具常量 `MINOR_PENTATONIC_PITCH_CLASSES=(9,0,2,4,7)` 和运行时目标数组共同保证这一点。【S20、S14】
- 背景代码的 C、E、G、A 等频率与 MIDI/A4=440 的常规十二平均律频率一致到四舍五入位数；源码没有 `just intonation`、`JI` 或 chord-dependent tuning 开关。【S14 `CHORDS`；S18 第 5 节】
- 背景和弦音色是锯齿波加轻微 detune 和低通包络，低音是方波低通，鼓组包含正弦与噪声；新主音效没有独立和弦样本层。【S14 `stab`、`bass`、`kick`、`snare`、`hat`】

**落地建议：**

1. **MVP 采用十二平均律，沿用现有目标 MIDI 和公式。** 这是与当前 BGM、固定按键、验证器和“同一按键倍率不随时间改变”最兼容的选择。新 1/2 音频只需测各自源锚点，再映射到现有五声音目标；不要为每个新文件手填任意倍率。【建议，依据 S14、S18、S20】
2. **MVP 不新增和弦音频。** 继续复用当前 `stab()` 的锯齿波/低通/轻微 detune 作为和弦音色；这能保持与现有听感一致，也避免新增一个和弦资源加载、响度和版权面。若要更自然，可在长期方案中把和弦音色做成可配置的 `saw/triangle/sine`，但这是音色实验，不是当前项目已存在的事实。【建议，现有实现依据 S14】
3. **只有稳定基频的样本才做固定目标音校正。** 对鸟叫、噪声化拟声或明显滑音，如果只能得到不稳定的单一 F0，不要伪造一个 MIDI 锚点。长期方案应增加 `pitchMode: "natural"`，自然模式只做响度和时序处理；若一个文件内确实有两个同时稳定的音，应该拆成两个可独立调度的样本/声道，而不是用一个 `playbackRate` 同时“校准”两个音。【建议，依据 S14 `BARK_SOURCE_MIDI`、S20 YIN 读取器、S24】
4. **新资源建议保留工作母带和运行副本。** MVP 可直接沿用项目已验证的 48 kHz、32-bit float、stereo WAV 作为新音频工作副本；若更看重与旧音频一致的包体，可统一转为 32 kHz、16-bit、stereo PCM。两者都不是当前打包器强制要求；必须以目标浏览器解码、响度、音高和包体测量结果做最终选择。【建议，现状依据 S16、S19、S20】

## 5. 添加“只有 1 声”和“只有 2 声”：追加还是重设计

### 5.1 当前代码的硬编码假设

| 位置 | 当前假设 | 影响 |
|---|---|---|
| `SFX_SAMPLE_SETS` | 每个音效集合有 `da/gou/jiao` 三个语义槽位 | 1/2 样本集合必须重复映射或改变模型 |
| `RUNTIME_SAMPLE_NAMES` | 从三个集合的值去重后加载 | 重复映射不会重复加载同一 `AudioBuffer`，但语义仍可能有三格 |
| `audio-data.js` | 生产包是显式命名的 9 个 base64 WAV | 只把 WAV 放进 `audio/` 不会自动进入网页 |
| `build_audio_data.mjs` | 显式白名单 9 个文件，运行键与源文件一一对应 | 新文件必须加入白名单并重新生成 bundle |
| `BARK_SOURCE_MIDI` | 每个实际样本都有一个源音高锚点 | 多音文件或无稳定 F0 不适合直接套用 |
| `BARK_TARGET_MIDI` | 每个实际样本都有四个普通模式目标 | 新样本缺数组会在 `barkPlaybackRate` 抛错 |
| `SFX_SAMPLE_GAIN` | 每个实际样本都有固定响度增益 | 新样本未校准会和 `da` 明显不平衡 |
| `SUSTAIN_REGIONS` | 只有选定的第三槽位样本才进入长音纹理 | 1/2 集合的长按行为需要显式定义 |
| `buildGrid()` | 普通模式固定 3 行/列、每槽 4 档 | 真正 1/2 槽位不能只改音频名 |
| `index.html` | 音效选择 UI 固定三张卡片 | 新集合要加 UI，声位数量变化还要改网格 UI |
| 输入队列 | `removeQueuedSample(z.sample)` 按语义槽位去重 | 重复映射时语义 ID 与实际音频 ID 必须分开 |
| `verify_runtime_mapping.mjs` | 固定 9 个样本、36 个普通映射、288 个钢琴映射 | 新集合不更新测试会被漏测或直接失败 |
| `verify_interaction_queue.mjs` | 断言 `da/gou/jiao` 三槽位、三种语义输入 | 真实 1/2 槽位需要新的布局/队列断言 |

上述假设均可在固定提交的源码、构建脚本和验证脚本中直接定位。【S14、S15、S16、S19、S20、S21、S22】

### 5.2 最小改动方案：保持三格 UI，新增“音效集合”

适用前提：用户所说“只有 1 声/只有 2 声”是“一个集合只有 1/2 个实际音频样本”，但仍接受页面继续显示三行/三列。

1. 为新集合分配稳定的 `sfxId`，不要复用 `hajimi` 或 `dagou`。
2. 对 1 样本集合使用显式别名，例如 `{ da:'voice1', gou:'voice1', jiao:'voice1' }`；对 2 样本集合使用显式策略，例如 `{ da:'voice1', gou:'voice2', jiao:'voice1' }`。具体重复位置应由试听决定，不应静默假装三种音色独立存在。【建议】
3. 为每个唯一实际样本补齐 `BARK_SOURCE_MIDI`、四档 `BARK_TARGET_MIDI`、`SFX_SAMPLE_GAIN`；若同一文件被两个语义槽位复用，目标音表仍只维护一份，槽位只引用它。【建议，代码约束依据 S14】
4. 把新 WAV 加到 `build_audio_data.mjs` 的显式 `sampleFiles` 白名单，执行 `node tools/build_audio_data.mjs` 生成 `audio-data.js`；不要手工编辑 761 KB 的 base64 文件。【事实/建议：S16、S19】
5. 若只有一个样本且要保留当前第三槽位长按语义，只把它配置到 `jiao` 的实际延音路径并明确另两个槽位是别名；不要仅因为文件名叫 `voice1` 就自动启用 WSOLA。延音区需要稳定性验证。【建议，依据 S14、S18、S20】
6. 在 UI 中把新集合标成“单样本三档位”或“双样本三槽位”，避免用户误以为它有三种原始声音。【建议】

**最小方案的风险：** 它不改变布局和输入路径，风险最小；但“声位数量”仍是三，只有底层样本数量是 1/2。如果产品要求屏幕上真的只有 1/2 个可演奏槽位，这个方案不满足语义。

### 5.3 长期重构方案：数据驱动的可变声位

建议把集合描述为类似下列数据模型，而不是把 `da/gou/jiao` 写死在多个函数中：

```js
{
  id: 'new-one-voice',
  label: '单声样本',
  voices: [
    {
      id: 'voice1',
      label: '声位 1',
      audio: 'voice1',
      pitchMode: 'equal-tempered',
      sourceMidi: 69.2,
      targets: [81, 79, 76, 72],
      gain: 1.0,
      sustain: null
    }
  ],
  layout: { normalPitchTiers: 4 }
}
```

长期步骤：

- `voices[]` 是唯一的声位真相；网格、键盘、UI、队列和验证器都从它派生。
- 把 `voiceId`、`audioSample`、`pitchTier` 分成三个字段；队列去重按产品语义决定是 `voiceId` 还是 `audioSample`，不再隐式使用 `da/gou/jiao`。
- 把 `pitchMode` 分成 `equal-tempered`、`natural`、未来的 `polyphonic`；`natural` 不要求单一 `sourceMidi`，`polyphonic` 不允许一个倍率声称独立校准所有音高。
- 把 `audio-data.js` 改为构建产物，把资源清单、源文件、格式、锚点、增益和延音区写入可审计 manifest；构建脚本生成 base64 包或按音效集合拆分的懒加载包。当前静态页面没有懒加载音频，所有九个运行时样本会在第一次启动加载。【事实：S14、S19；建议】
- 将硬编码的三个音效卡片改为由集合 manifest 生成，同时保留旧 `sfxId` 和云端设置键，避免已保存用户状态失效。【风险/建议，依据 S14、S15】
- 把钢琴模式、八度范围和声位数量解耦：当前钢琴布局是 8 音高档 × 3 样本，真正可变声位后应为 8 × `voices.length` 或产品明确的布局策略。【事实：S21；建议】

### 5.4 兼容性风险

- **语义兼容：** 旧代码和验证器默认 `da/gou/jiao`，把 1/2 个样本直接塞进数组会造成网格、键盘和队列语义不一致。【S14、S21、S22】
- **音高兼容：** `playbackRate` 同时改变时长；短样本向高音变速后可能极短、失去可辨识度。当前项目已经记录 `mi/C6` 和 `dingdongji_ji/C6` 的超过 25 cents 例外，说明极端高音不可只看公式。【S18 第 11 节】
- **响度兼容：** 当前压缩器是总输出保险，不是样本响度校准替代品；新样本必须有自己的 active RMS 增益，否则多个声位叠加时会改变现有听感。【S14、S18、S20】
- **延音兼容：** 稳定区不足时强行 WSOLA 会产生循环声、相位跳变或释放接缝；`mi` 的延音区有专门 245-345 ms 配置，不能把它复制给任意新声音。【S14、S18】
- **资源兼容：** base64 直接写入 `audio-data.js`，资源包随文件长度增长，且 HTML 立即加载该脚本；新增大文件会增大首屏下载和解析成本。【S15、S16】
- **浏览器兼容：** `decodeAudioData` 依赖浏览器支持的音频格式和 Web Audio；源文件格式正确不等于每个浏览器的 AudioContext 输出采样率相同。【S4、S8、S23】
- **发布一致性：** Bilibili 当前发布入口通过 iframe 指向发布包；不能仅凭页面可访问就证明它与 GitHub 提交 `695b3fa` 是同一构建产物。该对应关系需要下载发布包并逐文件哈希核对。【S12、S13、S23】
- **版权/授权：** aidn About 对站内“内容及内容生成物”给出二次创作使用说明，但同时要求内容自身规则优先，且含非 Daniwell 著作物时优先适用其规则；Mikutap 页面明确涉及 Hatsune Miku。不能把 aidn 内容使用说明自动解释成可自由重新分发 Miku 声音或 Dagou 资源的许可证。【S4、S9】

## 6. 推荐实现步骤

### 6.1 先确认需求语义

- 把“1 声/2 声”记录为“1/2 个实际音频样本”还是“一个文件内有 1/2 个同时发声的基频”。两者实现完全不同。
- 若是样本数量：决定 UI 是否仍要三槽位；若是声部数量：决定是否需要真正可变网格。
- 为每个样本记录来源、授权、原始文件、工作文件、声道、采样率、位深、时长和是否允许变调；没有这些信息时只做本地实验，不进入发布包。【建议】

### 6.2 MVP 资源流水线

1. 使用授权的原始 WAV，不直接从在线播放页面抓取未知许可资源。
2. 用 `ffprobe` 检查 RIFF/WAV、采样率、声道、位深、时长和峰值；保留原始母带。
3. 用项目 `analyze_pitch.py` 测 YIN 有声帧、RMS、源音锚点和候选稳定延音区；如果源音无可靠基频，标记为自然模式，不填伪造 MIDI。【S20】
4. 选定四个固定目标音，默认沿用 A-C-D-E-G 五声音集合；为每个实际样本单独计算 `playbackRate` 和 `SFX_SAMPLE_GAIN`。【S14、S18、S20】
5. 先做短按一次性播放；只有通过延音稳定性门槛后才启用长按纹理。
6. 更新显式资源白名单和生成包，运行映射、队列和资源一致性验证。
7. 用静态服务器打开页面，在桌面和移动浏览器分别试听单击、快速滑动、长按、松手和音效切换。

### 6.3 何时必须重设计

满足任一条件就不建议继续用三槽位别名：

- 产品文案必须真实显示 1/2 个可演奏声位。
- 1/2 个声位对应不同的键盘行、不同的长按行为或不同的视觉角色。
- 一个文件包含两个需要独立调律的同时音高。
- 新集合数量会持续增长，或需要运行时选择/懒加载大量资源。
- 需要纯律、和弦随拍改音、保持时长不变的高质量变调，或自然模式与钢琴模式共存。

这些要求会改变资源模型、布局、音高状态和验证契约，不是单纯追加 WAV。【建议，依据 S14、S19、S20、S21】

## 7. 验证计划与验收标准

### 7.1 测试矩阵

| 维度 | 用例 | 通过标准 |
|---|---|---|
| 资源发现 | 每个新运行键存在于资源白名单、生成包和运行时集合 | 无 `Missing embedded audio sample`；生成包字节与源文件一致 |
| 格式 | PCM16、float32、32 kHz、48 kHz、单声道/立体声输入 | `decodeAudioData` 成功；`AudioBuffer` 的声道和时长符合预期；浏览器实际上下文采样率被记录 |
| 音高 | 每个可调样本 × 4 档；不同时间、不同背景小节重复按同一键 | 固定目标不依赖 bar、和弦或按下时间；正常模式建议误差 `<=25 cents`，沿用当前项目阈值 |
| 自然模式 | 无稳定 F0 或明显滑音样本 | 不调用单一 MIDI 校准；保留自然轮廓并通过响度/时序验收 |
| 响度 | 新样本和 `da` 基准比较，单击与多击叠加 | 校准后 active RMS 建议在 `<=1 dB`；没有明显削波，压缩器只作为最后保护 |
| 延音 | 长按、跨音高滑动、松手、快速重复 | 只有声明支持延音的样本进入 WSOLA；循环无明显接缝；松手接回原尾音；不重复播放起音 |
| 节奏 | 默认吸附、关闭吸附、快速横滑/竖滑 | 吸附时按连续八分音符排队；自由模式按实际时间播放且不按同音节去重；跨格不漏格 |
| 布局 | 横屏、竖屏、钢琴模式、八度切换 | 三槽位兼容方案保持现有 4×3/3×4；可变声位方案按 manifest 生成正确行列；不改变已存在集合布局 |
| 和弦 | C、G、Am、F 四小节分别试听新样本 | 新样本目标音固定；背景和弦切换不偷偷改变同一按键倍率；若启用和弦感知调律，必须另有显式模式和测试 |
| 发布 | 清缓存首次加载、资源包下载失败、一个文件损坏 | 失败有可定位错误；不出现部分集合静默缺音；缓存版本更新后能拿到新 bundle |
| 版权 | 新文件来源和许可证 | 资源清单有可核验许可或明确不发布；页面署名和内容规则不被移除 |

### 7.2 当前项目可直接继承的阈值

- 普通/钢琴变调的当前严格音高告警线是 25 cents，响度告警线是 1 dB；当前仓库允许并记录少数高音直接变速例外，不能把这些例外复制到新资源而不重新测量。【S18 第 11 节、S20 `--strict-cents`/`--strict-loudness-db`、S21】
- 延音稳定性当前要求音区至少有足够置信帧，音高跨度不超过 30 cents，RMS 跨度不超过 4 dB，最低置信度不低于 0.80；这应作为“启用 WSOLA”的门槛而不是所有自然音的硬性音高门槛。【S14 `analyse_sustain_region`、S20、S21】
- 当前验证器覆盖 9 个样本的 36 个普通映射和 288 个钢琴映射；新增集合后应把数量改成从 manifest 派生，或至少显式增加新集合的固定断言。【S21】

## 8. 证据缺口和需要本地验证的事项

- **Mikutap 精确音高表缺失：** 官方 `main.json` 没有音名、MIDI、音高或声部字段，`mikutap.js` 没有目标音表。因此不能从一手代码证明数字样本是某个具体音阶。需要把每个 data URI 解码成 WAV，逐帧测 F0，并人工试听确认“基频”和“感知音高”是否一致。【S5、S6】
- **Mikutap 背景和弦缺失：** 官方代码只公开 11 个音轨和触发序列，没有 `C/G/Am/F` 等和弦声明。要回答某一音轨的确切和声，需要对完整音轨做频谱/和弦分析；不能把 Dagou-Tap 的 C-G-Am-F 结构套给 Mikutap。【S5、S7】
- **“三声”原话缺失：** aidn 官方页面没有哈基米；Dagou 作者代码没有第三声字段。当前结论只支持“三个样本/槽位”，不支持语言学三声或三声部。【S2、S4、S14、S18】
- **新 1/2 音频未提供：** 在没有实际文件前，无法确定是否有稳定 F0、是否有两个同时基频、最佳音区、最佳延音区、响度增益或适合的重复映射。
- **发布包一致性未核验：** 当前 Bilibili iframe 发布包和 GitHub `695b3fa` 需要逐文件下载后做哈希比对；本研究只交叉核对入口页面和作者仓库，不声称二者构建产物相同。【S12、S13、S23】
- **授权边界未完成：** aidn About 的内容二创规则、Miku 声音来源、Dagou 仓库音频文件的具体权利不是同一份许可证；发布前需要取得新音频授权并保存许可证文本/署名要求。【S4、S9、S16、S17】

## 9. 本地启动与验证命令

### 9.1 Dagou-Tap 固定提交的本地启动

以下命令从 GitHub 作者仓库获取固定提交，不修改本研究仓库：

```powershell
git clone https://github.com/MarkCup-Official/Dagou-Tap-New.git
git -C Dagou-Tap-New checkout 695b3fa1204bb9f044c7c0d19cc71ffd270df22f
python -m http.server 8080 --directory Dagou-Tap-New
```

浏览器打开 `http://127.0.0.1:8080/index.html`，第一次点击页面启动遮罩以解锁 Web Audio。依据是固定提交的 `index.html` 只用相对路径加载 `audio-data.js` 和 `main.js`，没有 Node 构建入口；`audio-data.js` 已是可运行包。【S15 第 1534-1542 行、S16、S17】

### 9.2 Dagou-Tap 音频和映射验证

从 Dagou-Tap 仓库根目录执行：

```powershell
python tools/analyze_pitch.py --write-wavs
python tools/find_piano_minimax.py
node tools/build_audio_data.mjs
node tools/verify_runtime_mapping.mjs
node tools/verify_interaction_queue.mjs
node tools/verify_toy_cloud_flow.mjs
```

这些命令由作者仓库 `tools/README.md` 逐项列出。严格分析命令可能因为作者已记录的高音直接变速例外返回非零；应同时检查报告中的例外是否仍仅为文档允许的项目，而不是简单忽略所有非零退出码。【S18】

查看输入文件元数据：

```powershell
$ffprobe = 'ffprobe'
Get-ChildItem audio\*.wav | ForEach-Object {
  & $ffprobe -v error -show_entries 'stream=codec_name,sample_fmt,sample_rate,channels,channel_layout,bits_per_sample:format=duration,format_name' -of json $_.FullName
}
```

### 9.3 aidn Mikutap 在线与非官方本地镜像

```powershell
Start-Process 'https://aidn.jp/contents/'
Start-Process 'https://aidn.jp/mikutap/'
```

如果必须离线查看，可使用明确标注为提取版的仓库作为静态文件目录：

```powershell
git clone https://github.com/HFIProgramming/mikutap.git
python -m http.server 8081 --directory mikutap
```

这只是复现辅助，不是官方源码构建；不能据此推断 Daniwell 尚未公开的音高或和弦设计。【S27】

### 9.4 当前工作区本身的启动/验证命令

本仓库是口琴谱转换引擎，不是 aidn/Dagou 的源码；若需要验证研究笔记落点之外的现有应用，仓库已有依据如下：

```powershell
npm --prefix frontend install
npm --prefix frontend run build
python -m pytest
start.bat
```

`frontend/package.json` 提供 `dev`、`build`、`test` 脚本，`vite.config.js` 把前端开发端口设为 5173 并把 `/api`、`/examples` 代理到 8000；`start.bat` 负责构建前端并用 Uvicorn 启动后端 8000。【本仓库：`frontend/package.json`、`frontend/vite.config.js`、`start.bat`】

## 10. 来源清单

以下每条均为本次访问日期 `2026-08-15`；Dagou-Tap 代码使用固定提交，避免 `main` 分支漂移。

### aidn/Daniwell 一手来源

- **S1**：AIDN 官方 `CONTENTS` 页面，页面 HTML、脚本和 `data-ver`：<https://aidn.jp/contents/>。访问日期：2026-08-15。
- **S2**：AIDN 官方内容数据，`datas`、`WEB` 列表和 Mikutap 条目：<https://aidn.jp/shared/main/data/contents.json?v=18>。访问日期：2026-08-15。
- **S3**：AIDN 官方目录加载脚本，`initialize()`、`_loadComplete()`、懒加载和图片 base path：<https://aidn.jp/shared/main/js/contents.js?7>。访问日期：2026-08-15。
- **S4**：AIDN 官方 Mikutap 页面，元描述、依赖、START/ABOUT/交互文案、Miku/Daniwell 署名：<https://aidn.jp/mikutap/>。访问日期：2026-08-15。
- **S5**：AIDN 官方 Mikutap 运行脚本，`MainManager`、内部 `C`/`R` 资源加载器、`WebAudioManager`、32 格输入和 11 条轨道调度：<https://aidn.jp/mikutap/js/mikutap.js>。访问日期：2026-08-15。
- **S6**：AIDN 官方 Mikutap 主音效数据，数字键和 `data:audio/mp3;base64` 资源：<https://aidn.jp/mikutap/data/main/main.json>。访问日期：2026-08-15。
- **S7**：AIDN 官方 Mikutap 背景音轨数据，数字键和 `data:audio/mp3;base64` 资源：<https://aidn.jp/mikutap/data/track/track.json>。访问日期：2026-08-15。
- **S8**：AIDN 官方公共脚本，`aidn.util.webaudio`、`aidn.WebAudio`、`decodeAudioData`、`speed`/`playbackRate` 封装：<https://aidn.jp/shared/js/common.js?2>。访问日期：2026-08-15。
- **S9**：Daniwell 官方 ABOUT，内容/生成物使用规则及“内容自身规则优先”说明：<https://aidn.jp/about/>。访问日期：2026-08-15。
- **S10**：Daniwell 官方 GitHub 账号，账号主页、官网链接和公开仓库列表：<https://github.com/daniwell>。访问日期：2026-08-15。
- **S11**：Daniwell 官方 `aidn` 仓库，当前仓库树中的 ActionScript 源码目录：<https://github.com/daniwell/aidn>。访问日期：2026-08-15。

### Dagou-Tap 作者发布包和固定提交

- **S12**：Bilibili 官方 Toy 外层入口，标题、Toy ID 和 iframe 发布地址：<https://www.bilibili.com/toy/Dagou-Tap/index.html>。访问日期：2026-08-15。
- **S13**：Bilibili Toy 内嵌发布页面，当前发布 HTML、UI 和相对资源路径：<https://www.bilibilitoy.com/toy/Dagou-Tap/12420391163904-v10/index.html>。访问日期：2026-08-15。
- **S14**：Dagou-Tap-New 作者仓库固定提交 `695b3fa1204bb9f044c7c0d19cc71ffd270df22f` 的 `main.js`，包括 `SFX_SAMPLE_SETS`、`BARK_*`、`CHORDS`、音频加载、混音、网格、队列和播放函数：<https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js>。访问日期：2026-08-15。
- **S15**：同一固定提交的 `index.html`，包括三张音效卡、启动遮罩、网格/钢琴 UI 和脚本顺序：<https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/index.html>。访问日期：2026-08-15。
- **S16**：同一固定提交的 `audio-data.js`，自动生成说明和九个运行时 base64 WAV 键：<https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/audio-data.js>。访问日期：2026-08-15。
- **S17**：同一固定提交的 `audio/` 目录，实际 WAV 文件名，包括旧文件和 `ha_new.wav`/`ji_new.wav`/`mi_new.wav`：<https://github.com/MarkCup-Official/Dagou-Tap-New/tree/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/audio>。访问日期：2026-08-15。
- **S18**：同一固定提交的 `docs/audio-pitch-harmony.md`，音高、响度、延音、钢琴模式和当前例外说明：<https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/docs/audio-pitch-harmony.md>。访问日期：2026-08-15。
- **S19**：同一固定提交的 `tools/build_audio_data.mjs`，显式音频白名单和 `ha -> ha_new.wav` 等运行时绑定：<https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/tools/build_audio_data.mjs>。访问日期：2026-08-15。
- **S20**：同一固定提交的 `tools/analyze_pitch.py`，WAV 读取器、YIN、A4=440、五声音目标、RMS 门限和变速复测：<https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/tools/analyze_pitch.py>。访问日期：2026-08-15。
- **S21**：同一固定提交的 `tools/verify_runtime_mapping.mjs`，九样本、36/288 映射、布局、资源字节一致性和已知例外断言：<https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/tools/verify_runtime_mapping.mjs>。访问日期：2026-08-15。
- **S22**：同一固定提交的 `tools/verify_interaction_queue.mjs`，快速滑动、八分音符队列、三槽位去重、长音原位换调和自由节奏：<https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/tools/verify_interaction_queue.mjs>。访问日期：2026-08-15。
- **S23**：同一固定提交的 GitHub commit 页面，提交 SHA、文件变更和代码快照身份：<https://github.com/MarkCup-Official/Dagou-Tap-New/commit/695b3fa1204bb9f044c7c0d19cc71ffd270df22f>。访问日期：2026-08-15。
- **S24**：Dagou-Tap 仓库近期提交 Atom feed，确认 `695b3fa` 的提交时间和后续固定分支历史：<https://github.com/MarkCup-Official/Dagou-Tap-New/commits/main.atom>。访问日期：2026-08-15。

### 标准和原始 API 规范

- **S25**：W3C Web Audio API 1.1，`BaseAudioContext.decodeAudioData`，包括解码成线性 PCM 和按上下文采样率重采样：<https://www.w3.org/TR/webaudio/#dom-baseaudiocontext-decodeaudiodata>。访问日期：2026-08-15。
- **S26**：W3C Web Audio API 1.1，`AudioBufferSourceNode`、`playbackRate`、`detune`、`start()`、looping 和 `AudioBuffer`：<https://www.w3.org/TR/webaudio/#AudioBufferSourceNode>、<https://www.w3.org/TR/webaudio/#dom-audiobuffersourcenode-playbackrate>、<https://www.w3.org/TR/webaudio/#dom-audiobuffersourcenode-start>、<https://www.w3.org/TR/webaudio/#AudioBuffer>。访问日期：2026-08-15。
- **S27**：非官方本地复现辅助仓库，README 明确说明它是从 aidn Mikutap 提取的独立版本；不作为 Daniwell 实现事实的证据：<https://github.com/HFIProgramming/mikutap>。访问日期：2026-08-15。
