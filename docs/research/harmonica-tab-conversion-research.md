# 口琴曲谱转换工具:乐理与工程可行性调研报告

> 研究日期:2026-08-08
> 研究对象:"口琴曲谱转换工具"项目(钢琴谱/吉他谱 → 口琴谱;音频 → 口琴谱的可行性评估)
> 基准乐器:C 调半音阶口琴(12 孔、solo 调音、3 个八度);对比对象:C 调十孔(里希特调音)与复音口琴
> 调研方式:逐一抓取一手来源核实事实(口琴厂商官方资料、Pat Missin 口琴理论站、Dolmetsch 乐理教程、MIREX 官方 Wiki、Spotify basic-pitch / CREPE 官方仓库与论文、Sonic Visualiser / Transcribe! / AnthemScore 官方站),共 20+ 个页面;十孔口琴吸吹音排列、半音阶口琴音域等关键数据均已核实,非凭记忆编写。

**一句话摘要**:乐谱(钢琴谱/吉他谱)→ 口琴谱是符号到符号的确定性映射,主要难点在"音域适配、和弦拆解、十孔缺音补位"三个规则性问题,工程可控;音频 → 口琴谱则叠加了"复音转录"这一目前仍属学术研究级的前置难题,不应作为第一优先级;"先做乐谱转谱、以 C 调半音阶为基准、把调性转换做成半音平移+可选换琴"是正确且低风险的产品路径。

---

## 1. 半音阶口琴与十孔口琴谱子互转

### 1.1 两件乐器的基本事实(已核实)

**十孔口琴(C 调、里希特调音 Richter Tuning)**

