# 听歌识曲与音频→乐谱自动转录（AMT）技术调研：兼评「自动转口琴谱」可行性

> 研究日期：2026-09-30
> 研究对象：音频 → 乐谱（Automatic Music Transcription, AMT）的技术原理与开源实现；同一套流程改造成「音频 → 口琴谱（harmonica tab）」的可行性评估
> 上游文档：[harmonica-tab-conversion-research.md](harmonica-tab-conversion-research.md)、[harmonica-tab-engine-spec.md](harmonica-tab-engine-spec.md)、[CONTEXT.md](CONTEXT.md)、`docs/adr/0001–0003`
> 调研方式：只引用一手来源（论文原文 arXiv/ISMIR/ICASSP/INTERSPEECH、开源项目 README/源码、官方 API 文档、厂商官方页面），关键页面均已实际抓取核实；本地仓库论断标注文件路径。

---

## TL;DR / 结论速览

1. **直接回答用户的猜想「是不是计算每一段音频和钢琴键的相似度？」——方向对了一半，术语要修正。** 传统信号处理路线确实是"逐帧把频谱与每个音高（≈钢琴键）的谐波模板求相似度"（harmonic salience / 模板匹配 / NNLS），现代深度学习路线则把这个"相似度"变成神经网络学出来的、逐帧逐音高的激活矩阵，即 **piano-roll 估计**，学名 **multipitch estimation（多基频估计）**，它是 AMT 的核心子问题而不是全部（还要 onset/offset、音符分段、量化、排版）。真正的"每一帧 × 88 个钢琴键打分"式工程实现，可在 AnthemScore 官方技术文档中看到原型：CNN 输出 88 个节点，每个节点对应一个钢琴键（[lunaverus.com/cnn](https://www.lunaverus.com/cnn)）。
2. **「听歌识曲」（Shazam 类音频指纹检索）和「音频转乐谱」（AMT）是两个完全不同的问题**：前者做的是"这段波形和数据库里哪首歌的哪个录音匹配"（时频峰值星座图 + 组合哈希检索，输出歌曲 ID，不输出音符，[Wang, ISMIR 2003](https://www.ee.columbia.edu/~dpwe/papers/Wang03-shazam.pdf)）；后者输出符号化的音符序列。市面上"传音频出钢琴谱"的产品（AnthemScore、Klangio、Moises.ai、Melodyne）全部走 AMT/音频分析路线，无一走指纹检索。
3. **AMT 流水线各阶段今天都有可用的开源实现**：特征（librosa CQT/mel）→ onset/offset（Bello 经典管线 / 神经网络回归）→ 音高（pYIN/CREPE/RMVPE 单音；NMF/谐波求和/深度 piano-roll 复音）→ 音符分段与 velocity → 节拍量化（madmom DBN）→ 谱面（music21/pretty_midi/MusicXML/Verovio）。端到端可用的开源权重：Magenta Onsets and Frames、piano_transcription_inference（Kong et al.）、Google MT3、Spotify basic-pitch（Apache-2.0 可商用）。
4. **转口琴谱可行性结论（一句话）**：「音频 → 主旋律 → 口琴 tab」完全可行且大部分映射能力本仓库已有——单音旋律（哼唱/口哨/独奏）难度低、1–2 周可出 MVP；带伴奏流行歌提取主旋律难度中等（demucs 分轨 + 主旋律提取 + 人工校对）；**全编曲转口琴谱不现实**（口琴是单音乐器，只能输出主旋律 + 和弦标记/伴奏型）。真正的新工作集中在"音频 → 量化好的单旋律音符流"这一段，即规格书第 13 章预留的 `AudioInputProvider`（[harmonica-tab-engine-spec.md](harmonica-tab-engine-spec.md) 第 13 章）。

---

## 1. 概念厘清：听歌识曲 ≠ 音频转乐谱

### 1.1 两个问题的目标完全不同

| 维度 | 听歌识曲（Audio Fingerprinting） | 音频转乐谱（AMT） |
|---|---|---|
| 输入 | 一段有噪声/压缩失真的录音片段 | 一段音乐音频 |
| 输出 | **歌曲身份**（曲目 ID + 时间偏移） | **符号序列**（音符：音高、起止、力度 → MIDI/五线谱） |
| 核心算法 | 时频峰值星座图（constellation）+ 组合哈希 + 数据库检索 | 频谱分析 / 模板匹配 / 深度学习 piano-roll → 音符事件 |
| 典型系统 | Shazam | AnthemScore、basic-pitch、MT3 |
| 是否关心音符 | 完全不关心，只关心"是否同一批峰值" | 核心就是音符 |

- Shazam 的原始论文（Avery Li-Chun Wang, *An Industrial-Strength Audio Search Algorithm*, ISMIR 2003）明确描述其做法：对音频做"combinatorially hashed time-frequency constellation analysis"，把谱峰配对哈希后去**数据库**里检索匹配，输出是"识别出哪首录音"，甚至不涉及基频与音符概念（[论文 PDF](https://www.ee.columbia.edu/~dpwe/papers/Wang03-shazam.pdf)；[ISMIR 2003 演讲稿](https://ismir2003.ismir.net/presentations/Wang.pdf)）。
- AMT 的权威定义：把声学信号转成乐谱符号表示，其子任务包括 "(multi-)pitch estimation, onset and offset detection, instrument recognition, beat and rhythm tracking, interpretation of expressive timing and dynamics, and score typesetting"（Benetos, Dixon, Duan, Ewert, *Automatic Music Transcription: An Overview*, IEEE Signal Processing Magazine, 2019，[PDF](https://webspace.eecs.qmul.ac.uk/s.e.dixon/pub/2019/BenetosDixonDuanEwert-IEEE-SPM-2019.pdf)）。
- 结论：**听歌识曲靠"检索"，转谱靠"感知"**。想"传音频出钢琴谱"，必须走 AMT，指纹检索帮不上忙。

### 1.2 市面上"传音频出钢琴谱"的产品走的是哪条路

| 产品 | 官方口径 | 技术路线 | 来源 |
|---|---|---|---|
| **AnthemScore**（Lunaverus） | "converts audio to sheet music using AI… ML is used to detect notes, percussion, beats, and instruments"，输出 PDF/MIDI/MusicXML + 强编辑界面 | **AMT（CNN）**：把频谱当图像做多标签音符检测，官方技术文档详述其 CNN 输出 88 个钢琴键节点 | [lunaverus.com](https://www.lunaverus.com/)、[ML-CNN 技术页](https://www.lunaverus.com/cnn) |
| **Klangio**（klang.io） | "AI music transcription"，按乐器分应用（Piano2Notes / Guitar2Tabs / Sing2Notes / Drum2Notes…），"Instrument-Specific AI Models"、"Polyphonic Note Detection"，导出 MusicXML/MIDI（含 quantized & unquantized）/Guitar Pro | **AMT（按乐器训练的深度模型族）**，另有 lead sheet 模式与 key 检测 | [klang.io](https://klang.io/) |
| **Moises.ai** | "Stem Separation… 27 stem types"+ Chord Finder + Lyric Transcription | **音源分离优先路线**：主打把混音拆成干声/鼓/贝斯等供练习用，不做全量乐谱转录 | [moises.ai](https://www.moises.ai/) |
| **Melodyne**（Celemony） | "Note-based audio editing… recognizes individual notes, the scales, keys and chords, the timing, the tempo"，含复音 DNA 算法 | **音频→音符分析（编辑器）**：把音频解析成可编辑音符 blob（pitch/timing/timbre），可转 MIDI，但定位是音高/时值编辑而非排谱 | [celemony.com 官方介绍](https://www.celemony.com/en/melodyne/what-is-melodyne) |

共同点：**全部是 AMT/音频分析路线**，没有一家用音频指纹；全部保留人工修正界面——这本身就是"全自动转谱仍需人审"这一行业现状的注脚（AnthemScore 官方即宣传"Usually most of the work of finding notes is done for you automatically"+ Easy correction，[lunaverus.com](https://www.lunaverus.com/)）。

### 1.3 正面回答：「计算每段音频和钢琴键的相似度」对不对？

**直觉本质正确，术语是 multipitch estimation / piano-roll 估计；传统做法确实就是模板匹配，现代深度学习把"模板"学进了网络。**

#### （a）传统信号处理：显式的"谐波模板相似度"

1. **Harmonic salience（谐波显著性）**：对每个候选基频 F0（= 每个钢琴键），计算"它的各次谐波位置上的频谱幅度加权和"作为显著性分数。Klapuri 的经典公式 `s(τ)=Σ_m g(τ,m)·|Y(f_τ,m)|` 就是字面意义上的"这段音频与该音高的谐波模板有多像"；该方法迭代地估计最显著的 F0、再把它的谐波从谱里减掉，还需要一个"复音度估计器"决定何时停止（Anssi Klapuri, *Multiple Fundamental Frequency Estimation by Summing Harmonic Amplitudes*, ISMIR 2006，[论文 PDF](https://archives.ismir.net/ismir2006/paper/000125.pdf)）。
2. **NMF 模板分解**：把频谱矩阵分解为"音高模板矩阵 × 激活矩阵"，激活矩阵就是 piano-roll 的雏形（Smaragdis & Brown, *Non-negative Matrix Factorization for Polyphonic Music Transcription*, WASPAA 2003；被后续文献公认为 NMF 用于音乐转录的开端，见 [Sigtia et al. TASLP 2016 参考文献](https://webspace.eecs.qmul.ac.uk/s.e.dixon/pub/2016/SigtiaBenetosDixon-TASLP2016-preprint.pdf)）。
3. **Chromagram / NNLS chroma**：把谐波折叠到 12 个半音求"和声色彩"，配合非负最小二乘（NNLS）模板反解出各音级强度；适合和弦/调性分析，但**丢失八度与精确时值**，只能当辅助特征（QM Vamp 插件文档中的 NNLS Chroma 插件，[vamp-plugins.org](https://www.vamp-plugins.org/plugin-doc/qm-vamp-plugins.html)；librosa 提供 `chroma_cqt` 等实现，[librosa feature 文档](https://librosa.org/doc/latest/feature_spectral.html)）。

**局限（为什么不够用）**：
- **谐波互相干扰**：不同音的谐波重叠会产生拍频与幅度失真，"note recognition algorithm needs to somehow take into account these aspects"——AnthemScore 官方技术文档以 Bb3 为例明确指出音符"不是局部化在一个区域"、"harmonics from different notes can interfere with each other"（[lunaverus.com/cnn](https://www.lunaverus.com/cnn)）。
- **复音组合爆炸 + 低频稀疏**：多音同时响时候选组合指数增长（Klapuri 靠迭代+减谱缓解，仍需复音度估计；[ISMIR 2006](https://archives.ismir.net/ismir2006/paper/000125.pdf)）；低音基频谐波稀疏、混响使尾音与下一音符重叠，都会让模板失配。
- **模板失配真实乐器**：真实录音的谐波幅度随力度/踏板/音色变化，固定模板（纯音或理想谐波）与真实谱不匹配；噪声/鼓是宽带成分，会制造伪峰（Transcribe! 官方对"哪些峰是实际音符、哪些只是谐波/噪声"的表述，[seventhstring.com](https://www.seventhstring.com/xscribe/overview.html)；本仓库上游调研 4.2 已核实）。
- 传统方法在学术评测里被专门列为独立任务（MIREX Multiple Fundamental Frequency Estimation & Tracking，[MIREX 2020 任务页](https://www.music-ir.org/mirex/wiki/2020:Multiple_Fundamental_Frequency_Estimation_%26_Tracking)）。

#### （b）现代深度学习：把"相似度"变成学习到的 piano-roll

- **输出表示没有变**：现代系统输出的仍是 frame × pitch 的激活矩阵（piano-roll）——Onsets and Frames "predicts pitch onset events and then uses those predictions to condition framewise pitch predictions"（[arXiv:1710.11153](https://arxiv.org/abs/1710.11153)）；basic-pitch "trained to jointly predict frame-wise onsets, multipitch and note activations"（[arXiv:2203.09893](https://arxiv.org/abs/2203.09893)）。所以在"输出 = 每帧每音高的响度/概率"这个意义上，用户的直觉完全对应上了——只是"相似度"由 CNN/RNN 从数据中学得，而非手工谐波模板。
- **甚至键位数都对应钢琴**：AnthemScore 的 CNN 直接把输出层设为 88 个节点（88 个钢琴键），去掉 softmax 做多标签判定，在 onset 时刻切谱的矩形块上判定"哪些键在响"，且刻意使用 CQT 类表示使"第 1 与第 2 谐波间距对所有音相同"（[lunaverus.com/cnn](https://www.lunaverus.com/cnn)）。
- **但"逐帧打分"不是全部**：AMT 还要解决 onset/offset 检测、frame→note 的分段、力度、时值量化、排版；basic-pitch 论文明确指出"higher accuracy can be obtained when only estimating frame-wise f0 values and neglecting the harder note event detection"——**帧级 multipitch 比音符事件检测容易**（[arXiv:2203.09893](https://arxiv.org/abs/2203.09893)）。
- **术语对照**：用户说的"音频帧 vs 钢琴键相似度" ≈ multipitch estimation / piano-roll estimation（帧级）；加上 onset/offset 与分段后 = note-level transcription（音符级）；再加量化与排版 = AMT 全流程（[Benetos et al. 2019](https://webspace.eecs.qmul.ac.uk/s.e.dixon/pub/2019/BenetosDixonDuanEwert-IEEE-SPM-2019.pdf)）。
- 传统模板匹配并未消亡：深度模型的输入特征（CQT/mel）和谐波聚合结构仍在显式利用谐波知识——2026 年的 Harmonica 模型（注意：这是一个转录**模型名**，与口琴乐器无关）就以"multi-depth harmonic convolution"聚合谐波信息，其 nano 版仅 26.3K 参数、帧级 F1 0.796，比 Basic Pitch 高 14.6 个百分点（[arXiv:2609.04640](https://arxiv.org/abs/2609.04640)）。

---

## 2. 完整实现流程：音频 → 乐谱的流水线

总框架采用 AMT 权威综述的子任务划分：(multi-)pitch estimation → onset/offset detection → instrument recognition → beat/rhythm tracking → 表情时值解释 → 排版（[Benetos et al., IEEE SPM 2019](https://webspace.eecs.qmul.ac.uk/s.e.dixon/pub/2019/BenetosDixonDuanEwert-IEEE-SPM-2019.pdf)）。下面按流水线阶段展开，每段给出子问题、经典算法、现代 SOTA 与可用库。

### 2.1 特征提取：STFT / CQT / log-mel

- **子问题**：把波形变成"频率随时间变化"的二维表示，让音高结构可见。
- **STFT**：线性频率轴，高频分辨率不足、低频过密；适合 onset/相位分析（Bello 经典 onset 管线即用 STFT，见 2.2）。
- **CQT（Constant-Q Transform）**：对数频率轴、每倍频程固定 bin 数，**音高轴对齐八度结构**——谐波间距在 log 轴上对所有音一致，这对"识别钢琴键"至关重要。AnthemScore 官方明确："musical note frequencies double with each octave… I instead used something closer to the constant Q transform, a constant frequency to bandwidth ratio with 4 frequency bins per note. This works well for convolutions… the distance between the 1st and 2nd harmonics… is now the same for all notes"（[lunaverus.com/cnn](https://www.lunaverus.com/cnn)）。**这就是"钢琴转录偏爱 CQT"的根本原因**：钢琴音域 7 ¼ 个八度、88 个键，log 轴让"每个键"在特征图上占据等宽条带。
- **log-mel**：语音界标准（MFCC 前端），现代深度 AMT 常用——Onsets and Frames 输入即 mel spectrogram（[arXiv:1710.11153](https://arxiv.org/abs/1710.11153)）；好处是与预训练声学模型兼容、对相位不敏感。
- **可用库**：librosa 一站式提供 `librosa.stft` / `librosa.cqt` / `librosa.feature.melspectrogram` / `librosa.feature.chroma_cqt`（[librosa API 文档](https://librosa.org/doc/latest/api/index.html)、[频谱特征页](https://librosa.org/doc/latest/feature_spectral.html)）。
- 工程建议：传统模板匹配/NMF 用 CQT；接深度模型时用该模型要求的输入（basic-pitch 内部用 22050 Hz 重采样后自取特征，[basic-pitch README](https://github.com/spotify/basic-pitch)）。

### 2.2 Onset / Offset 检测

- **子问题**：音符什么时候开始（onset）、什么时候结束（offset）。offset 显著难于 onset（延音、混响、踏板）。
- **经典管线**（Bello et al., *A Tutorial on Onset Detection in Music Signals*, IEEE TASLP 2005）：特征 → 差分得到 novelty function → 峰值拾取（peak-picking）；进阶用复数域相位检测（Bello et al. 2004）与自适应阈值；教材化的实现描述见 [FMP 教程 C6S1](https://www.audiolabs-erlangen.de/resources/MIR/FMP/C6/C6S1_OnsetDetection.html)，峰值拾取与自适应阈值见 Dixon, *Onset Detection Revisited*, DAFx 2006（[PDF](https://www.dafx.de/paper-archive/2006/papers/p_133.pdf)）。
- **onset strength**：`librosa.onset.onset_strength`（频谱通量）+ `librosa.onset.onset_detect`；**按能量谷回溯音符起点**正是 `librosa.onset.onset_backtrack` 的用途（onset 回溯到前一个能量极小值，使音符起点落在实际击键处），`onset_detect(backtrack=True)` 即封装此步（[librosa onset 文档](https://librosa.org/doc/latest/onset.html)）。
- **hysteresis（双阈值滞回）**：高阈值确认 onset、低阈值延续轨迹，抑制颤音/噪声造成的碎 onset（Dixon 2006 与 Bello 2005 均讨论阈值策略；[DAFx 2006 PDF](https://www.dafx.de/paper-archive/2006/papers/p_133.pdf)）。
- **现代做法**：onset 与 offset 都由神经网络直接预测甚至回归精确时间——Onsets and Frames 让 onset 检测器为帧级预测"把关"（"not allowing a new note to start unless the onset detector also agrees"，[arXiv:1710.11153](https://arxiv.org/abs/1710.11153)）；Kong et al. 直接回归 onset/offset 时间并解析求解精确时刻（[arXiv:2010.01815](https://arxiv.org/abs/2010.01815)）；basic-pitch 联合预测 onsets + multipitch + note activations（[arXiv:2203.09893](https://arxiv.org/abs/2203.09893)）。

### 2.3 音高估计

#### 单音（monophonic）——基本已解决

| 方法 | 原理 | 特点 | 来源 |
|---|---|---|---|
| YIN | 自相关/差分函数基频估计 | 经典 DSP，快速 | librosa `librosa.yin`（[pitch 文档](https://librosa.org/doc/latest/pitch.html)） |
| pYIN | YIN + 概率阈值分布 + HMM 平滑 | "DSP + 启发式"路线最优之一；每帧仍只输出一个 F0 | Mauch & Dixon, ICASSP 2014（CREPE 论文引述，[arXiv:1802.06182](https://arxiv.org/abs/1802.06182)）；librosa `librosa.pyin` |
| CREPE | 时域波形 → CNN，360 个音高 bin（每 bin 20 音分），10ms 帧 | 2018 年 SOTA，明确为**单音** tracker；viterbi 平滑可选 | [marl/crepe](https://github.com/marl/crepe)、[arXiv:1802.06182](https://arxiv.org/abs/1802.06182) |
| RMVPE | 深度 U-Net + GRU，直接从复音中估人声 F0 | 专治"伴奏污染"，RPA/RCA 优于 CREPE 类方法，抗噪 | Wei et al., INTERSPEECH 2023（[arXiv:2306.15412](https://arxiv.org/abs/2306.15412)、[官方实现 Dream-High/RMVPE](https://github.com/Dream-High/RMVPE)） |
| WORLD | 声码器式分解（F0 + 谱包络 + 非周期性参数） | 常用于歌声转换/合成，其 F0 估计器（DIO 等）也可单音估计 | [mmorise/World](https://github.com/mmorise/World) |

单音路线的共同局限：八度错误（基频/谐波缺失时 C5 判成 C4/C6）、快速段落掉音、滑音/vibrato 的分段难题（上游调研 4.3 已核实，[harmonica-tab-conversion-research.md](harmonica-tab-conversion-research.md)）。

#### 多音（polyphonic / multipitch）——复音转录的核心

1. **谐波显著性 + 迭代减谱**：Klapuri 2006（见 1.3(a)），加权谐波幅度和 + 复音度估计（[ISMIR 2006](https://archives.ismir.net/ismir2006/paper/000125.pdf)）。
2. **NMF / 非负稀疏编码**：谱 ≈ 模板 × 激活，激活即 piano-roll（Smaragdis & Brown 2003；Abdallah & Plumbley, ISMIR 2004，引文见 [Sigtia et al. 2016](https://webspace.eecs.qmul.ac.uk/s.e.dixon/pub/2016/SigtiaBenetosDixon-TASLP2016-preprint.pdf)）。
3. **谱图显著性图 + 最大权匹配**：逐帧构建 salience map，再在时间上做一致性匹配（Benetos et al. 2019 综述归纳的 CASA/模板混合法，[PDF](https://webspace.eecs.qmul.ac.uk/s.e.dixon/pub/2019/BenetosDixonDuanEwert-IEEE-SPM-2019.pdf)）。（注：任务书中的 "Kern" 未见于 AMT 文献，应为 Klapuri/谐波核（harmonic kernel）之误，本报告按 harmonic salience/NMF 覆盖。）
4. **CNN/CRNN piano-roll 输出（今之 SOTA）**：Onsets and Frames（卷积+循环，双目标 onset+frame）、Kong et al.（onset/offset/velocity/pedal 回归）、basic-pitch（轻量多输出）、MT3（seq2seq 事件生成）——详见 2.7。

### 2.4 音符分段（frame 概率 → note 事件）与 velocity

- **子问题**：把"每帧每音高的概率"变成"离散音符（起、止、音高、力度）"。漏检、粘连、八度错在此定型。
- **Onsets and Frames 的解码规则**是事实标准：新音符仅在 onset 检测器同帧同意时开始；音符持续由帧激活续接；另有 offset/remaining-energy 辅助终止（[arXiv:1710.11153](https://arxiv.org/abs/1710.11153)）。
- **精确时刻回归**：Kong et al. 训练时回归 onset/offset 时间、推理时解析计算精确起止，对标签不对齐鲁棒（[arXiv:2010.01815](https://arxiv.org/abs/2010.01815)）。
- **直接生成事件序列**：MT3 用 Transformer seq-to-seq 直接输出 note 事件 token（音高/起止/力度/乐器），跳过显式 piano-roll 解码（[arXiv:2111.03017](https://arxiv.org/abs/2111.03017)）。
- **velocity 估计**：Onsets and Frames "extend the model to predict relative velocities of normalized audio"（[arXiv:1710.11153](https://arxiv.org/abs/1710.11153)）；basic-pitch 的 note events 含振幅（力度）字段（[basic-pitch README](https://github.com/spotify/basic-pitch)）。
- 传统实现细节：hysteresis 双阈值控制音符起止、按能量谷对齐起音（见 2.2）。

### 2.5 节拍/速度跟踪与量化（seconds → 音符时值）

- **beat tracking**：librosa `librosa.beat.beat_track`（动态规划传统，[beat 文档](https://librosa.org/doc/latest/beat.html)）；更强的 RNN + DBN 联合拍/小节跟踪：madmom 的 `RNNBeatProcessor` + `DBNBeatTrackingProcessor` / `DBNDownBeatTracker`（Böck, Krebs, Widmer, *Joint Beat and Downbeat Tracking with Recurrent Neural Networks*, ISMIR 2016，见 [CPJKU/madmom](https://github.com/CPJKU/madmom) 源码 docstring）；最新通用拍点检测器见 [CPJKU/beat_this](https://github.com/CPJKU/beat_this)。
- **量化（quantization）**：把连续秒映射到拍网格，再把拍数离散成时值（1/1、1/2、1/4、1/8、1/16、三连音），这是"转录出的 MIDI → 可读谱"的必经步骤；music21 提供 `Stream.quantize()`（按 quarterLengthDivisors 网格吸附）与 `makeNotation`（[music21 文档](https://music21.org/music21docs/)）；pretty_midi 提供 `PrettyMIDI.get_beats()` 与 `estimate_tempo()`（[pretty_midi 文档](https://craffel.github.io/pretty-midi/)）。
- **量化错误来源**：演奏的自由速度（rubato）、人声不严格守拍、swing/三连音律动、拍号变化；Klangio 干脆同时导出 "quantized & unquantized MIDI" 两种（[klang.io FAQ](https://klang.io/)）——**保留未量化原始时值、让用户选择量化强度**是正确的工程姿势。
- 上述步骤合起来就是"beats 风格量化"：以拍网格为基准把音符起点/时值对齐到最近的合法时值格。

### 2.6 谱面生成：MIDI → MusicXML / LilyPond / ABC → 五线谱

- **MIDI 层**：pretty_midi（`PrettyMIDI` / `Instrument` / `Note(velocity, pitch, start, end)` / `write()`，[文档](https://craffel.github.io/pretty-midi/)）；本仓库自带轻量 MIDI 导出 `engine/export.py::export_midi(notes, ppq, fifths)`。
- **符号层**：music21 一库打通 MIDI/MusicXML/ABC 解析、调号、移调、chordify、导出 MusicXML（`converter.parse` / `stream.Score.write('musicxml')`，[music21 文档](https://music21.org/music21docs/)）；LilyPond 可由 music21 导出（`.ly`）再排版。
- **排版层**：Verovio（LGPL）把 MEI/MusicXML/ABC/Humdrum 实时刻成 SVG，有 JS/Python/Java/Swift/Go 绑定，适合 Web 前端渲染五线谱（[rism-digital/verovio README](https://github.com/rism-digital/verovio)）。
- **排版难点**（非格式转换而是记谱决策）：时值切分与连音线、小节归属、同音高多候选记法（C# vs Db）、调号/临时记号——都依赖 2.5 的量化正确。对口琴谱而言这层可以完全绕开：本仓库输出"音名谱 + tab 文本"，不必先出五线谱（CONTEXT.md 术语"音名谱/谱面"）。

### 2.7 端到端深度模型路线（四选一或组合）

| 项目 | 方法 / 模型输出 | 许可 | 准确率（注明数据集） | 链接 |
|---|---|---|---|---|
| **Onsets and Frames**（Magenta, ISMIR 2018） | mel → CRNN，双目标 onset + frame（piano-roll），推理时 onset 约束 frame；输出 MIDI（含 velocity） | Apache-2.0（Magenta 仓库） | 论文摘要：MAPS 上 note F1（含 offset）**相对提升 >100%**（[arXiv:1710.11153](https://arxiv.org/abs/1710.11153)）；官方 demo 页给出综合转录 F1 从 23.14 → 50.22（[magenta.withgoogle.com/onsets-frames](https://magenta.withgoogle.com/onsets-frames)）。MAPS 为钢琴录音/合成数据集，MAESTRO 为真实演奏 | 代码：[magenta/models/onsets_frames_transcription](https://github.com/magenta/magenta/tree/master/magenta/models/onsets_frames_transcription)；JS 版 @magenta/music `OnsetsAndFrames`；PyTorch 复刻 [jongwook/onsets-and-frames](https://github.com/jongwook/onsets-and-frames) |
| **piano_transcription_inference**（Kong et al.） | 高分辨率钢琴转录：回归 onset/offset/velocity/pedal 精确时刻；输出 MIDI（含踏板） | 代码开源（训练仓库 [bytedance/piano_transcription](https://github.com/bytedance/piano_transcription)，推理包 [qiuqiangkong/piano_transcription_inference](https://github.com/qiuqiangkong/piano_transcription_inference)，pip 可装，权重托管 Zenodo） | **MAESTRO（真实钢琴演奏）onset F1 96.72%**，超过 Onsets and Frames 的 94.80%；pedal onset F1 91.86%（首个基准）（[arXiv:2010.01815](https://arxiv.org/abs/2010.01815)，正式发表于 IEEE/ACM TASLP；注意常见二手引用写 "ICASSP 2021" 不准确） | `PianoTranscription(device=..., checkpoint_path=None).transcribe(audio, out.mid)` |
| **MT3**（Google, ICLR 2022） | T5 seq2seq 生成 note 事件 token 序列（多乐器、含鼓、多轨），输出多轨 MIDI | 代码开源（"not an officially supported Google product"） | 论文定位：统一多任务转录，"dramatically improving performance for low-resource instruments (such as guitar), while preserving strong performance for abundant instruments (such as piano)"（[arXiv:2111.03017](https://arxiv.org/abs/2111.03017)） | [magenta/mt3](https://github.com/magenta/mt3)（colab + 预训练权重：ISMIR 2021 钢琴版 / ICLR 2022 多乐器版） |
| **basic-pitch**（Spotify, ICASSP 2022） | 轻量网络联合预测 frame-wise onsets + multipitch + note activations，输出 MIDI（含 pitch bend）；乐器无关（含人声）、支持复音 | **Apache-2.0，可商用**（[LICENSE](https://github.com/spotify/basic-pitch/blob/main/LICENSE)） | 论文：note 估计"substantially better than a comparable baseline"，帧级精度"only marginally below those of specialized state-of-the-art AMT systems"（[arXiv:2203.09893](https://arxiv.org/abs/2203.09893)）；README："Basic pitch works best on one instrument at a time" | [spotify/basic-pitch](https://github.com/spotify/basic-pitch)；TF/CoreML/TFLite/**ONNX** 四种 runtime，`from basic_pitch.inference import predict` → `(model_output, midi_data(pretty_midi), note_events)` |
| （新）**Harmonica**（2026，投稿 ICASSP 2027） | multi-depth harmonic convolution 的仪器无关转录模型族 | arXiv 预印本 | nano 版 26.3K 参数、实时 1622 倍、帧 F1 0.796，比 Basic Pitch 高 14.6pp（开发集）（[arXiv:2609.04640](https://arxiv.org/abs/2609.04640)） | 注意与口琴乐器同名但无关 |

数据集背景：**MAESTRO** = 172 小时真实大师级钢琴演奏录音，音符标签与波形对齐精度约 3ms（[arXiv:1810.12247](https://arxiv.org/abs/1810.12247)）；引用 F1 数字时务必区分"合成/干净钢琴数据（MAPS、MAESTRO 录音棚）"与"真实流行混音"——后者无公开权威基准，各家产品均靠人工修正兜底。

### 2.8 现实难点与工程对策

1. **混响**：尾音与下一音符重叠，offset 模糊、粘连音符。对策：能量谷回溯（`librosa.onset.onset_backtrack`）、offset 回归模型、干声输入。
2. **鼓/贝斯干扰**：宽带冲击制造伪峰，低频长延音糊掉低音区。对策：分轨后转录。
3. **人声与伴奏分离——最常见的工程做法**：先用 Demucs（MIT 许可）分离 stems 再逐个转录。Demucs v4 Hybrid Transformer（HTDemucs）在 MUSDB HQ 上 SDR 9.00 dB（微调 9.20 dB），命令行 `demucs --two-stems=vocals` 或 Python `demucs.separate.main([...])`；但注意其 6 声部模型的 piano 源"not working great"（[facebookresearch/demucs README](https://github.com/facebookresearch/demucs)，仓库已归档，维护分支 [adefossez/demucs](https://github.com/adefossez/demucs)；论文 [arXiv:2211.08553](https://arxiv.org/abs/2211.08553)、[arXiv:2111.03600](https://arxiv.org/abs/2111.03600)）。这也与 basic-pitch"单乐器效果最好"的口径互相印证。
4. **复调 vs 单旋律**：全编曲复音转录错误率高（MIREX 复音 F0 任务把问题限定为三个子任务，[MIREX 2020](https://www.music-ir.org/mirex/wiki/2020:Multiple_Fundamental_Frequency_Estimation_%26_Tracking)；Transcribe! 官方直言自动出谱"is a currently unsolved research problem"，[seventhstring.com](https://www.seventhstring.com/xscribe/overview.html)）；单旋律路线（2.9）鲁棒得多。
5. **量化错误**：见 2.5；量化越狠错得越整齐，建议双输出（量化/未量化）。
6. **调号识别（key detection）**：经典 Krumhansl-Schmuckler 探针音算法——把音高分布与大小调轮廓相关，music21 的 `Stream.analyze('key')` 即其实现（含 `KrumhanslSchmuckler` / `TemperleyKostkaPayne` 等权重变体，[music21 用户手册第 15 章](https://music21.org/music21docs/usersGuide/usersGuide_15_key.html)、[analysis.discrete 文档](https://music21.org/music21docs/moduleReference/moduleAnalysisDiscrete.html)）；Klangio 等产品也把 key detection 作为卖点（[klang.io](https://klang.io/)）。

### 2.9 只要"主旋律谱"：melody extraction / lead sheet 路线

对口琴谱而言，**只需要主旋律**，这大幅降低难度：

1. **人声/主唱即旋律**：demucs 分离 vocals → 单音 F0 跟踪（CREPE / RMVPE / librosa.pyin）。RMVPE 就是为人声在复音中估 F0 而设计（[arXiv:2306.15412](https://arxiv.org/abs/2306.15412)）。
2. **predominant melody extraction**：从复音里直接提取"主旋律 F0 轨迹"是 MIR 的成熟子领域，权威综述见 Salamon, Gómez, Ellis, Richard, *Melody Extraction from Polyphonic Music Signals*, IEEE SPM 2014（[PDF](https://repositori.upf.edu/bitstreams/1864c4d1-2c39-4474-9578-4da95d30f391/download)）；代表方法 Melodia（Salamon & Gómez, IEEE TASLP 2012，基于 pitch contour 特征，[PDF](https://www.justinsalamon.com/uploads/4/3/9/4/4394963/salamongomezmelodytaslp2012.pdf)）。
3. **从钢琴/编曲轨里取旋律（启发式）**：piano-roll 上取最高声部/最强音线；本仓库 `engine/melody.py::extract_melody(score, chosen_voice)` 即"默认最高音域声部 + 用户点选"，音频路线可复用同一规则（spec 5.1，[harmonica-tab-engine-spec.md](harmonica-tab-engine-spec.md)）。
4. **Lead sheet = 旋律 + 和弦标记**：和弦识别可用 chromagram 聚类或现成模型；本仓库 `engine/melody.py::chord_labels(score, melody)` 已能把和弦标记挂到输出上。取舍：从和弦轨"提取主旋律"本质是声部分配问题，没有唯一答案——**默认启发式 + 用户点选/试听确认**是既有决策（spec D5、ADR 0003 的"不静默"原则同样适用）。

---

## 3. 「转口琴谱」可行性评估（结合本仓库已有能力）

以下本地论断均已核对源码/文档：[harmonica-tab-conversion-research.md](harmonica-tab-conversion-research.md)、[harmonica-tab-engine-spec.md](harmonica-tab-engine-spec.md)、[CONTEXT.md](CONTEXT.md)、[docs/adr/0001-transpose-vs-key-adaptation.md](docs/adr/0001-transpose-vs-key-adaptation.md)、[docs/adr/0002-ten-hole-bend-table-level.md](docs/adr/0002-ten-hole-bend-table-level.md)、[docs/adr/0003-substitution-requires-explicit-warnings.md](docs/adr/0003-substitution-requires-explicit-warnings.md)、`engine/*.py`、`frontend/src/synth/harmonica.js`。

### 3.1 口琴谱相对钢琴谱多出来的约束

1. **十孔（Richter）吹吸布局是固定音集，不是钢琴 88 键**：吹音 = 主三和弦重复、吸音 = 属七和弦扩展（`engine/tables.py` `_DIA_BLOW/_DIA_DRAW`；spec 7.1）；名义音域 C4–C7 共 3 个八度，**低音区缺半音**（C#4/D#4/F#4 等只能靠弯音或干脆不可达）。
2. **可达性 = 音高 × 技术等级**：无弯音完整大调音阶仅 4–7 孔（C5–C6）；弯音 L1（官方保底：吸 1/2/3/4/6、吹 8/9/10）/ L2（扩展标准弯音，**默认等级**，[ADR 0002](docs/adr/0002-ten-hole-bend-table-level.md)）/ L3（超吹/超吸，默认关闭）。L2 下仍有 4 个不可达音（D#4、D#5、F#5、A#6），L3 开启后仅剩 D#4、A#6（spec 7.3 汇总；`engine/tables.py`/`engine/lookup.py::lookup` 已实现该矩阵）。
3. **复音口琴更受限**：吹音 = 该调主三和弦、无滑键、无标准弯音体系，半音一律不可达，转调只能换琴（spec 第 8 章；`engine/tremolo.py`）。
4. **半音阶口琴最宽容**：12 孔 solo 调音 C4–C7 全半音恒可达，是"零改音"后端（spec 6.2；`engine/chromatic.py`）。
5. **一首歌的调必须选对琴/把位**：十孔靠"琴键 × 把位"适配调性（第 2 把位 cross harp = 上纯五度：C 琴吹 G），弯音数/改音数随组合变化；引擎已实现"枚举琴键×把位、按 0 弯音 > 弯音少 > 改音少 排序"的建议器（spec 9.3；`engine/transpose.py::suggest_key_adaptation`）。注意 [ADR 0001](docs/adr/0001-transpose-vs-key-adaptation.md)：**「转调」（+N 半音、真变调）与「换琴/换把位」（音高不变、只换指法）是两个独立功能，绝不合并**。
6. **缺音处理必须显式告警**：四级决策链（八度移位 → 换把位/换琴建议 → 改音 → 硬告警），改音必须进高亮列表、绝不静默替换（[ADR 0003](docs/adr/0003-substitution-requires-explicit-warnings.md)；`engine/diatonic.py::finish` 产出 SubstitutionPoint/BendPoint）。
7. **口琴是单音乐器**：和弦/复音输入必须"拆解"（琶音化/坍缩为最高音/根音长音 + 和弦标记），这是既有拆解点机制（spec 5.1、3.2）。

**含义**：音频→口琴谱 = 误差串联两级——转录误差（第 2 章）+ 映射决策（本章）；而乐谱→口琴谱只有后者。每一处转录错误（尤其八度错误）都会在映射阶段变成"错一个孔位"的 tab。

### 3.2 合理架构：音频 → 主旋律 → 量化 → 调性/选琴 → 查表 tab → 告警

```
音频文件
  │  [新做] demucs 分轨（可选，混音输入时）：--two-stems=vocals
  │  [新做] 主旋律音符提取：basic-pitch / CREPE / RMVPE / melody extraction → 未量化 Note 流
  │  [新做] 节奏量化：beat tracking（madmom/librosa）+ 时值吸附（music21 quantize）
  │  [新做] 调性检测：music21 analyze('key')（Krumhansl-Schmuckler）→ fifths/mode
  ▼
Score（engine/model.py：Score/Voice/Note，start/duration 以拍为单位）★既有数据模型
  │  [现成] engine/pipeline.py::convert_score(score, Options(...))
  │     ├─ extract_melody（旋律线；音频路线 = 提取出的主旋律，通常单声部）
  │     ├─ 转调 / 换琴建议：transpose.suggest_key_adaptation（ADR 0001 双功能）
  │     ├─ 查表：chromatic/diatonic/tremolo.convert + lookup.lookup（L1/L2/L3，ADR 0002）
  │     ├─ 缺音四级决策链 → SubstitutionPoint/BendPoint/DecompositionPoint（ADR 0003）
  │     └─ verify（不变式 I1–I4）→ ConversionResult（tabs/note_names/告警/建议）
  ▼
[现成] 前端播放合成：frontend/src/synth/harmonica.js（buildTimeline/scheduleNote/midiToFreq）
       + AudioPage.vue 占位页（"音频 → 口琴谱 / 功能规划中"）替换为真实上传流
```

| 环节 | 状态 | 依据 |
|---|---|---|
| MusicXML/MIDI/ABC → tab 映射、三张可达性矩阵、弯音表、改音/换把位决策链、告警高亮、不变式校验 | **现成**（确定性、表驱动） | `engine/pipeline.py`、`engine/tables.py`、`engine/lookup.py`、`engine/diatonic.py`、`engine/verify.py` |
| 音名谱/tab 记法、简谱（number tab）、MIDI 导出、tab 反解析 | **现成** | `engine/export.py::export_midi`、`engine/numbertab.py::number_tokens`、`engine/tabparse.py::parse_tab` |
| 口琴合成预览 | **现成** | `frontend/src/synth/harmonica.js`（`buildTimeline(melody, tempo, variant)`、`scheduleNote(ctx, evt)`、`midiToFreq(midi)`） |
| `AudioInputProvider`（音频→Score）接口位 | **已预留未实现** | spec 13：`InputProvider { parse(source): Score }`，管线其余 6 步复用；`AudioPage.vue` 界面已占位 |
| 分轨（demucs）、单音/主旋律 F0 与音符提取、量化、key detection 接线 | **需新做**（但全部有成熟开源件，见 2.x） | 无本地实现 |
| **硬难点**：① 转录八度/时值错误直接变成错误 tab；② 旋律含口琴吹不出的音（如流行歌里大量 F#5/D#5 走向）——处理路径已定（移调/换琴把位/改音/硬告警四级链，ADR 0001/0003）但用户体验取决于转录干净程度；③ 量化错误使节奏 tab 不可信；④ "哪条线是旋律"在器乐曲中无唯一答案 | 部分可规则化兜底 | spec 5.5、ADR 0003 |

与既有产品的差异化：坊间已有业余级"音频/MIDI→口琴 tab"工具（如 Harp2Tab 手机应用、ABC Transcription Tools 的自动十孔 tab 生成，[harmonica.com 论坛发布帖](https://forum.harmonica.com/t/automatic-generation-of-harmonica-tab-in-my-free-abc-transcription-tools/26364)），但公开信息显示它们要么只做"单音吹奏实时识别"、要么只做符号→tab；**本仓库的完整可达性矩阵 + 换琴/把位建议 + 显式改音告警链（ADR 0002/0003）是差异化价值所在**，音频侧只需把输入层做对。

### 3.3 可行性分级

| 级别 | 场景 | 难度 | 结论 | 估计工作量 | 推荐工具链 |
|---|---|---|---|---|---|
| **L1** | 单音旋律：哼唱、口哨、独奏乐器（口琴/长笛/吉他单音）→ 口琴谱 | **低** | **完全可行**，MVP 首选 | 1–2 周（接入 + 量化 + 联调） | `librosa.pyin` 或 CREPE（`crepe.predict(audio, sr, viterbi=True)`）或 basic-pitch（单音输入）→ madmom beat → music21 quantize → `engine.pipeline.convert_score` |
| **L2** | 带伴奏的流行歌 → 主旋律口琴谱 | **中** | **可行，产品价值最高**；输出"骨架可用 + 高亮复核点"，必须保留人工校对（行业通例） | 3–6 周（分轨 + 旋律提取 + 校对 UI 接线） | demucs `--two-stems=vocals` → RMVPE/basic-pitch → 旋律分段（丢弃低置信段并标注）→ quantize → key detection → `suggest_key_adaptation` + `diatonic.convert` |
| **L3** | 全编曲 → 口琴谱 | **不现实** | 口琴是单音乐器：复音转录本身研究级，且映射必然有损。**改做"主旋律 + 和弦标记/吹吸伴奏型"**（拆解点机制已支持），或按乐器分轨各出一份旋律谱 | 若硬做 = 数月且口碑风险高（静默改音的正确性风险，ADR 0003） | MT3/多轨转录仅作参考实现，不建议 |

### 3.4 推荐 MVP 实现路线（Python，具体库与 API）

```python
# ① 分轨（混音输入时）：demucs（MIT）——把人声/主奏与鼓贝斯分开
#    CLI: python -m demucs --two-stems=vocals -n htdemucs song.mp3
#    Python: import demucs.separate; demucs.separate.main(["--two-stems", "vocals", "-n", "htdemucs", path])
#    来源: https://github.com/facebookresearch/demucs

# ② 音符提取（三选一；单音输入直接跳过①）
from basic_pitch.inference import predict                     # Apache-2.0
model_output, midi_data, note_events = predict("vocals.wav")  # midi_data: pretty_midi.PrettyMIDI
# 或单音路线：import crepe; time, freq, conf, act = crepe.predict(y, sr, viterbi=True)
# 或人声稳健路线（复音伴奏残留时）：RMVPE, https://github.com/Dream-High/RMVPE
# 来源: https://github.com/spotify/basic-pitch

# ③ 量化 + 调性
import pretty_midi, music21
beats = midi_data.get_beats()                # 节拍网格（pretty_midi）
s = music21.converter.parse("melody.mid")    # 或手工构造 stream
s.quantize(quarterLengthDivisors=(4, 3), inplace=True)   # 时值吸附（含三连音）
key = s.analyze("key")                       # Krumhansl-Schmuckler key detection
# 来源: https://craffel.github.io/pretty-midi/ 、https://music21.org/music21docs/

# ④ 构造本仓库 Score 并转换（音频路线 = 单声部旋律）
from engine.model import Note, Voice, Score
from engine.pipeline import Options, convert_score
melody = [Note(midi=n.pitch, start=n.offset, duration=n.quarterLength) for n in s.flatten().notes]
score = Score(title="audio", fifths=key.sharps, mode=key.mode, voices=[Voice(name="melody", notes=melody)])
result = convert_score(score, Options(backend="diatonic", bend_level="L2",
                                      suggest_adaptation=True))   # ADR 0002 默认 L2
# result.tabs / result.note_names / result.bends / result.substitutions / result.suggestions
# 换琴建议细粒度调用：engine.transpose.suggest_key_adaptation(melody, "L2", False, fifths, mode)
# 逐音查表调试：engine.lookup.lookup(midi, "diatonic", bend_level="L2")
# 不变式校验：engine.verify.verify(result, original_midis)

# ⑤ 导出与试听
from engine.export import export_midi
export_midi(result.melody, ppq=480, fifths=result.fifths_out)
# 前端合成：frontend/src/synth/harmonica.js
#   buildTimeline(melody, tempo, variant='chromatic'|...) → scheduleNote(ctx, evt) / midiToFreq(midi)
```

MVP 范围建议：**先做 L1（单音）**打通 `AudioInputProvider`（实现 spec 13 的 `parse(音频): Score`，替换 `AudioPage.vue` 占位），旋律输入单声部后 `extract_melody` 直接短路；L2 再加分轨与置信度标注。产品文案上明确"自动结果 + 高亮复核点"（改音/弯音/低置信段），与 [ADR 0003](docs/adr/0003-substitution-requires-explicit-warnings.md) 的信任模型一致。

---

## 来源清单

### 论文（一手）
- Wang, A. L.-C. *An Industrial-Strength Audio Search Algorithm*（Shazam 指纹检索）, ISMIR 2003: https://www.ee.columbia.edu/~dpwe/papers/Wang03-shazam.pdf ；演讲稿: https://ismir2003.ismir.net/presentations/Wang.pdf
- Benetos, Dixon, Duan, Ewert. *Automatic Music Transcription: An Overview*, IEEE Signal Processing Magazine, 2019: https://webspace.eecs.qmul.ac.uk/s.e.dixon/pub/2019/BenetosDixonDuanEwert-IEEE-SPM-2019.pdf
- Bello et al. *A Tutorial on Onset Detection in Music Signals*, IEEE TASLP 2005（教材化描述见 FMP C6S1）: https://www.audiolabs-erlangen.de/resources/MIR/FMP/C6/C6S1_OnsetDetection.html
- Dixon. *Onset Detection Revisited*, DAFx 2006: https://www.dafx.de/paper-archive/2006/papers/p_133.pdf
- Klapuri. *Multiple Fundamental Frequency Estimation by Summing Harmonic Amplitudes*, ISMIR 2006: https://archives.ismir.net/ismir2006/paper/000125.pdf
- Hawthorne et al. *Onsets and Frames: Dual-Objective Piano Transcription*, ISMIR 2018: https://arxiv.org/abs/1710.11153
- Hawthorne et al. *Enabling Factorized Piano Music Modeling and Generation with the MAESTRO Dataset*, ISMIR 2018: https://arxiv.org/abs/1810.12247
- Kong, Li, Song, Wan, Wang. *High-resolution Piano Transcription with Pedals by Regressing Onset and Offset Times*（IEEE/ACM TASLP）: https://arxiv.org/abs/2010.01815
- Gardner et al. *MT3: Multi-Task Multitrack Music Transcription*, ICLR 2022: https://arxiv.org/abs/2111.03017
- Bittner et al. *A Lightweight Instrument-Agnostic Model for Polyphonic Note Transcription and Multipitch Estimation*（basic-pitch）, ICASSP 2022: https://arxiv.org/abs/2203.09893
- Kim et al. *CREPE: Pitch Estimation in Monophonic Audio*, ICASSP 2018: https://arxiv.org/abs/1802.06182
- Wei et al. *RMVPE: A Robust Model for Vocal Pitch Estimation in Polyphonic Music*, INTERSPEECH 2023: https://arxiv.org/abs/2306.15412
- Rouard, Massa, Défossez. *Hybrid Transformers for Music Source Separation*（HTDemucs）, ICASSP 2023: https://arxiv.org/abs/2211.08553 ；Défossez. *Hybrid Spectrogram and Waveform Source Separation*（Hybrid Demucs）: https://arxiv.org/abs/2111.03600
- Salamon, Gómez, Ellis, Richard. *Melody Extraction from Polyphonic Music Signals*, IEEE SPM 2014: https://repositori.upf.edu/bitstreams/1864c4d1-2c39-4474-9578-4da95d30f391/download ；Salamon & Gómez, IEEE TASLP 2012: https://www.justinsalamon.com/uploads/4/3/9/4/4394963/salamongomezmelodytaslp2012.pdf
- Böck, Krebs, Widmer. *Joint Beat and Downbeat Tracking with Recurrent Neural Networks*, ISMIR 2016（madmom 文档内引用）: https://github.com/CPJKU/madmom
- Smaragdis & Brown. *Non-negative Matrix Factorization for Polyphonic Music Transcription*, WASPAA 2003（引文出处见）: https://webspace.eecs.qmul.ac.uk/s.e.dixon/pub/2016/SigtiaBenetosDixon-TASLP2016-preprint.pdf
- Ou et al. *Harmonica: Accurate and Lightweight Instrument-Agnostic Music Transcription*（模型名，与口琴无关）, 2026: https://arxiv.org/abs/2609.04640

### 开源项目（一手 README/源码）
- Spotify basic-pitch（Apache-2.0，可商用，ONNX/TFLite/CoreML/TF）: https://github.com/spotify/basic-pitch
- Magenta Onsets and Frames 实现: https://github.com/magenta/magenta/tree/master/magenta/models/onsets_frames_transcription ；官方 demo: https://magenta.withgoogle.com/onsets-frames ；JS 版: https://magenta.github.io/magenta-js/music/classes/_transcription_model_.onsetsandframes.html ；PyTorch 复刻: https://github.com/jongwook/onsets-and-frames
- piano_transcription_inference（pip 包 + Zenodo 权重）: https://github.com/qiuqiangkong/piano_transcription_inference ；训练代码: https://github.com/bytedance/piano_transcription
- Google MT3（T5X）: https://github.com/magenta/mt3
- Demucs / HTDemucs（MIT；已归档，维护分支 adefossez/demucs）: https://github.com/facebookresearch/demucs
- librosa: https://librosa.org/doc/latest/ ；API 索引: https://librosa.org/doc/latest/api/index.html （core/spectral、feature、pitch、onset、beat、decompose）
- pretty_midi: https://craffel.github.io/pretty-midi/
- music21: https://music21.org/music21docs/ （key 分析: usersGuide_15_key.html、moduleAnalysisDiscrete.html）
- madmom（拍/小节跟踪）: https://github.com/CPJKU/madmom ；beat_this: https://github.com/CPJKU/beat_this
- CREPE: https://github.com/marl/crepe ；RMVPE: https://github.com/Dream-High/RMVPE ；WORLD: https://github.com/mmorise/World
- Verovio（LGPL，MusicXML/MEI/ABC→SVG）: https://github.com/rism-digital/verovio
- QM Vamp 插件（NNLS Chroma 等）: https://www.vamp-plugins.org/plugin-doc/qm-vamp-plugins.html

### 官方产品/文档
- AnthemScore 官方站与 CNN 技术页: https://www.lunaverus.com/ 、https://www.lunaverus.com/cnn
- Klangio 官方站: https://klang.io/
- Moises.ai 官方站: https://www.moises.ai/
- Celemony Melodyne 官方介绍: https://www.celemony.com/en/melodyne/what-is-melodyne
- Transcribe! 官方（"自动出谱是未解决的研究问题"）: https://www.seventhstring.com/xscribe/overview.html
- MIREX 多基频估计任务页: https://www.music-ir.org/mirex/wiki/2020:Multiple_Fundamental_Frequency_Estimation_%26_Tracking
- 现有口琴 tab 工具旁证（非论文）: https://forum.harmonica.com/t/automatic-generation-of-harmonica-tab-in-my-free-abc-transcription-tools/26364

### 本地仓库文件
- [harmonica-tab-conversion-research.md](harmonica-tab-conversion-research.md)（上游乐理调研：十孔/半音阶/复音音集、弯音、把位、复音转录难度）
- [harmonica-tab-engine-spec.md](harmonica-tab-engine-spec.md)（工程规格：7 步管线、三张可达性矩阵、缺音四级决策链、第 13 章 AudioInputProvider 预留）
- [CONTEXT.md](CONTEXT.md)（术语：目标后端、转调 vs 换琴/换把位、可达性矩阵、技术等级、改音点/弯音点/拆解点）
- [docs/adr/0001-transpose-vs-key-adaptation.md](docs/adr/0001-transpose-vs-key-adaptation.md)、[docs/adr/0002-ten-hole-bend-table-level.md](docs/adr/0002-ten-hole-bend-table-level.md)、[docs/adr/0003-substitution-requires-explicit-warnings.md](docs/adr/0003-substitution-requires-explicit-warnings.md)
- `engine/pipeline.py`（`Options`/`ConversionResult`/`convert`/`convert_score`）、`engine/model.py`（`Note`/`Voice`/`Score`/`BendPoint`/`SubstitutionPoint`/`DecompositionPoint`）、`engine/tables.py`（三后端音集/弯音表）、`engine/lookup.py`（`lookup`/`which_level`）、`engine/diatonic.py`、`engine/chromatic.py`、`engine/tremolo.py`、`engine/melody.py`（`extract_melody`/`chord_labels`）、`engine/transpose.py`（`suggest_key_adaptation`）、`engine/export.py`（`export_midi`）、`engine/verify.py`、`engine/numbertab.py`、`engine/tabparse.py`
- `frontend/src/synth/harmonica.js`（`buildTimeline`/`scheduleNote`/`midiToFreq`）、`frontend/src/pages/AudioPage.vue`（音频栏目占位）


