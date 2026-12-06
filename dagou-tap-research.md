# Dagou Tap（大狗Tap）实现原理与鸟叫扩展研究

> 研究日期：2026-08-09
> 研究范围：Bilibili `toy/Dagou-Tap/index.html` 当前可访问入口、其嵌入页面、`MarkCup-Official/Dagou-Tap-New` 的 `main` 分支源码/提交/资源、`aidn.jp/contents/` 及其官方加载脚本与数据、Web Audio API 官方规范/MDN。
> 目录选择：仓库已有多份根目录 `*-research.md` 研究报告，但没有 `docs/research/` 目录。因此本报告按既有命名惯例写入根目录 `dagou-tap-research.md`，没有修改其他项目文件。

## 结论先行

- **“怎么点都好听”不是随机音高，也不是每次都在实时追和弦。** 当前版本把每个触发区绑定到固定样本和固定目标音；背景音乐另用 128 BPM 的 `C-G-Am-F` 四小节循环，触发时间吸附到下一个八分音符。源码直接证明：`main.js` 的 `BARK_TARGET_MIDI` 固定了各音节的四档目标，`quantize()` 只计算发声时间，[代码](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L1393-L1454)。
- **好听的主要来源是“受限的音高集合 + 稳定节拍 + 背景和声 + 音色/响度校准”。** 这是从源码和项目自有技术文档可以直接确认的工程结构；“因此多数随机点击听起来稳定”是合理推断，不是作者公布的用户实验结论。[项目说明](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/docs/audio-pitch-harmony.md#L6-L38)
- **“大狗叫、哈基米”等字词的排列有音乐基础，但不是把汉字声调直接映射成三声。** 它们首先是三个语义槽位 `da / gou / jiao`，分别对应三行触发区；每个槽位再有四个固定目标音。源码没有把普通话一声、二声、三声、四声作为音高输入。[布局代码](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L2270-L2324)
- **鸟叫不应默认设计成“三声”。** 鸟声通常是连续、滑动、颤动或噪声化的声音；推荐先用三个“语义/音色槽位”而不是语言学三声，再在每个槽位内用 3 或 4 个经过听感验证的目标/变体。三档可以作为产品简化，但不是由现有代码或鸟类声学事实必然推出的设计。[Web Audio 的缓冲源和变速机制](https://www.w3.org/TR/webaudio/#AudioBufferSourceNode)

## 1. 一手来源与身份关系

### 1.1 Bilibili 入口

**源码直接证明：** `https://www.bilibili.com/toy/Dagou-Tap/index.html` 的可访问 HTML 将页面嵌入 `https://www.bilibilitoy.com/toy/Dagou-Tap/12420391163904-v10/index.html`，并注册 Bilibili Toy SDK/服务 worker；入口标题为“ 大狗大狗叫叫叫 ”。[Bilibili 入口 HTML](https://www.bilibili.com/toy/Dagou-Tap/index.html)

**源码直接证明：** 嵌入页面标题为“ 大狗Tap ”，加载 `toy-sdk.js`，页面包含全屏舞台、三个音效选项（大狗叫、叮咚鸡、哈基米）、音乐/音效开关、节奏与钢琴模式设置。[嵌入页面](https://www.bilibilitoy.com/toy/Dagou-Tap/12420391163904-v10/index.html)

**边界：** 浏览器访问到的是发布后的网页包，不等于 GitHub 仓库的每一次历史状态。本文以入口当前发布包和仓库 `main` 当前提交 `695b3fa` 交叉比对；Bilibili 页面没有公开完整构建日志，因此“发布包必然由该提交直接构建”未能独立验证。

### 1.2 GitHub 仓库

**源码直接证明：** 仓库公开包含 `index.html`、`main.js`、`audio-data.js`、`audio/`、`Image/`、`docs/` 和 `tools/`；当前 `main` 的最新提交是 `695b3fa`（提交标题“钢琴八度切换功能”）。[仓库](https://github.com/MarkCup-Official/Dagou-Tap-New/tree/main) · [提交历史](https://github.com/MarkCup-Official/Dagou-Tap-New/commits/main/)

**源码直接证明：** 仓库提交历史记录了“增加队列去重”“超级调音”“增加键盘控制能力”“钢琴八度切换功能”等变更；这说明当前交互不是最初的单纯点击音效，而是逐步加入了输入队列、调音和键盘/钢琴模式。[Atom 提交源](https://github.com/MarkCup-Official/Dagou-Tap-New/commits/main.atom)

### 1.3 aidn.jp 的作用

**源码直接证明：** `aidn.jp/contents/` 的官方页面自称 `daniwell official website`，页面脚本从 `../shared/main/data/contents.json` 读取内容列表；该列表列有 `Mikutap`，链接为 `../mikutap/`。[官方页面](https://aidn.jp/contents/) · [官方内容数据](https://aidn.jp/shared/main/data/contents.json?v=18) · [官方加载脚本](https://aidn.jp/shared/main/js/contents.js?7)

**合理推断：** `Dagou-Tap-New/main.js` 的文件头明确写着“仿 Mikutap”，而 aidn 官方内容页列出了 Mikutap，因此 Dagou Tap 的交互形态至少明确借鉴了 Mikutap 这一先例。[Dagou 源码文件头](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L1-L10) · [aidn 内容数据中的 Mikutap](https://aidn.jp/shared/main/data/contents.json?v=18)

**未能验证：** aidn 官方页面及其当前 `contents.json` 没有把 Dagou Tap 列为其中一项，也没有公开 Dagou Tap 与 Daniwell/aidn 的授权、合作或代码继承声明。因此不能把 aidn.jp 说成 Dagou Tap 的代码来源；能确认的是“官方内容页中有 Mikutap”和“Dagou 源码自称仿 Mikutap”。

## 2. 运行时实现原理

### 2.1 输入区与音节槽位

**源码直接证明：** 普通模式在横屏建立 4 列 × 3 行，三行依次为 `da / gou / jiao`；竖屏建立 3 列 × 4 行，三列依次为 `da / gou / jiao`。每个区包含 `pitchTier`，即同一音节的四个音高档位。[`buildGrid()`](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L2273-L2324)

**源码直接证明：** 哈基米和叮咚鸡没有另建一套布局，而是保留 `da / gou / jiao` 的语义位置，只替换实际样本名：`da → ha/dingdongji_ding`、`gou → ji/dingdongji_dong`、`jiao → mi/dingdongji_ji`。[样本映射](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L40-L58) · [运行时解析](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L1170-L1190)

### 2.2 音高：固定映射而非随机

**源码直接证明：** 大狗三行的普通模式目标音为：`da = G5/E5/C5/A4`，`gou = C5/A4/G4/E4`，`jiao = G5/E5/C5/A4`；哈基米为 `ha = A5/G5/E5/C5`、`ji = D5/C5/A4/G4`、`mi = C5/A4/G4/E4`；叮咚鸡三行均为 `D5/C5/A4/G4`。[`BARK_TARGET_MIDI`](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L1442-L1454)

**源码直接证明：** 这些目标属于代码注释所称的 A 小调五声音阶 `A-C-D-E-G`；项目文档说明它避开 F、B 两个音，减少随机触发时的半音摩擦。[代码注释与目标表](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L1442-L1454) · [项目音高说明](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/docs/audio-pitch-harmony.md#L19-L38)

**源码直接证明：** `barkPlaybackRate()` 以样本实测 MIDI 参考值和目标 MIDI 计算 `2^((targetMidi-sourceMidi)/12)`；同一 `sample + pitchTier` 的目标不读取当前和弦或按下时间。[变速函数](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L1934-L1949) · [一致性说明](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/docs/audio-pitch-harmony.md#L99-L114)

**Web Audio 规范直接证明：** `AudioBufferSourceNode.playbackRate` 控制缓冲音频的播放速度；非 1 的值会重采样，速度变化同时改变输出时长。[MDN `playbackRate`](https://developer.mozilla.org/en-US/docs/Web/API/AudioBufferSourceNode/playbackRate) · [W3C Web Audio API](https://www.w3.org/TR/webaudio/#dom-audiobuffersourcenode-playbackrate)

### 2.3 节拍与背景

**源码直接证明：** BPM 是 128；调度器以 16 分音符为步长，每 64 步循环四小节；四小节和弦是 C、G、Am、F，分别使用显式写出的根音/和弦音频率。[节奏常量](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L13-L15) · [和弦常量](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L1393-L1400)

**源码直接证明：** `scheduleStep()` 在固定位置安排底鼓、军鼓、帽镲、反拍和弦刺与低音；`scheduler()` 用 `currentTime + 0.12` 的 lookahead 预排背景，并用更短的队列 lookahead 安排交互输入。[调度器](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L1896-L1921)

**源码直接证明：** 默认 `rhythmSnap` 为真，`quantize()` 把点击安排到相对于 `startTime` 的下一个八分音符；关闭节奏吸附时，项目工具说明输入按实际按下时间立即发声且不去重。[量化函数](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L1923-L1932) · [工具说明](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/tools/README.md#L46-L55)

### 2.4 快速滑动、去重与长按

**源码直接证明：** `zonesAlongSegment()` 计算指针线段穿过的网格边界，因此快速移动时不会只收到首尾格；项目工具说明输入按连续八分音符排队，同一语义音节最多保留最新一个待调度项。[线段穿格代码](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L2354-L2374) · [交互工具说明](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/tools/README.md#L46-L49)

**源码直接证明：** 前两个音节使用一次性 `AudioBufferSourceNode`；第三音节若有延音纹理，则先播放原始音，之后切到循环纹理。松手时寻找自然释放点，创建尾段源接回原始声音。[播放与延音](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L1993-L2071) · [释放逻辑](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L2190-L2234)

**源码直接证明：** `jiao`、哈基米的 `mi`、叮咚鸡的 `dingdongji_ji` 可在长按期间重新设置循环源的 `playbackRate`，不重新播放开头；项目文档称该纹理使用 WSOLA 思路和相关搜索来减少可辨识的固定短循环。[可重新调音的延音源](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L2101-L2130) · [WSOLA 参数和说明](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L80-L105)

## 3. 为什么“怎么点都好听”

### 3.1 可直接证明的原因

1. **音高空间被限制。** 普通模式不是 12 个半音任意取，而是每个语义槽四个固定目标；项目选择 `A-C-D-E-G`，从输入层面排除了 F、B。[目标表](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L1442-L1454)
2. **时间空间被限制。** 点击默认落在八分音符，滑动也按节奏队列输出；随机的手部时间误差不会直接变成凌乱的抢拍。[`quantize()`](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L1923-L1932)
3. **背景和声提供了持续的语境。** C-G-Am-F 循环、底鼓、军鼓、帽镲和反拍和弦刺持续给出拍点与和声中心。[`scheduleStep()`](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L1899-L1910)
4. **样本经过音高和响度校准。** 代码为每个源样本保存独立参考 MIDI 和增益，而不是对所有狗叫复用一个倍率或音量。[参考音高/增益](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L1402-L1468)
5. **输入反馈与声音同步。** 页面用 AudioContext 时间更新界面律动，狗嘴、弹跳、画布特效和声音都围绕同一节拍时钟工作。[节拍 UI](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L380-L430) · [页面结构](https://www.bilibilitoy.com/toy/Dagou-Tap/12420391163904-v10/index.html)

### 3.2 合理推断，不应过度宣传

“怎么点都好听”可解释为**错误容忍度很高的互动乐器设计**：五声音阶降低尖锐冲突的机会，量化降低节奏失误，和弦循环给音符提供背景，短样本的音色变化又保留了“每次都像在叫”的趣味。这个解释由上面源码结构支持，但仓库没有公开随机点击 A/B 测试、用户满意度实验或“所有组合都协和”的证明，因此不能写成统计学保证。

另外，五声音阶并不意味着每个音在每个和弦上都是和弦音。项目自己的文档明确承认，某些固定音在 G 或 F 和弦上会成为延伸音/张力音；所以更准确的说法是“多数组合不刺耳、具有可接受的张力”，而不是“每一点击都是和弦内音”。[项目自有边界说明](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/docs/audio-pitch-harmony.md#L28-L38)

## 4. “大狗叫”“哈基米”等排列是否有音韵/音乐基础

### 4.1 代码层面的答案

**源码直接证明：** “大、狗、叫”是三个固定语义槽位，不是普通话声调分析结果。`rowMap`/`colMap` 只保存 `n: 'da'/'gou'/'jiao'`、显示字和 `pitchTier`；代码没有声调字段、拼音声调数字、F0 语调识别或汉字音节词典。[布局映射](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L2282-L2317)

**源码直接证明：** 哈基米与叮咚鸡仍复用这三个槽位，仅替换音频文件；这表明排列的第一层基础是“可复用的三段音节/动作结构”。[样本集合](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L40-L58)

### 4.2 音乐与音韵的合理解释

- **音乐基础：** 三个槽位对应三个不同的音色角色，每个角色有四档目标音；这形成“横向音高变化 × 纵向音节变化”的二维可玩表。[`buildGrid()`](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L2273-L2324)
- **节奏基础：** 三个音节可以按固定顺序形成短语，也可以被拖动队列重排；队列按八分音符推进，因此“da-gou-jiao”听起来像节奏化拟声短句。[交互队列说明](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/tools/README.md#L46-L49)
- **音韵层面的弱基础：** “da / gou / jiao”本身是短、清晰、容易切分的汉语音节标签；但仓库没有声学或语言学分析证明“dā-gǒu-jiào”的普通话声调被保留。把它说成“拟声节奏的音节排列”是合理推断，把它说成“按三声谱曲”则没有源码证据。

## 5. 加入鸟叫：推荐设计

### 5.1 是否需要三声

**建议：不需要把“三声”当硬性要求。** 现有系统的“三”来自三个语义槽位，而不是汉语声调；鸟叫也可以使用三个槽位，但应理解为三个音色/片段角色，例如“短啾、重复啾、长鸣”，而不是一声、二声、三声。[现有三槽位源码](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L2273-L2317)

**建议：先做 3 × 4 或 3 × 3 的小版本。** 若追求与现有界面完全一致，可设三个鸟叫槽位、每槽三个或四个目标音。若鸟叫的身份差异主要来自音色而非音高，可固定音高、只变体；若鸟叫有明显滑音，则不要强行将整段拉成平直音符。

**实现依据：** Web Audio 支持音频缓冲源、精确的 `start(when, offset, duration)` 调度和 `playbackRate`；因此三槽位/多档位只是数据映射和调度策略，不需要改变基本音频图。[W3C 缓冲源](https://www.w3.org/TR/webaudio/#AudioBufferSourceNode) · [MDN `start()`](https://developer.mozilla.org/en-US/docs/Web/API/AudioBufferSourceNode/start)

### 5.2 取样与授权

1. **优先自行录制或取得明确授权的第一方录音。** 保存物种、个体/录音编号、地点、日期、录音者、原始格式和授权条款；网页发布需要把“可下载/可改编/可商用/需署名”的权限逐条核对。
2. **不要只因“能在线播放”就把鸟声抓进仓库。** 本次没有采用具体鸟声样本，因为 Cornell Macaulay 页面在当前访问中未能取得可核验的条款页，Xeno-canto 当前页面被反爬挑战拦截；因此没有把任何第三方录音写入本项目或将其称为可用素材。
3. **如果采用外部库，许可证必须进入资源清单。** 资源元数据至少包括 `sourceUrl`、`recordingId`、`species`、`recordist`、`licenseUrl`、`licenseTextSnapshot`、`attributionText` 和 `redistributionAllowed`。这是实现建议，而非对某个库许可状态的事实判断。

### 5.3 切分流程

**建议流程：**

1. 统一保留原始母带；工作副本转为单声道、48 kHz、32-bit float WAV，避免发布包先损失动态范围。现有仓库的哈基米资源就是 48 kHz、32 位浮点净化文件，运行时再嵌入 `audio-data.js`。[项目文档](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/docs/audio-pitch-harmony.md#L196-L204)
2. 对每个候选叫声去除明显前后静音，但保留自然起音、气流和尾音；不要按固定毫秒盲切。手工标注 `attackStart`、`voicedStart`、`stableRegion`、`releaseStart`、`releaseEnd`。
3. 按“可辨认的动作”切片，而不是按汉字切片：例如 `chirp_short`、`chirp_repeat`、`call_long`。若一个录音包含多个连续叫声，先切出候选事件，再挑选音色/响度最一致的片段。
4. 对每个片段测 20 ms 帧的 RMS、峰值、持续时间和 F0 轨迹；现有项目已经采用 20 ms 有声帧 RMS 和逐帧 YIN 的工作流，可复用其工具思想，但不能假设鸟声的 F0 一定可靠。[工具说明](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/tools/README.md#L5-L14)
5. 做短按版本与长按版本。短按直接播放原片段；长按仅对存在稳定元音/谐波区的鸟叫建立循环纹理，避免把不可循环的扑翅、爆破、随机噪声硬循环。

### 5.4 排列与音高策略

**推荐数据模型：**

```js
const BIRD_SAMPLE_SETS = {
  birdA: { slot1: 'chirp_short', slot2: 'chirp_repeat', slot3: 'call_long' },
};

const BIRD_TARGET_MIDI = {
  chirp_short: [79, 76, 72, 69],
  chirp_repeat: [81, 79, 76, 72],
  call_long: [74, 72, 69, 67],
};
```

这里的具体音高只是沿用现有 A 小调五声音阶的示例，不是鸟类声学结论；真正发布前应通过试听和频谱/F0复测选择。现有项目的固定 `sample + pitchTier` 查表模式证明了这种数据驱动接口可行。[现有目标表](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L1442-L1454)

**两种可选产品模式：**

- **自然鸟声模式：** 每个格子播放原始或轻微变速片段，保留上滑/下滑、颤音和噪声；背景音乐和节奏负责统一感。该模式最能保留物种特征。
- **旋律鸟声模式：** 以实测参考 MIDI 计算 `playbackRate`，把每个槽位映射到五声音阶；它更接近现有 Dagou Tap 的“怎么点都不刺耳”，但高倍率会改变鸟叫时长和音色。[MDN `playbackRate`](https://developer.mozilla.org/en-US/docs/Web/API/AudioBufferSourceNode/playbackRate)

不要把“鸟叫的每一帧都校正成一个音符”作为第一版目标；鸟叫可能没有稳定基频，应该把 F0 轨迹、谱质心、噪声比例和起音形状当作音色信息保留。这个限制是基于声音工程的实现建议，不是对某个物种的测量结论。

### 5.5 Web 实现接入点

1. 在 `SFX_SAMPLE_SETS` 增加鸟声集合，或抽象为 `SAMPLE_SETS`；保持输入队列存储“语义槽位”和“实际样本名”两层信息。[现有映射](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L40-L58)
2. 在 `BARK_SOURCE_MIDI`/`BARK_TARGET_MIDI` 同类位置增加鸟声的参考值和档位；没有可靠 F0 的片段应标记 `pitchMode: 'natural'`，不要伪造 MIDI。
3. 复用 `playPressVoice()` 的一次性播放路径；需要长按的稳定片段才加入 `sustainLoops`，并为每条鸟声单独设置循环区、相关搜索范围和自然释放点。[现有播放路径](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/main.js#L1993-L2071)
4. 使用 `AudioBufferSourceNode.start(when, offset)` 让鸟叫在已量化的节拍点起音；若需要尾音或循环纹理，使用多个源与 GainNode 做交接。Web Audio 的音频图支持多个源连接到效果节点和最终 destination。[MDN Web Audio API](https://developer.mozilla.org/en-US/docs/Web/API/Web_Audio_API) · [MDN `start()`](https://developer.mozilla.org/en-US/docs/Web/API/AudioBufferSourceNode/start)
5. 资源打包阶段将 WAV 解码为网页使用的数据包；仓库现有 `build_audio_data.mjs` 负责从 `audio/` 重建 `audio-data.js`，工具说明明确写出这一流程。[打包工具说明](https://github.com/MarkCup-Official/Dagou-Tap-New/blob/695b3fa1204bb9f044c7c0d19cc71ffd270df22f/tools/README.md#L27-L35)
6. 给每个鸟声加入自动化检查：资源存在、解码成功、峰值不削波、平均 RMS 在容许范围、短按可播放、长按可释放、`natural` 模式不调用伪造的音高映射。Web Audio 规范明确 `start()` 每个源只能调用一次，测试应覆盖这一生命周期约束。[MDN `start()`](https://developer.mozilla.org/en-US/docs/Web/API/AudioBufferSourceNode/start)

## 6. 引用质量与未验证事项

### 引用质量

- **最高质量：** GitHub 仓库固定提交的源码、资源目录、项目自有 `docs/`/`tools/README.md`、Bilibili 当前入口与嵌入页面、aidn 官方页面/官方 JSON/官方脚本、W3C Web Audio 规范。这些来源直接拥有相应事实，链接使用固定提交或官方 URL。
- **较高质量：** MDN 的 Web Audio 页面。它是浏览器 API 的官方文档型资料，并链接到 Web Audio 规范；本文用它支持 API 语义，不用它证明 Dagou 的具体实现。
- **明确标注的推断：** “为什么多数点击好听”“Dagou 借鉴 Mikutap 的关系”“词语排列的拟声节奏效果”均根据源码结构推断，没有伪装成作者声明或用户实验结论。
- **没有使用：** 新闻、博客、百科、论坛、搜索摘要、二手乐理文章和无法核验许可的鸟声下载链接。

### 未能验证

- Bilibili 发布包与 GitHub `695b3fa` 是否由同一构建产物生成。
- Dagou Tap 与 aidn.jp/Daniwell 是否存在授权、合作或代码继承关系；目前只能确认 Dagou 源码写有“仿 Mikutap”，aidn 官方内容页列有 Mikutap。
- “怎么点都好听”是否有真实用户实验、随机组合协和率、留存或满意度统计。
- 鸟声具体素材的许可。Cornell Macaulay 的目标条款页本次返回 404，Xeno-canto 许可页触发反爬挑战；因此本报告没有声称任何外部鸟声可直接用于发布。
- 鸟叫加入后最合适的物种、音域、槽位数和目标 MIDI；这些必须在获得授权样本后由逐帧分析、试听和交互测试决定。

## 7. 推荐的最小落地方案

第一版鸟叫扩展建议只做：**1 个授权物种、3 个语义槽位、每槽 3 个自然变体、普通模式不强行变调、背景仍用现有节奏吸附、仅对一个稳定长叫开放长按延音**。这样可以先验证“鸟声是否仍像鸟、三槽位是否好玩、量化是否自然”，再决定是否增加五声音阶映射、钢琴模式或更多物种。该方案是工程建议，不是现有仓库已经实现的事实。