- 排布规律:C 调十孔口琴的吹音是主和弦 C 三和弦的重复,吸音是属七和弦 G7 的扩展排列。Pat Missin 原文:"a typical 10 hole Richter harmonica in the key of C is laid out like this… repeated triads rooted on the tonic as blow notes, with an extended dominant chord rooted on the fifth as the draw notes"(《What are the different types of diatonic harmonica?》,Pat Missin,https://www.patmissin.com/ffaq/q36.html);Lee Oskar 官方也提供 Major Diatonic 的标准音列图(即"标准调音",与所有主流品牌一致):《Major Diatonic Note Layout 官方 PDF》,https://leeoskarquickguide.com/notation-layouts
- 由此得到标准音列(箭头 ↑=吹 blow,↓=吸 draw):

| 孔位 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| 吹 ↑ | C4 | E4 | G4 | C5 | E5 | G5 | C6 | E6 | G6 | C7 |
| 吸 ↓ | D4 | G4 | B4 | D5 | F5 | A5 | B5 | D6 | F6 | A6 |

- 名义音域:C4(1 孔吹)到 C7(10 孔吹),共 3 个八度,但**首末八度不完整**——全音阶以外的 5 个半音(C#/Db、D#/Eb、F#/Gb、G#/Ab、A#/Bb)在自然音列中全部缺失。
- 官方确认的"无弯音完整大调音阶"区域:第 1 把位(吹音起)仅 4–7 孔(Lee Oskar 官方《Basic Chords & Bending》:"A complete Major scale is available in 1st Position, without bending, using holes 4 to 7",即 C5–C6 八度;https://leeoskarharmonicas.com/ufaqs/basic-chords-bending/)。
- **弯音(bend)补缺**:官方列出的可弯音——吸音 1、2、3、4、6 孔可下弯,吹音 8、9、10 孔可下弯;其中 3 孔吸(B4)可下弯三个半音(B→Bb→A→Ab),其余多为一至两个半音(Lee Oskar 官方《Basic Chords & Bending》,同上)。第 2 把位(吸音起)要得到完整音阶必须依赖弯音("Bending is necessary to achieve a complete scale in 2nd Position, using holes 2 to 6";"several important notes that are missing on the Major harmonica (in 2nd Position) can be found by bending")。弯音之外的缺口(如中音区 Eb5、F#5 等直音位)要靠超吹/超吸(overblow/overdraw)或改音解决(Lee Oskar 官方:"With different techniques, you can obtain additional notes by using bending or overblows/overdraws",https://leeoskarharmonicas.com/ufaqs/understanding-1st-2nd-position/)。

**半音阶口琴(C 调、12 孔、solo 调音)**

- 官方技术规格:12 孔、48 簧片、3 个八度、solo 调音——Hohner 官方 CX-12 与 Super Chromonica 产品页均如此标注("Number of holes: 12""Tonal range: 3 octaves""Tuning: solo tuning""Reeds: 48";https://www.hohner.de/en/instruments/harmonicas/chromatic/cx12/cx-12 与 https://www.hohner.de/en/instruments/harmonicas/chromatic/chromonica/super-chromonica)。
- 标准 12 孔 C 调音域即 C4–C7(中央 C 到高两个八度);比它低的是 Tenor C(约 C3–F6),再往上要 14/16 孔琴(Pat Missin 明确对比:"a tune… that uses low notes not available on a C chromatic, as well as higher notes that are not available on a 12-hole in Tenor C… I suppose you could play the tune on a 14 or 16 hole instrument",《Why are chromatic harmonicas made in several different keys?》,https://www.patmissin.com/ffaq/q22.html)。
- 结构原理:半音阶 = 两套相差半音的琴封装在一体,滑键按钮切换("Essentially these are two diatonic harmonicas in one casing, one tuned a semi-tone above the other with a button operated slider to swap between them",Pat Missin,https://www.patmissin.com/ffaq/q1.html);故每个八度 12 个半音齐全,滑键 = 升半音。

### 1.2 十孔谱 → 半音阶谱:转换规则

十孔谱(常以"孔号+吹吸+弯音"的 tab 表示)转半音阶谱时,音高信息已经是确定的音名,转换是"查表映射",规则如下:

1. **弯音直接还原为音名**:十孔谱上标了弯音记号(如 `-3b`、`-4b`、`-2bb`)的音,其实际音高在半音阶上都有现成的直音;按音名转换,弯音记号一律丢弃(半音阶不需要弯音技巧)。C 调半音阶上 12 个半音全部现成,这是转换中最"无损"的一步。
2. **八度移位**:十孔 C4–C7 的 3 个八度在半音阶 C4–C7 上完全覆盖,通常无需移位;若原十孔谱是 G 调/D 调琴或其他调琴的 tab,则先把 tab 还原成音名(以该琴调性为基准),再按第 2 章公式转成目标调。
3. **吹吸模式不必保留**:十孔上"吹/吸"是为适应琴的结构,半音阶上同一音可有多种"孔+吹吸+滑键"组合(Pat Missin 提到连吹吸交替都可以用滑键重排以获得 legato,见 q22 的 E#=F 例子);转换器只需做一次"最低孔位/最顺手组合"的最优化(可选),不做则按 1:1 映射即可。

### 1.3 半音阶谱 → 十孔谱:转换规则(难点所在)

反向转换是真正有损的,必须逐音判定:

1. **音集检查**:查该音是否在十孔自然音列(吹 C E G C E G C E G C / 吸 D G B D F A B D F A)中;不在 → 查弯音表(吸 1,2,3,4,6;吹 8,9,10;3 孔吸可弯 3 个半音,其余 1–2 个),能在弯音范围内 → 标注弯音 tab(例如 `-3b` 表示 3 孔吸弯半音)。
2. **八度移位**:低于 C4 的音(如钢琴低音)整体上移一个或几个八度;高于 C7 的音(半音阶谱极少出现,因为 12 孔半音阶本身只到 C7)下移八度;注意十孔每八度的可用音集不同(首末八度不完整),移位后要重新做第 1 步检查。
3. **改音/换把位**:中音区(C5–C6)存在连弯音都够不到的缺口——典型如 Eb5(D5=4 孔吸只能下弯,不能上行)、F#5(5 孔吸 F5 不可弯、6 孔吸 A5 只能下弯到 Ab5),这类音必须:改音(用邻近的 E5/D5/G5 等代替,通常是半音经过音)、换把位(用其他八度的同音,如 F#5 改到高八度 9 孔吹 G6 弯半音),或直接告知用户"该音十孔吹不出"。**转换器必须内置完整的"孔位×弯音×超吹"音集表逐音判定,不能只做音域比较**。
4. **2nd position 优先**:若目标旋律落在 G 调(Mixolydian/Blues 风格),用 C 调琴第 2 把位(吸音起)往往比第 1 把位更顺(Lee Oskar 官方:"90% of today's players use 2nd Position for Blues, Rock, Country & Pop music",同上);转换器可在输出 tab 的同时推荐把位。

---

## 2. 半音阶/复音/十孔口琴 C 调转 D 调/E 调/F 调的转换方法与具体公式

### 2.1 调性转换通用公式(乐理基础)

- **公式**:把原谱每个音升高(或降低)N 个半音,得到新调同音级;转调必须保持原旋律的音程结构——Dolmetsch《Transposition》原文:"The rule is that the intervals in the original melody will be preserved in the transposed form"(https://www.dolmetsch.com/musictheory19.htm)。半音数:D 调 = C+2,E 调 = C+4,F 调 = C+5;反之 F→C = −5。
- **调号变化(五度圈)**:升号调按 C→G→D→A→E→B→F#→C# 每步多一个升号;降号调按 C→F→Bb→Eb→Ab→Db→Gb→Cb 每步多一个降号;升号顺序 F-C-G-D-A-E-B,降号顺序 B-E-A-D-G-C-F(Dolmetsch《Key Signatures and Accidentals》:"The key signature for each key has one sharp more than the key preceding it in the sequence… one flat more",https://www.dolmetsch.com/musictheory9.htm)。所以 C→D 是 +2 半音、新调号 2 个升号(F#、C#);C→E 是 +4、4 个升号;C→F 是 +5、1 个降号(Bb)。
- **变音记号处理**:临时升降号随同音级平移(升 7 级音在 G 小调中是 F#,在 F 小调中平移为 E♮,Dolmetsch 第 19 课有此实例);调内音按新调号记,调外音保留临时记号。

### 2.2 半音阶口琴:换琴 vs 滑键直吹

- **换一支 D/E/F 调琴**:半音阶口琴在多个调性都有量产(Hohner 官方 CX-12/Super Chromonica 可用调性列表:"Keys: F, E, Eb, D, C, B, Bb, A, G, LC",见 1.1 两处链接)。换成 D 调琴后,原 C 调指法(孔位/吹吸/滑键组合)**完全不变**,谱面只需整体改写调号与音名——这是"换琴照吹"方案,对演奏者最友好,但用户要买多支琴。
- **同一支 C 调琴滑键直吹**:Pat Missin 官方 FAQ 原文:"As it has all 12 notes of the Western scale in each octave, it is possible to play a tune in any key using a single chromatic harmonica"(https://www.patmissin.com/ffaq/q22.html)——C 调半音阶琴可以吹任何调,这是本项目"基准乐器= C 调半音阶"的可行性根基。此时 D 调谱 = 把 C 调谱每音 +2 半音重新映射到滑键组合(例如原 F 变 G,原 B 变 C#= 滑键+吹 C)。缺点:滑键频率高、乐句可能更绕;Pat Missin 还提醒某些调性在特定琴上有演奏优势(legato 连奏、和弦可行性,如 C 调琴吹不出 E+A 双音但 G/A 调琴可以),所以"转换结果"最好同时给出"音名谱"与"该用哪支琴更顺"的建议。
- **工程结论**:转调功能 = 纯半音平移(输入音名列表 → 输出音名列表 + 目标调号),再叠加"映射到 C 调琴滑键组合"或"直接输出 D/E/F 调琴照吹谱"两种选项。前者需要 12 孔半音阶的完整音位表(孔×吹吸×滑键),后者只需要改调号。

### 2.3 十孔口琴:"位置/position"理论(把位)

- 十孔口琴的调性选择不靠转调,靠"把位"与"换琴":
  - **第 1 把位(Straight Harp,吹音起)**:C 调琴吹 C 调;音阶从 4 孔吹起(Lee Oskar 官方:"1st Position… use a C Major Diatonic to play in key of C; or use an A Major Diatonic to play in key of A"——琴调 = 调性)。
  - **第 2 把位(Cross Harp,吸音起)**:C 调琴吹 G 调(Mixolydian/Blues);音阶从 2 孔吸起("use a C Major Diatonic to play in key of G; or use an A Major Diatonic to play in key of E");90% 的现代玩家用第 2 把位(https://leeoskarharmonicas.com/ufaqs/understanding-1st-2nd-position/)。
  - 关系:第 2 把位 = 第 1 把位向上纯五度,即"C 琴吹 G、D 琴吹 A、E 琴吹 B、F 琴吹 C"——所以**十孔吹 D 调 = 用 G 调琴第 1 把位或 C 调琴第 2 把位再配合弯音**;吹 E 调 = A 调琴;吹 F 调 = Bb 调琴第 1 把位(或 C 琴第 2 把位 + 大量弯音)。
  - Lee Oskar 官方 Major Diatonic 调性选择表(18 个键:Low C…High G)与"1st/2nd position 与琴键对照"见 https://leeoskarharmonicas.com/major-diatonic-key-chart/。
- **工程结论**:十孔转调不能只平移音名,必须联动"把位 × 琴键 × 弯音"三者;推荐的做法是:给定目标调 → 枚举可选琴键/把位(如 D 调可 G 琴 1st 或 C 琴 2nd) → 逐音查音集表 → 选出"弯音最少"的方案输出。

### 2.4 复音(双簧片)口琴的调性选择

- 复音口琴(含 tremolo/octave 调音)是双簧片琴,音集 = 所在调的全音阶,吹音构成该调主三和弦("with very few exceptions, double reed harmonicas are laid out so that the blow notes form a tonic triad in the designated key… a tremolo or octave harmonica in the key of C will have the notes C, E and G as blow notes",Pat Missin《How is my double reed harmonica tuned?》,https://www.patmissin.com/ffaq/q15.html)。
- 复音口琴**没有滑键**(除极少数),也没有标准十孔式的弯音体系(双簧片弯音困难,见 Pat Missin FAQ 条目"为什么双簧片口琴不能弯音",https://www.patmissin.com/ffaq/q16.html)——所以转调**必须换琴**:D 调谱用 D 调复音、E 调谱用 E 调复音,F 调谱用 F 调复音;或用 C/G 双面琴(Wender 型)覆盖相邻调。
- 工程结论:复音口琴作为输出目标时,转调 = "换琴 + 谱面改调号",无需(也不能)做半音映射。

### 2.5 转换后的谱子如何保留原音名、如何标记

- 推荐输出两套视图:(a) **音名谱**(五线谱/MusicXML 或字母谱):保留原音名+八度(如 D4、E4),标注"目标调:原 C 调 → D 调,基准琴:12 孔 C 调半音阶 / 可选用 D 调琴照吹";临时变音按新调记谱规则书写(Dolmetsch 第 9 课:调号适用所有八度,临时记号只对本小节本音位有效,https://www.dolmetsch.com/musictheory9.htm)。(b) **tab 视图**:孔号+吹吸+滑键(半音阶)或孔号+吹吸+弯音记号(十孔),并标注所用琴键与把位。
- 转调后所有音名 +N 半音(等价于 MIDI note number 平移),这一步是确定性的,可以用音乐库(如 music21)或自写音名表校验,无需 AI。

---

## 3. 钢琴谱或吉他谱转化口琴谱的方法

### 3.1 音域映射(已核实数据)与超音域处理

| 乐器 | 音域 | 说明与来源 |
|---|---|---|
| 钢琴(88 键) | A0–C8(7¼ 个八度) | 通用标准;键盘类乐器记谱即实音(Dolmetsch 乐器音域课,https://www.dolmetsch.com/musictheory29.htm) |
| 12 孔 C 调半音阶 | C4–C7(3 个八度) | Hohner 官方:12 孔/3 八度/48 簧;Tenor C 另计(见 1.1) |
| 十孔 C 调(里希特) | C4–C7 名义音域;无弯音完整音阶仅 C5–C6(4–7 孔);实用旋律区约 C4–E6(1–8 孔) | Lee Oskar 官方(见 1.1) |
| 吉他(六弦,标准调弦) | 实音约 E2–E6,记谱比实音高八度 | Dolmetsch:"the guitar… sounds an octave below written pitch"(https://www.dolmetsch.com/musictheory29.htm) |

- **超音域处理**:钢琴谱旋律低于 C4(半音阶最低音)→ 整体上移一个或多个八度;高于 C7 → 下移。八度移调是"最简单的一类转调":所有音名保留、调号不变,仅八度改变(Dolmetsch 第 19 课:"Transposing up or down one or more octaves is the simplest form of transposition because all the notes retain their original note names. Accidentals retain the same form and the key signature is unchanged")。对十孔还要额外检查移调后八度的音集完整性(见 1.3)。
- 钢琴高音区(如 C7 以上)在半音阶上直接下移八度即可;钢琴左手低音伴奏一般不进旋律谱。

### 3.2 复音/和弦 → 口琴单音:拆解规则

钢琴谱是复音乐器(多音同时),口琴(以单音旋律为主)是单音乐器,必须做"声部减化",按优先级:

1. **保留旋律线**:通常 = 主旋律声部(人声/最高音声部或谱面标注的旋律),是转换的主体。
2. **拆和弦为琶音**:伴奏和弦可转换为琶音(把和弦音按拍序轮流吹出),或仅在和声变化点保留根音/三音作为长音。
3. **低音部取舍**:钢琴左手低音(常低于 C3)直接丢弃或上移八度并入旋律——口琴谱一般只有一条线,低音部几乎不可能保留。
4. **伴奏声部简化**:分解和弦/八度加倍/双音等一律坍缩为单音旋律 + 可选的和弦标记(如 "C、G7"),供口琴手在换气处用吹/吸和弦伴奏(十孔 1 把位可吹 CEG、2 把位可吸 GBD/GBDF,官方和弦表见 Lee Oskar《Basic Chords & Bending》:"CEG = C Major Chord (1st Position)… GBDF = G Dominant 7th (2nd Position), also known as the Blues Chord")。
- 工程结论:和弦拆解可以规则化(取最高音为旋律 + 按音高序琶音化),但"哪条线是旋律"需要启发式(音高最高/音量最强/与已知旋律轮廓匹配),建议 MVP 阶段允许用户在 UI 上点选声部。

### 3.3 吉他谱(六线谱 tab / 和弦谱)→ 口琴谱

- **六线谱(tab)**:每根线 = 一根弦 + 品位号,需要先按标准调弦(E A D G B E,记谱高八度)还原为音名,再进口琴音集映射(见 1.3/2.3)。吉他 tab 常含 hammer/pull/滑音等装饰音,建议统一转成音名序列并丢弃技巧记号。Dolmetsch 有 tab 记谱法的乐理说明(https://www.dolmetsch.com/musictheory30.htm)。
- **和弦谱(字母谱,如 C / Am / F / G)**:只有和弦名没有具体音,转换器需:按和弦名展开音集(根音/三音/五音等)→ 按小节节奏填充(整小节琶音或根音+五音)→ 匹配口琴音集。这类输入信息量最低,输出"可演奏的伴奏型"而不保证还原原曲。
- **把位限制**:吉他旋律常用 E3–E5 区(实音),与口琴舒适区 C4–C6 高度重叠,是口琴翻弹吉他曲的天然优势;吉他低音 E2–E3 需上移八度。

### 3.4 完整转换流程建议(拿到乐谱 → 口琴谱)

```
输入:MusicXML / MIDI / ABC / 图片五线谱(OMR 可选) / 吉他 tab
  │
  1. 解析出"音符流"(音名+八度+时值+声部)
  2. 声部分离:识别旋律线(默认最高声部,允许用户指定)
  3. 调性判断:读调号/音集统计;若需转调 → 半音平移 + 重写调号(第 2 章公式)
  4. 音域适配:整体八度移位进入目标琴音域;逐音检查目标琴音集
  5. tab 化:半音阶 → 孔×吹吸×滑键表;十孔 → 孔×吹吸×弯音表(缺音 → 改音/换把位/告警)
  6. 输出:音名谱(带调号/目标琴标注)+ tab 谱(带把位与琴键建议)+ 和弦标记
  7. 人工复核:把"改音点"与"弯音点"高亮列出,让用户确认
```

- 全程无需机器学习;建议用 music21(音乐分析库,内部自带调号/移调/乐器音域工具)或等价库承载步骤 2–4。

---

## 4. 乐曲识别(音频转谱)可能的风险点

### 4.1 复音转录(polyphonic transcription)的难度:单音 vs 复音

- **单音音高检测基本是已解决问题**:CREPE(纽约大学 MARL 的深度卷积音高跟踪器)官方描述即"monophonic pitch tracker"(https://github.com/marl/crepe),其论文摘要称任务为"estimating the fundamental frequency of a monophonic sound recording, also known as pitch tracking, is fundamental to audio processing",并称达到当时最优("producing state-of-the-art results, performing equally or better than pYIN",ICASSP 2018,https://arxiv.org/abs/1802.06182)。
- **复音(多音同时)转录仍是学术研究级**:MIREX(音乐信息检索评测竞赛)官方把多基频估计任务描述为:"Since F0 tracking of all sources in a complex audio mixture can be very hard, we are restricting the problem to 3 cases…"(即连评测本身都要把问题限定为帧级 F0/音符轮廓/音色跟踪三个子任务;官方任务页,https://www.music-ir.org/mirex/wiki/2020:Multiple_Fundamental_Frequency_Estimation_%26_Tracking)。商业工具官方也承认这一点:Transcribe!(第七弦软件)官网原文:"It is important to understand that Transcribe! does not attempt to do the whole job, processing an audio file and outputting musical notation or midi - this would be nice, but is a currently unsolved research problem"(https://www.seventhstring.com/xscribe/overview.html)。
- 工程含义:音频 → 口琴谱 = "转录(音频→音符)+ 映射(音符→口琴 tab)"两级误差串联;而乐谱 → 口琴谱只有映射一级。

### 4.2 混响、人声、多乐器混合、鼓点的影响;谐波混淆

- Transcribe! 官方对"频谱分析为什么不能直接出谱"的解释非常直白:用户必须自己分辨"哪些峰是实际演奏的音、哪些只是谐波、哪些是噪声和鼓这类宽带乐器造成的"("you must still use your ear and brain to decide which of the peaks in the spectrum are notes being played, which are merely harmonics, and which are just the result of noise and broad-spectrum instruments such as drums",同上)——这正是谐波混淆问题的官方表述。
- 具体风险:人声与乐器同频段时 F0 相互污染;鼓/打击乐的宽带噪声会制造伪峰;混响(echo/reverb)让音符尾音与下一音符重叠,模糊音长与起止;多乐器混音中"谁在吹主旋律"没有谱面线索,提取出的"主旋律"是统计推断,出错率随乐器数上升。
- MIREX 官方对评测数据的选择侧面印证了难度分级:基准集只包含木管五重奏独录混音、RWC 合成曲(复音度仅 1–4)、disklavier 自动钢琴录音——都是"干净可控"的场景(2020 任务页"Data"节,同上)。

### 4.3 音高检测算法(YIN / pYIN / CREPE 等)的局限

- **YIN**:经典自相关法(时域基频估计)。
- **pYIN**:概率阈值分布改进版(Matthias Mauch & Simon Dixon,"pYIN: A Fundamental Frequency Estimator Using Probabilistic Threshold Distributions",ICASSP 2014——CREPE 官方 README 引用,https://github.com/marl/crepe);CREPE 论文把 pYIN 称作当时"最优的 DSP 管线+启发式"方法("To date, the best performing techniques, such as the pYIN algorithm, are based on a combination of DSP pipelines and heuristics",arXiv:1802.06182)。pYIN 通过 HMM 平滑音高轨迹,对单音/近单音效果很好,对复音本质上仍是"每帧一个主 F0"的思路。
- **CREPE**:直接吃时域波形的 CNN,10ms 帧、360 个音高 bin(每 bin 20 音分,官方 README:https://github.com/marl/crepe);官方明确其为单音跟踪器,训练域 = 人声与乐器(MIR-1K、Bach10、RWC、MedleyDB 等),即"对它而言人声/乐器最准,复音和打击乐不在能力范围内"。
- 共同局限:**八度错误**(基频或谐波缺失时把 C5 判成 C4/C6)、**音长误差**(起止点检测)、**低音区混叠**(钢琴低音基频弱、只有稀疏谐波时 F0 估计不稳定)、**快速段落掉音**。对"生成可演奏口琴谱"而言,任何一处八度错误都会导致最终 tab 错一个孔位。

### 4.4 为什么"纯钢琴音频"仍比"乐谱"难

- 即便输入是干净的纯钢琴独奏(单乐器、无鼓、无人声),仍难在四点:
  1. **和弦识别**:钢琴天然同时多音,复音转录要逐帧输出"多个音符";basic-pitch(Spotify 官方音频转 MIDI 库)论文明确:"instrument-specific systems tend to yield improved results over instrument-agnostic methods"且"higher accuracy can be obtained when only estimating frame-wise f0 values and neglecting the harder note event detection"(即:帧级 F0 都还比"音符事件检测"容易,ICASSP 2022,https://arxiv.org/abs/2203.09893;官方仓库,https://github.com/spotify/basic-pitch)。乐谱则连音符事件都已给定,完全没有这层误差。
  2. **音长/节奏量化**:转录出的 MIDI 音符起止是连续的,需要量化到拍子;乐谱的时值已经是量化好的。
  3. **低音区混叠**:钢琴左手低频谐波稀疏,容易丢音或误判(见 4.3)。
  4. **谱面信息缺失**:乐谱里明确的主旋律/伴奏分层、强弱记号、踏板,音频里都要靠推测。
- 佐证:目前公开的最强通用系统(如 basic-pitch)官方口径是"在单乐器上效果最好"(README:"Basic pitch works best on one instrument at a time"),而钢琴专用的学术转录系统(如针对 MAESTRO 数据集的专用模型)仍是"专门系统优于通用系统"格局(同上论文摘要)。

### 4.5 现有工具与学术基准的现状(准确率量级)

| 工具/基准 | 官方定位 | 关键事实(均出自官方页面) |
|---|---|---|
| MIREX 多基频估计任务 | 学术评测竞赛 | 把复音 F0 跟踪限定为帧级 F0/音符轮廓/音色三子任务;数据含木管五重奏、RWC 合成(复音 1–4)、disklavier 钢琴(https://www.music-ir.org/mirex/wiki/2020:Multiple_Fundamental_Frequency_Estimation_%26_Tracking) |
| Sonic Visualiser | 可视化/分析/标注工具(开源) | "designed to be the first program you reach for when you want to study a music recording closely";家族中 Tony 面向"单声部独唱"(solo vocal)的音高与音符转写——即官方都把复音转写留给用户手工标注(https://www.sonicvisualiser.org/) |
| Transcribe! | 转谱辅助工具(商业) | 明确声明"自动输出谱/MIDI 是未解决的研究问题",提供慢放、EQ、频谱、note guessing(https://www.seventhstring.com/xscribe/overview.html) |
| AnthemScore | AI 自动转谱(商业) | "converts audio to sheet music using AI… ML is used to detect notes, percussion, beats, and instruments",输出 PDF/MIDI/musicXML;官方定位是"大部分工作自动完成+人工修正"(https://www.lunaverus.com/) |
| basic-pitch(Spotify) | 轻量通用复音转谱库(开源) | 支持复音、乐器无关、输出 MIDI+弯音;官方:"works best on one instrument at a time";论文:帧级准确率"仅略低于"专用系统(https://github.com/spotify/basic-pitch,https://arxiv.org/abs/2203.09893) |
| CREPE / pYIN | 单音 F0 跟踪器(开源) | 单音音高跟踪的最优水平;CREPE 优于 pYIN/SWIPE(2018);两者都不能直接做复音转谱(见 4.3) |

- 准确率量级的可靠表述:单音 F0 跟踪(干净输入下)已接近实用;复音音符级转写在干净钢琴独奏上有可用表现(基本 pitch 类系统),但**每一级误差(漏音/八度错/音长错/多乐器串扰)都会在"口琴映射"阶段被放大成错误 tab**,且全自动结果仍需人工校对(官方工具无一例外保留了强编辑/修正界面,这本身就是行业现状的注脚)。

---

## 5. 难度评估汇总

### 5.1 三条产品路径难度对比

| 维度 | 音频 → 口琴谱 | 钢琴谱 → 口琴谱 | 钢琴音频 → 口琴谱 |
|---|---|---|---|
| 输入信息确定性 | 无谱面,只有波形 | 音符/节奏/调号/声部全部给定 | 波形(音符信息需推断) |
| 核心难点 | 复音转录(研究级,见 4.1)+ 映射 | 声部分离(可启发式)+ 音域/音集适配(可规则化) | 转录(研究级)+ 映射 两级串联 |
| 误差来源 | 转录错误、谐波混淆、鼓/人声/混响污染、八度错、音长错 | 几乎无误差;仅"改音/拆和弦"这类决策性损失 | 转录误差全部保留 + 映射决策 |
| 是否需要 AI/ML | 必须(或人工标注,极慢) | 不需要(纯规则+表驱动) | 必须(转录层) |
| 实现成本/周期 | 高(模型+数据集+评测) | 低–中(解析器+查表+UI) | 高(且结果仍需人工大改) |
| 结果可靠性 | 低–中,需强人工校对 | 高(转换是确定性的,可校验) | 低–中 |
| 一句话 | 最性感,但最不工程化 | 枯燥,但确定、可迭代 | 两头不讨好 |

### 5.2 对"先做乐谱转谱工具"这条产品路径的风险与建议

**结论:路径选择正确。** 理由:(1) 口琴谱稀缺是市场缺口,而乐谱输入源充足;(2) 乐谱→口琴是"符号到符号"的确定性映射,核心难点(音域、缺音、和弦拆解)全部可规则化,不需要赌 ML 能力;(3) 音频识别的技术风险(复音转录)被完整推迟,且乐谱转谱工具跑通后,将来接"音频→MIDI"模块时只需替换输入层,架构可复用。

风险与对策:

1. **十孔缺音导致的"改音"决策**是最大的正确性风险——必须内置完整音集/弯音表并高亮所有改音点,让用户可见可改(见 1.3);MVP 建议默认输出半音阶谱(无缺音问题),十孔输出作为进阶功能。
2. **声部分离**(钢琴谱"哪条线是旋律")没有唯一答案——提供"默认最高声部 + 用户点选"双模式,避免过度承诺(见 3.2)。
3. **调性转换的 UX 陷阱**:用户说"把 C 调谱转成 D 调"存在两种语义——"让曲子变成 D 调"(音高平移)vs"让 D 调曲子用 C 调琴能吹"(音高不平移、只换把位/琴)。产品里必须把"转调"与"换琴/换把位"分成两个显式选项(见 2.2/2.3)。
4. **谱面格式覆盖**:优先支持 MusicXML/MIDI(钢琴谱与吉他谱都有海量免费源),图片 OMR(光学识别)是另一个研究级坑,应后置。
5. **人工复核流程要进产品**:任何自动转谱工具的行业共识都是"自动结果 + 编辑修正"(AnthemScore/Transcribe! 的官方产品形态即如此),把改音点/弯音点/和弦拆解点做成可编辑列表,是控制口碑风险的关键。

---

## 6. 来源清单(全部为一手来源,均已实际抓取核实)

**口琴厂商官方**
- Hohner CX-12 官方产品页(12 孔/3 八度/48 簧/solo 调音/可用调性):https://www.hohner.de/en/instruments/harmonicas/chromatic/cx12/cx-12
- Hohner Super Chromonica 官方产品页(同上规格):https://www.hohner.de/en/instruments/harmonicas/chromatic/chromonica/super-chromonica
- Lee Oskar 官方《Understanding 1st / 2nd Position》(把位理论):https://leeoskarharmonicas.com/ufaqs/understanding-1st-2nd-position/
- Lee Oskar 官方《Basic Chords & Bending》(弯音列表、和弦、1st 位置完整音阶范围):https://leeoskarharmonicas.com/ufaqs/basic-chords-bending/
- Lee Oskar 官方 Major Diatonic 调性选择表(18 键):https://leeoskarharmonicas.com/major-diatonic-key-chart/
- Lee Oskar QuickGuide 官方《Notation Layouts》(Major Diatonic 标准音列 PDF):https://leeoskarquickguide.com/notation-layouts
- Lee Oskar QuickGuide 官网(口琴与其他乐器合奏指南):https://leeoskarquickguide.com/

**口琴理论/教学一手站**
- Pat Missin 口琴理论站 FFAQ:《What are the different types of diatonic harmonica?》(Richter 排布规律):https://www.patmissin.com/ffaq/q36.html
- Pat Missin:《Why are chromatic harmonicas made in several different keys?》(12 调可吹、Tenor C/14-16 孔、legato):https://www.patmissin.com/ffaq/q22.html
- Pat Missin:《Who invented the harmonica?》(半音阶结构=两套半音相差琴+滑键):https://www.patmissin.com/ffaq/q1.html
- Pat Missin:《How is my double reed harmonica tuned?》(复音/tremolo 音集与调性):https://www.patmissin.com/ffaq/q15.html
- Pat Missin:《Tuning Schemes for the Standard Major Diatonic Harmonica》(吹/吸和弦与把位调律):https://www.patmissin.com/tunings/tun2.html
- Pat Missin 调音索引页:https://www.patmissin.com/tunings/tunings.html

**乐理一手来源**
- Dolmetsch Online 乐理教程《Transposition》(转调保音程、八度移调、变音记号处理):https://www.dolmetsch.com/musictheory19.htm
- Dolmetsch Online《Key Signatures and Accidentals》(五度圈、调号升降号顺序、变音记号规则):https://www.dolmetsch.com/musictheory9.htm
- Dolmetsch Online《Musical Instrument Ranges & Names》(吉他记谱高八度等乐器音域):https://www.dolmetsch.com/musictheory29.htm
- Dolmetsch Online 乐理索引页:https://www.dolmetsch.com/theoryindex.htm
- musictheory.net 官方课程索引(调号计算课):https://www.musictheory.net/lessons

**音频识别/转谱学术与工程一手来源**
- MIREX 官方《2020: Multiple Fundamental Frequency Estimation & Tracking》任务页(复音 F0 跟踪难度与评测数据):https://www.music-ir.org/mirex/wiki/2020:Multiple_Fundamental_Frequency_Estimation_%26_Tracking
- Spotify basic-pitch 官方仓库(复音转谱、单乐器最优):https://github.com/spotify/basic-pitch
- basic-pitch 官方论文(A Lightweight Instrument-Agnostic Model for Polyphonic Note Transcription and Multipitch Estimation,ICASSP 2022):https://arxiv.org/abs/2203.09893
- CREPE 官方仓库(单音 F0 跟踪、优于 pYIN/SWIPE):https://github.com/marl/crepe
- CREPE 官方论文(ICASSP 2018,含 pYIN 背景):https://arxiv.org/abs/1802.06182
- Sonic Visualiser 官方站(可视化/标注;Tony 面向独唱转写):https://www.sonicvisualiser.org/
- QM Vamp 插件官方文档(含 Polyphonic Transcription 插件——面向钢琴/吉他、MIREX 2007/08 参评):https://www.vamp-plugins.org/plugin-doc/qm-vamp-plugins.html
- Transcribe! 官方产品页("自动出谱是未解决的研究问题"原话):https://www.seventhstring.com/xscribe/overview.html
- AnthemScore(Lunaverus)官方站(AI 自动转谱、ML 检测音符/鼓/拍/乐器):https://www.lunaverus.com/
