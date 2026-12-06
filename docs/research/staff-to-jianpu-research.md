# 五线谱图片 → 数字简谱：可行性与现有方案调研

> 调研日期：2026-09-30。方法：以 websearch/webfetch 为主追一手来源（论文 PDF、官方文档、仓库 README、官方产品页），PDF 论文用 pypdf 提取全文核对数字。凡本次未查到公开量化数据的，明确标注"未找到公开量化数据"；凡属推理/经验判断而非来源原文的，标注【推断】。

---

## 摘要（TL;DR）

1. **通用多模态大模型（GPT-4V/4o/Gemini/Claude）当前不能可靠地做符号级乐谱识别（OMR）**。三个独立 benchmark 给出一致结论：WoRMS 2024 论文（GPT-4V/Gemini/Llama 3.2/Mistral/Claude 3.5 全部无法转谱）[S3]；NOTA（NAACL 2025，17 个 MLLM）中最好的 Gemini 音乐信息抽取率仅 **33.34%**，GPT-4V 的"单位音长"字段仅 **1.35%** [S1]；MusiXQA（2025）中 GPT-4o 在 OMR 任务上的 GPT 判分正确率仅 **4.0%**（加 RAG+OMR 辅助也只到 8.4%）[S2]。2026 年 Alicante 组的最新评测（GPT-5 / Claude Sonnet 4.6 / Gemini 3.1 Pro 等）结论仍是"通用 VLM 尚未准备好接管乐谱理解" [S4]。
2. **专业 OMR（Audiveris / homr / oemer / 商业工具）在干净印刷谱上可用，在扫描/历史/复杂谱上错误率很高**：SMTNeXt 论文实测 Audiveris 符号错误率（SER）94.6%（Mozarteum 扫描钢琴谱）、PhotoScore 70.3%、SoundSlice 34.5% [S5]。Audiveris 官方手册自称"识别精度离完美还很远"，只支持 CWMN 印刷谱 [S6]。
3. **"图片 → 简谱"已有现成开源实现**：SumisoraOMR（2026-09 仍活跃）= Audiveris（PDF）/ homr（照片）→ MusicXML → 简谱 PDF，含简谱编辑器与移调器，路线与"专业 OMR + 确定性转换"完全一致 [S13]。MusicXML→简谱的确定性转换器也有多个（musicxml_to_jianpu、mxml2jp、jianpu-ly、OSMD Jianpu 模式、MuseScore 插件）[S14][S15][S16][S17]。
4. **结构化输出（JSON schema）解决的是"格式合法性"，不解决"识别正确性"**，且有实证表明冗长 JSON 格式 token 会稀释内容 token、拉低识别准确率（MusiXQA 中 JSON 版模型 OMR 正确率 9.2% vs 紧凑记号 kern+ 版 68.4%）[S2]。约束解码（OpenAI Structured Outputs）保证 schema 合规，但不保证字段值正确 [S19][S20]。
5. **推荐路线：B 为主（图片 → Audiveris/homr → MusicXML → 已有引擎 → numbertab/简谱渲染）+ C 兜底（LLM 只做逐小节校对/补漏/lowConf 标注，不承担全量识别）**。用户引擎已有 MusicXML/MIDI/ABC 解析与 numbertab 生成，MusicXML 输入路径是零新增风险；LLM 保留在"纠错、置信度标注、拆解点建议"这些它相对擅长的环节。

---

## 方法与来源

- 检索通道：websearch + webfetch（2026-09-30 当日执行），关键词覆盖 "OMR benchmark GPT-4V/Gemini/Claude"、"MusiXQA / NOTA / WoRMS"、"Audiveris/oemer/homr"、"jianpu / 简谱 / numbered notation"、"MuseScore PDF import"、"structured outputs" 等。
- 一手核对：以下 PDF 已下载并用 pypdf 提取全文核对数字，非仅看摘要/二手报道：
  - WoRMS 2024 论文集（arXiv:2411.15741，pp.4–6 "Can multimodal large language models read music score images?"）[S3]
  - NOTA（ACL Anthology 2025.findings-naacl.399.pdf，Table 1/2/3）[S1]
  - SMTNeXt / Sheet Music Transformer++（arXiv:2405.12105，Table 6 工具对比）[S5]
  - MusiXQA（arXiv:2506.23009v3，Table 1/2）[S2]
- 官方文档/README：Audiveris Handbook [S6]、oemer README [S7]、homr [S8]、musescore/omr_benchmark [S9]、music21 文档 [S12]、SumisoraOMR README [S13]、musicxml_to_jianpu README [S14]、OpenAI Structured Outputs [S19]、Gemini media_resolution [S21]。
- 局限：部分商业工具（PlayScore/PhotoScore/SmartScore/ScanScore）无第三方严格基准，只有厂商宣传与媒体评测，已分开标注；中文商业简谱软件（雅乐简谱/作曲大师/JP-Word/番茄简谱）仅有官网与媒体条目，无公开准确率测试；"切图 vs 整页"识别差异**未找到公开的同题对照量化数据**（见 §1.4）。

---

## 问题 1：多模态大模型做乐谱识别靠不靠谱？

### 1.1 有量化数据的 benchmark（关键数字均经 PDF 全文核对）

| Benchmark | 模型 | 任务 | 结果 | 来源 |
|---|---|---|---|---|
| **NOTA**（NAACL 2025 Findings，17 个 MLLM） | Gemini-pro-vision（最好） | 音乐信息抽取（Title/Author/Key/Unit-Note-Length/Meter） | 平均 **33.34%** | [S1] |
| 同上 | GPT-4V | 同上 | 平均 33.33%（Key 11.02%、**Unit Note Length 1.35%**、Meter 27.54%、Title 77.95%、Author 82.24%） | [S1] |
| 同上 | NotaGPT-7B（专训） | 同上 | 平均 **67.84%**（Key 80.45%、L 85.26%、M 83.08%） | [S1] |
| **MusiXQA**（2025，9,600 页合成谱 + 13 万 QA） | GPT-4o | OMR 任务（指定小节/谱表输出音高+时值） | GPT 判分正确率 **4.0%**（PNLS 42.0） | [S2] |
| 同上 | GPT-4o + RAG + OMR 辅助 | 同上 | **8.4%**（提升有限；OMR 提示反而成为干扰） | [S2] |
| 同上 | Phi-3-MusiX（kern+ 专训） | 同上 | **68.4%**（比最强 GPT-4o 基线高约 8 倍） | [S2] |
| 同上 | GPT-4o | OCR 类（标题/速度/拍号/和弦名） | 68.9%（"读文字"远好于"读音符"） | [S2] |
| **WoRMS 2024**（定性，3 种纹理×5 模型） | GPT-4V / Gemini / Llama 3.2 / Mistral 7B / Claude 3.5 | 转谱（转成 MusicXML/ABC） | **全部失败**（"unable to transcribe the music notation into any symbolic format"）；唯 vocal 例子能转对歌词 | [S3] |
| 同上 | 同上 | 调性判断 / 织体分类 | 大多正确（Q3/Q4 以 ✓/∼ 为主） | [S3] |
| 同上 | 同上 | 曲目识别 | 多数失败；唯 vocal 例子靠**歌词文本**认出 "My Way"，说明模型依赖文字而非音符 | [S3] |
| **JDI 2026 海报**（Alicante 组，2026） | GPT-5 / Claude Sonnet 4.6 / Gemini 3.1 Pro / Qwen3 / Kimi K2 | 从记号识别到符号转写（kern/ABC/MusicXML） | "perform poorly in tasks that require both vision and music understanding… not yet ready to take over sheet music understanding" | [S4] |
| **Music I Care About**（arXiv:2607.06015，音乐感知综合基准） | Gemini 3.1 Pro / 3.1 FL / 2.5 FL 等 8 个 | 图像（谱面）模态问答 | 图像模态正确率 27–35%（明显低于 ABC 文本模态的 47–75%） | [S22] |

**结论**：通用 VLM 能做"调号/拍号/织体/曲名（靠文字）"这类粗粒度判断，但**符号级转写（音高+时值+节奏）在 2024–2026 的所有公开评测中都处于不可用水平**（33% 信息抽取、4% OMR 正确率）。专训小模型（NotaGPT-7B、Phi-3-MusiX）能到 60–68%，但这不是通用 API 调用能达到的。

### 1.2 已知失败模式（有据可查的部分）

- **时值/音长最差**：GPT-4V 在 NOTA 的 Unit Note Length 抽取仅 1.35% [S1]。MusiXQA 中模型输出"格式像对、音符内容错"（well-formatted but musically incorrect）[S2]。→ 对应用户 schema 里的 `beats/dot` 字段是高危区。
- **音高/调号不稳**：GPT-4V Key 11.02% [S1]；非正式测评（Yennie Jun "Can AI read music?"）中 GPT/Gemini/Claude 连《月光》《野蜂飞舞》开头音符都答错，且对带临时记号音符特别弱 [S23]（**二手/博客来源，仅供参考**）。
- **幻觉式"合理输出"**：MusiXQA 明确观察到模型预测错和弦根音却补上正确的 "major/minor" 后缀；PNLS 字符串指标被格式模仿虚高（~0.74）而语义判分很低 [S2]。→ 说明"逐小节拍数自检"这种**程序内校验是必要的**，但校验通过≠内容正确。
- **多声部/复杂纹理**：WoRMS 2024 里 pianoform 例几乎全 × [S3]；Dorico 论坛用户反馈 PlayScore 在多谱表系统上"pear-shaped"、钢琴复调常失败 [S25]（用户反馈，非基准）。
- **依赖文字而非音乐**：vocal 例子被认出全靠歌词 [S3]。→ 岳人の歌这类"人声+钢琴"谱，模型可能"认出歌"但照样转错音符。
- **连线/符尾/附点/休止符**：本次**未找到按符号类别的 LLM 错误率公开量化数据**（NOTA/MusiXQA 未按符号类别拆分）；SMB 基准（ISMIR 2025）提出的 OMR-NED 指标可做逐元素错误分析，但其基线是传统 OMR 模型而非 LLM [S10]。【推断】从"时值抽取 1.35%""OMR 4%"看，beam 分组、附点、tie 这类依赖二维结构的记号大概率是重灾区，但需自测确认。

### 1.3 结构化输出（JSON schema / 约束解码）的影响

- **保证格式、不保证正确**：OpenAI Structured Outputs 保证输出符合 JSON Schema（不会缺 key、不会幻觉非法 enum），但官方文档从未声称提升"识别正确率" [S19]；JSON mode 只保证是合法 JSON，不保证符合 schema [S20]。
- **有证据表明 JSON 会拉低识别内容质量**：MusiXQA 微调实验中，JSON 表示 vs 紧凑 kern+ 表示，OMR 任务正确率 **9.2% vs 68.4%**。作者归因：JSON 里格式 token（括号、引号、key 名）远多于内容 token（音高/时值），模型过早收敛到"复述结构"而不学识别 [S2]。
- **约束解码的副作用**：约束解码限制了模型"先想再答"，复杂推理任务上可能降低准确率（Schema-Guided Reasoning 提出缓解）[S24]（工程界观察，非同行评审）。
- **对用户方案的含义**【推断】：`{d,acc,oct,beats,dot,beam,tie,type,lowConf}` 这种紧凑 schema 是**对的方向**（比 verbose JSON 好），temperature=0 + 只输出 JSON + schema 约束能消灭"格式坏掉"这类错误；但"音符认错"类错误不受 schema 影响，只能靠校对（拍数自检、lowConf、与 OMR 结果交叉验证）兜住。

### 1.4 长谱/整页 vs 切图：有没有实证？

- **未找到公开的同题对照量化数据**（同一模型、同一谱、整页 vs 切图的准确率对比）。
- 相关证据：
  - MusiXQA 的做法是**逐小节提问**（每问覆盖一个小节），整页（约 20 小节）串行问完约 20–30 秒；作者未报告整页直读的对照 [S2]。
  - Paligemma2 因 448×448 低分辨率图像编码器"看不到小符号"而 OCR 表现差；Phi-3-V 把高分辨率图切成 336×336 块编码反而更好 [S2]。→ **模型内部的图像分辨率/tile 机制直接决定小符号可见性**。
  - Gemini API 的 `media_resolution` 官方文档：低分辨率（280 token/图）到 ultra_high（2240 token/图）直接决定细节质量；内部 tile 短边约 768–1024px 封顶 [S21]。→ 整页大图送进去，小音符区域的有效像素可能已被下采样抹掉。
  - 传统 OMR 侧：SMTNeXt 是**整页端到端**模型，主张整页优于"切系统再拼"的 pipeline（省掉版面分析与拼接误差）[S5]；但这对 LLM 不直接适用。
- **【推断】工程建议**：对 LLM 而言"按 system/4 小节切图 + 程序侧确定性拼接"优于整页直读（保证符号有效分辨率），这与用户现有 prompt 设计一致；但**切图边界要留重叠**（跨小节的 tie/slur/beam），且小节序号要写进 prompt 与输出，防止串行错位——这两点本次未见公开实验数据，属于工程经验。

---

## 问题 2：专业 OMR 工具现状（2024–2026）

### 2.1 独立实测数据（SMTNeXt 论文 Table 6，扫描钢琴谱，错误率越低越好）

数据集：Mozarteum（101 页较清晰重排版）与 Polish Digital Scores（117 页历史扫描件），指标为 CER/SER/LER（%/±标准差），Success% = 工具不崩溃完成转谱的比例 [S5]：

| 工具 | Mozarteum CER | Mozarteum SER | Success% | Polish CER | Polish SER | Success% |
|---|---|---|---|---|---|---|
| PhotoScore（商业） | 66.3±10.2 | 70.3±12.4 | 50% | 73.3±16.3 | 83.3±16.3 | 75% |
| SoundSlice（商业/在线） | **31.3±2.4** | **34.5±2.7** | 100% | **43.1±8.5** | **54.9±11.1** | 100% |
| Audiveris（开源） | 86.8±5.5 | 94.6±4.0 | 96% | 93.7±0.0 | 94.9±8.2 | 86% |
| Oemer（开源） | 85.1±6.2 | 90.3±6.8 | 100% | 68.0±1.3 | 75.2±2.2 | 95% |
| SMTNeXt（论文模型，整页微调后） | 10.5±3.8 | 14.1±3.9 | 100% | 19.6±2.9 | 25.8±5.2 | 100% |

要点：
- **在此类挑战性扫描/历史谱上，所有现成工具错误率都很高**（最好的 SoundSlice 也有 34.5% SER）；作者明确说这些语料"challenging"、工具"all dramatically fail"（Polish 场景）[S5]。
- Audiveris 在此测试中垫底（94.6% SER）；注意该论文的评测协议（bekern 序列编辑距离）对结构错误惩罚很重，且这些是**历史扫描件**，不能等同于干净排版 PDF 的表现。
- 商业工具宣传 vs 实测差距大：PhotoScore 宣称可读"任何印刷谱"，实测 70–83% SER 且一半样本崩溃 [S5]。

### 2.2 Audiveris（开源，Java，AGPL）

- 能力：CWMN 印刷谱 → MusicXML/.omr；支持 PDF/图片；批处理 CLI（`audiveris batch -export -output`）；可与 MuseScore/Finale 插件对接 [S6]。GitHub 2.8k stars，2026-03 发布 5.10.2，2026-09 仍活跃 [S11][S26]。
- 官方自认限制（Handbook 原文）[S6]：
  - "Handwritten scores aren't supported (only printed scores are)"
  - "Only common musical symbols are supported"
  - "the accuracy of the OMR engine is still far from perfection"（因此 GUI 就是为人工校对设计的）
- 定位【推断】：免费方案里对"干净矢量 PDF"最稳的选择（SumisoraOMR 就默认用它处理 PDF）[S13]；对照片/扫描件建议换 homr。

### 2.3 MuseScore 的 PDF/图片导入

- MuseScore Studio 4.x 的"Import PDF"**不是本地识别**：上传到 musescore.com 走 pdf2score（基于 Audiveris 4 的云端 OMR），结果落在在线乐谱库再下载 [S27][S28]。MuseScore 社区版主（Marc Sabatella）建议"宁可用独立 Audiveris 也不要依赖 musescore.com 的 PDF import"，后者"didn't work well" [S28]。
- MuseGroup 官方在建 OMR 基准：`musescore/omr_benchmark`（1077 组 MuseScore 真值 + 增强 PDF，含 TED/CER/SER/音高/时值/附点/休止符/tuplet 等分项指标，HuggingFace 数据集 musegroup/omr_benchmark）[S9]。→ 说明 MuseScore 阵营在认真投入 OMR，但**目前没有公开的自家识别准确率数字**。

### 2.4 商业工具（宣传 vs 评价）

| 工具 | 官方宣传 | 第三方评价 | 来源 |
|---|---|---|---|
| SmartScore 64 Pro | "up to **99+%** accuracy"（附注"随印刷/扫描质量浮动"） | Scoring Notes 评测："lives up to its claims"，但"99+% 意味着什么很难量化"；用户论坛也有"accuracy seems... not great"的简单谱失败案例 | [S29][S30][S31] |
| PhotoScore Ultimate | 可读 PDF、手写谱 | SMTNeXt 实测 70–83% SER、崩溃率 25–50% [S5]；omr-research.net（2019）：PhotoScore/SharpEye/SmartScore 自报约 98% | [S5][S32] |
| PlayScore 2 | "The Most Accurate OMR App"（无百分比）；主打播放/练习，可导出 MusicXML/MIDI | Dorico 论坛：比老工具好但仍"far from a clean import"，多谱表/复调弱；PlayScore 明确**不宣称用 AI** | [S33][S25] |
| SoundSlice（在线扫描） | 未公布数字 | SMTNeXt 实测**现成工具中最好**（SER 34.5/54.9）[S5] | [S5] |
| ScanScore / Music-to-XML（Musitek） | PDF/TIFF→MusicXML | 盲人音乐社区反馈：Music-to-XML 拍号变化识别差，PlayScore 节奏更好 | [S34] |
| Opuscan（Tutteo，Flat 同源 OMR API） | "AI OMR，可 API 批量 PDF/图→MusicXML/MIDI" | Flat 官方列了常见失败因素：低分辨率/模糊、谱线弯曲、涂改、阴影倾斜、各 system 谱表数变化 | [S35][S36] |

### 2.5 Python 生态

| 库 | 输入 | 输出 | 备注 | 来源 |
|---|---|---|---|---|
| **music21** | MusicXML/MIDI/ABC/Humdrum/MuseData/Capella… | 同类 + LilyPond/Braille | **不接受图片**（文档代码注释里 `findFormat('png')` 被注释为"these don't work but should eventually"）；是 MusicXML→符号序列的最佳选择 | [S12] |
| **oemer**（801★） | 图片（含手机拍照、倾斜） | MusicXML | 端到端深度学习（2×UNet+分类器）；~62 秒/页（MusiXQA 实测）；只支持印刷 CWMN | [S7][S2] |
| **homr**（416★，2026-09 仍活跃） | 图片/PDF | MusicXML | oemer 的改进版（作者特别推荐），更抗图像质量差；SumisoraOMR 用它处理 PNG/JPG | [S8][S13] |
| **Audiveris（CLI）** | PDF/图片 | MusicXML | Java，可批处理；Python 侧可用 subprocess 调 | [S6] |
| **musicdiff**（OMR-Research） | 两份乐谱文件 | 差异报告/PDF 标注 | 用于 OMR 结果评测（对应用户提的"deepdiff?"——deepdiff 是通用 Python 对象 diff 库，与音乐无关；乐谱 diff 应该用 musicdiff） | [S37] |
| **tony** | **音频** | 符号旋律 | 是音频→符号（pitch track 编辑）工具，**不是图片 OMR**，不要混入图片链路 | [S38] |
| PDF2Muse（19★） | PDF | MusicXML/.mscx | oemer 封装 + deskew + 分页 | [S39] |
| Clarity-OMR（45★） | 图片 | MusicXML | 专用 OMR 模型的工具集 | [S40] |

### 2.6 Google / 学界新进展（2023–2026）

- **Google/Magenta 没有公开的乐谱 OMR 产品或持续研究线**：Magenta 近年专注音频生成（Magenta RealTime 等）[S41]；Google 相关的是早年 DeepScores 数据集合作背景（ETH Zurich 主导）[S42]。**未找到 Google 官方 Sheet Music OCR 项目**。
- LLM 做 OMR 的最新研究集中在"评测+微调"：
  - NOTA / NotaGPT（NAACL 2025 Findings）：101.9 万条乐谱-ABC 对齐数据，专训 7B 达 67.84% [S1]。
  - MusiXQA / Phi-3-MusiX（2025）：合成谱 QA 基准 + 微调，kern+ 表示远好于 JSON [S2]。
  - Sheet Music Benchmark（SMB，ISMIR 2025）：685 页标准评测集 + OMR-NED 指标 [S10]。
  - SMT / SMTNeXt（2024–2025）：整页端到端钢琴谱转写，微调后 SER 14–26% [S43]。
  - Luna-Barahona 等（JDI 2026）：通用 VLM（GPT-5/Claude Sonnet 4.6/Gemini 3.1 Pro）系统评测，结论"尚未准备好" [S4]。
  - 用 Gemini 3 Pro Vision 做"图片→ABC"的社区项目在 GitHub topic `optical-music-recognition` 下可见（宣传语），**未找到公开准确率数据**，仅作动向记录 [S44]。

---

## 问题 3：五线谱 → 数字简谱（jianpu）专用工具与网站

### 3.1 直接做"图片/五线谱 → 简谱"的（开源/免费）

| 项目 | 形态 | 原理/能力 | 活跃度 | 来源 |
|---|---|---|---|---|
| **SumisoraOMR** | Windows 桌面（Python，AGPL） | **批量 PDF/PNG/JPG → 简谱 PDF**：Audiveris（PDF）+ homr（图片）→ MusicXML → 简谱渲染（LilyPond + music21），含简谱编辑器（`.jianpu.txt` 中间表示）、移调器、Real-ESRGAN 超分预处理、MIDI 输出。自带已知限制：识别质量依赖扫描、≤4 独立声部、无歌词、单谱几分钟、罕见拍号/中途转调易错 | 358 commits，v0.5.3，2026-09-29 仍更新 | [S13] |
| **jpeditor** | Web/桌面（TypeScript/Tauri，开源） | 简谱（JP-Word/.jpwabc）排版编辑器；**简谱图片识别（OMR）**：连通域几何启发 + PaddleOCR → 123 简谱文本/MusicXML（注意：识别对象是**简谱图片**，不是五线谱）；MusicXML 导入、简谱/五线谱混排、导出 PDF/PNG/MIDI/PPTX | 41★，2026-09-29 更新 | [S45] |
| **MuseScore 插件 "Jianpu Numbered Notation"** | MuseScore 2–4.6 插件（QML） | 在 MuseScore 里把音符显示/导出为简谱数字（1=. 中央 C，点/冒号表八度），配合"MuseScore PDF import → 编辑 → 插件导出"即可完成五线谱→简谱 | 持续有人维护（v46 支持 4.4+） | [S17] |
| **MuseScore 插件 "Add Jianpu numbers as text（五线谱->简谱）"** | MuseScore 3.x/4.x 插件 | 以歌词文本形式给音符加 1–7 级数（Solfege→数字），是最轻量的"五线谱→简谱数字"方案 | — | [S46] |
| **OSMD Jianpu 模式** | TypeScript 库（Open Sheet Music Display） | `EngravingRules.JianpuAlwaysUsed = true` 即可把**任意 MusicXML 渲染为简谱**；商业级渲染质量；目前 Sponsor early access | 2025 年发布，活跃 | [S16] |
| **jianpu-ly** | Python（127★） | 简谱记谱文本 → LilyPond 简谱排版（间接可渲染图片/PDF） | 2026-09 更新 | [S47] |
| **musicxml_to_jianpu** | Python（53★，MIT） | **MusicXML → 简谱**（输出 FanQie 简谱脚本或 jianpu-ly 输入）。限制：各声部须单声部、不支持中途变调/变拍 | 2022 年后不活跃但可用 | [S14] |
| **mxml2jp** | Python（4★） | MusicXML → jianpu-ly 输入 | 2026-06 更新 | [S15] |
| **open-fanqie**（33★）/ 番茄简谱 | TypeScript | 番茄简谱（脚本式简谱排版）的开源实现 | 2026-08 更新 | [S48] |
| **react-jianpu**（84★）/ numerical-notation-editor（41★）/ JianpuRender / jianpu-ascii-font（45★） | JS/TS/字体 | 各种简谱渲染器/编辑器/字体，可作渲染层参考 | 活跃度不一 | [S48] |
| SumisoraOMR 之外更早的尝试：dlzou/jianpu-omr、madderscientist/je_score_operator（自述"目前效果很糟糕，不能用"） | — | 简谱图片分割/五线谱→je谱，均未成熟 | 不活跃 | [S49][S50] |

### 3.2 中国常用简谱软件（商业/免费，无公开准确率测试）

| 软件 | 定位 | 来源 |
|---|---|---|
| **JP-Word（简谱王）** | 简谱打谱排版（Windows），开放 **JPW-ABC** 文本格式（利于二次开发/脚本生成），矢量 PDF 输出；免费版功能受限；不支持播放/MIDI 导出 | [S51][S52] |
| **作曲大师（音乐梦想家）** | 简谱/五线谱/吉他谱混排，官方称**简谱五线谱支持互换**，32 声部、PDF 印刷级输出 | [S53] |
| **番茄简谱** | 脚本式简谱排版（参考 ABC 自创"番茄简谱脚本"） | [S54] |
| **雅乐简谱** | 简谱排版（下载站条目为主，未见官网量化宣传） | [S55] |
| 反谱 / 爱扒谱 / aibapu 等在线站 | 主打**音频→五线谱/简谱**、五线谱 PDF→MIDI/MusicXML；"上传图片直接出简谱"不是其核心功能；宣传"识别率 96.3%"（厂商自报，指音频扒谱，不是图片 OMR） | [S56][S57] |

### 3.3 "上传五线谱图片直接出简谱"的网站？

- **未找到成熟、可验证的纯在线"五线谱图片→简谱"网站**。现状是拼接出来的：在线 OMR（musescore.com PDF import / Opuscan / Scan2Notes / acestudio PDF-to-MusicXML）输出 MusicXML，再用 MuseScore 插件 / OSMD / 本地工具转简谱 [S27][S35][S58][S59]。
- 相关专利说明该方向有人做（CN117253240B"基于图像识别技术的简谱提取转换方法"，注意其针对**简谱图片**提取）[S60]。
- 【推断】对用户而言这正好是机会：自己引擎 + OMR 拼一条全自动流水线，比任何在线组合都可控。

### 3.4 MusicXML → 简谱（确定性程序）小结

- 这一步**与图像识别完全解耦、可确定性实现**，也是各开源项目的共同架构（SumisoraOMR、musicxml_to_jianpu、MuseScore 插件、OSMD 全是这个模式）[S13][S14][S17][S16]。
- 用户引擎已有 MusicXML 解析与 numbertab 生成 → **这一步基本已完成**，只需确认 numbertab/简谱 token 能覆盖 `dot/beam/tie/oct` 的渲染语义。

---

## 问题 4：端到端路线对比

| 维度 | A：图片→LLM JSON IR→渲染 | B：图片→Audiveris/homr→MusicXML→引擎→渲染 | C：OMR 先解析 + LLM 校对（混合） | D：商业 App 直接出简谱 |
|---|---|---|---|---|
| **识别准确率（有据）** | 低：GPT-4o OMR 任务 4.0% G-Acc [S2]；GPT-4V 时值字段 1.35% [S1]；五模型全部无法转谱 [S3] | 中：干净矢量 PDF 尚可；扫描谱 SER 35–95% [S5]；homr 对照片更稳 [S8][S13] | 中-高【推断】：OMR 保底 + LLM 只修小节级错误，可把 LLM 的 4% 转写负担换成"二选一/补漏" | 不确定：SmartScore 宣称 99+%（扫描质量好时）[S29]，但无"输出简谱"的成品（需再转简谱） |
| **成本** | 每页多次视觉 API 调用，批量最贵 | 免费（本地 Java/Python） | OMR 免费 + 少量 LLM 调用（只喂 lowConf 小节） | 授权费（SmartScore $399 等） |
| **延迟/吞吐** | 逐 4 小节调用，一页约 20–30s（API）[S2] | oemer ~62s/页，Audiveris/照片数秒-数分钟/页（可批处理）[S2][S13] | 同 B + 少量 LLM 延迟 | 快，但人工校对时间不可省 |
| **可实现性** | 高（纯 prompt 工程）但**上限低** | 高（全部开源可脚本化；SumisoraOMR 已验证整条链） | 中（需要把 OMR 结果与 LLM 输出做对齐/合并逻辑） | 高但不可编程、难批量 |
| **与现有引擎兼容** | 需自定义 IR→引擎输入（新增一条解析路径） | **零新增**：引擎已吃 MusicXML/MIDI/ABC | 同 B（LLM 输出也归一到 IR/MusicXML） | 需导出 MusicXML 再喂引擎 |
| **失败模式** | 幻觉音符、时值错、串小节；schema 校验救不了内容错 [S2] | 符号漏识别、复调/多声部错、罕见记号缺失 [S6][S13] | 两者的错误需交叉验证，合并逻辑是新 bug 源 | 与 B 同类，人工校对 |
| **对批量处理** | 成本线性增长 | 友好（CLI 批处理） | 友好 | 不友好 |

---

## 结论与推荐

**推荐：B 为主干 + C 为校对层，A 降级为"对照实验/兜底"，D 不采用。**

1. **主干走路线 B**：图片/PDF →（PDF 用 Audiveris CLI，照片用 homr）→ MusicXML → 现有引擎的 MusicXML 解析 → numbertab/简谱 IR → Pillow 渲染简谱图片。理由：
   - 与引擎现有输入路径（MusicXML/MIDI/ABC）零冲突，改动只在"图片→MusicXML"这一段的外部调用（subprocess）；
   - MusicXML→简谱是确定性程序，多个开源实现可参考（SumisoraOMR 最完整 [S13]、musicxml_to_jianpu [S14]、OSMD Jianpu [S16]、MuseScore 插件 [S17]）；
   - 免费、可批处理、无 API 预算压力。
2. **LLM 放在路线 C 的位置，只干它相对擅长的事**：
   - 逐小节/逐 4 小节**校对**：把 OMR 结果（音符序列）与原图 crop 一起给模型，让它做"选对/纠错/标记 lowConf"，而不是从零转写（MusiXQA 的 GPT-4o+RAG+OMR 8.4% vs 0-shot 4.0% 说明 OMR 结果作为上下文有正收益，但仍不能指望它全对）[S2]；
   - 拍数自检、小节拍数错配检查、跨切图边界的 tie/beam 衔接检查（程序做确定性校验，LLM 只出建议）；
   - 拆解点/改音点/弯音点的语义建议（配合引擎的高亮确认流）。
3. **若坚持路线 A（LLM 直出 IR）**，基于证据的最低要求：
   - 输出表示要**紧凑**（MusiXQA：JSON 格式 token 稀释内容 token，识别正确率 9.2% vs kern+ 68.4% [S2]）——现有 `{d,acc,oct,beats,dot,beam,tie,type,lowConf}` schema 是对的，别再加嵌套装饰字段；
   - temperature=0、schema 约束解码（OpenAI Structured Outputs / Gemini response schema）保证**格式**，不保证**内容** [S19][S20]；
   - 切图（按 system 或 4 小节）+ 边界重叠 + 小节号进 prompt/输出；整页直读时模型内部下采样会吃掉小符号（Gemini `media_resolution`/tile 机制 [S21]、Paligemma 448px 失败案例 [S2]）；
   - 必须做**确定性后校验**（每小节拍数=拍号、八度/级数合法性、tie 端点配对），并保留原图 crop 供人工/AI 复核；
   - 预期：即使全部做到，公开 benchmark 说明准确率天花板在 33–68%（还多为专训模型）[S1][S2]，**不要把 A 当批量主链路**。
4. **批量场景的具体建议**：
   - 第一遍：Audiveris batch / homr 跑全量 → MusicXML；
   - 第二遍：程序按"小节拍数校验 + 与引擎 IR 解析"筛出 lowConf/异常小节；
   - 第三遍：只对异常小节发 LLM 校对（图 crop + OMR 结果 + schema），人工确认高亮列表（对应引擎已有的"改音点/拆解点必须显式确认"约定）；
   - 渲染层完全走现有 numbertab→Pillow。
5. **风险与验证建议**【推断】：用《岳人の歌》这类"Harm.+Pno."多声部谱做 10–20 页小样本，分别跑 A/B/C 三条链，统计（a）音符级正确率（b）小节拍数错配率（c）人工校对分钟/页，以实测决定 LLM 校对层的开关阈值。SMB/omr_benchmark 的分项指标（音高/时值/附点/休止符/tuplet）可直接借用做自评 [S10][S9]。

---

## 来源清单（URL + 一句话说明）

**多模态 LLM × 乐谱识别**
- [S1] https://aclanthology.org/2025.findings-naacl.399.pdf — NOTA（NAACL 2025 Findings）：17 个 MLLM 乐谱理解评测，Gemini 最好 33.34%，GPT-4V 时值 1.35%，NotaGPT-7B 67.84%（已核对 PDF Table 1–3）。
- [S2] https://arxiv.org/abs/2506.23009 — MusiXQA（2025）：乐谱视觉 QA 基准，GPT-4o OMR 任务 4.0% G-Acc，JSON vs kern+ 表示 9.2% vs 68.4%，逐小节提问效率 20–30s/页（已核对 HTML/PDF）。
- [S3] https://arxiv.org/abs/2411.15741 — WoRMS 2024 论文集 pp.4–6："Can multimodal LLMs read music score images?"，GPT-4V/Gemini/Llama3.2/Mistral/Claude3.5 转谱全失败（已核对 PDF 全文）。
- [S4] https://web.ua.es/va/phdinf/documentos/jdi-2026/noelialunabarahona.pdf — Alicante 组 JDI 2026 海报：GPT-5/Claude Sonnet 4.6/Gemini 3.1 Pro 等在乐谱图像上"perform poorly… not yet ready"。
- [S22] https://arxiv.org/html/2607.06015v1 — "Music I Care About"：8 个 MLLM 音乐感知基准，谱面图像模态正确率 27–35%。
- [S23] https://www.artfish.ai/p/can-ai-read-music-part-2 — Yennie Jun 博客：GPT/Gemini/Claude 连名曲开头音符都认错（非正式测评）。

**专业 OMR**
- [S5] https://arxiv.org/abs/2405.12105 — SMTNeXt（Sheet Music Transformer++）：Table 6 实测 PhotoScore/SoundSlice/Audiveris/Oemer 在扫描钢琴谱上的 CER/SER/成功率（已核对 PDF）。
- [S6] https://audiveris.github.io/audiveris/_pages/handbook/ — Audiveris 官方手册：只支持 CWMN 印刷谱、不支持手写、"accuracy still far from perfection"。
- [S7] https://github.com/BreezeWhite/oemer — oemer README：深度学习端到端 OMR，图片→MusicXML，特别推荐改进版 homr。
- [S8] https://github.com/liebharc/homr — homr：照片/PDF→MusicXML 的深度学习 OMR，2026-09 仍活跃。
- [S9] https://github.com/musescore/omr_benchmark — MuseScore 官方 OMR 基准：1077 组真值+增强 PDF，TED/CER/SER/音高/时值等分项指标。
- [S10] https://ismir2025program.ismir.net/poster_70.html — Sheet Music Benchmark（ISMIR 2025）：685 页评测集 + OMR-NED 指标。
- [S11] https://github.com/topics/optical-music-recognition — GitHub OMR topic：Audiveris 2.8k★/oemer 801★/homr 416★ 等项目与活跃度。
- [S26] https://en.wikipedia.org/wiki/Audiveris — Audiveris 简介与版本（5.10.2，2026-03）。
- [S27] https://musescore.org/en/comment/1304766 — MuseScore "Import PDF" 实为上传 musescore.com 在线识别（2025-08 用户讨论）。
- [S28] https://musescore.org/en/node/298497 — MuseScore 论坛：pdf2score 基于 Audiveris 4"didn't work well"，建议用独立 Audiveris。
- [S29] https://www.musitek.com/smartscore64-pro.html — SmartScore 64 Pro 官方宣称 "up to 99+% accuracy"。
- [S30] https://www.musitek.com/reviews.html — MUSITEK 官方评测墙：引用 Scoring Notes "lives up to its claims of 99%+"。
- [S31] https://www.scoringnotes.com/reviews/a-review-of-optical-music-recognition-software — Scoring Notes 四款 OMR 软件评测（PlayScore 2/ScanScore/PhotoScore/SmartScore）。
- [S32] https://omr-research.net/2019/11/04/assessing-playscore — omr-research.net：PhotoScore/SharpEye/SmartScore 自报约 98%。
- [S33] https://www.playscore.co — PlayScore 2 官方："The Most Accurate OMR App"（无百分比）。
- [S34] https://groups.io/g/blind-music-readers/topic/omr_software/103220278 — 盲人音乐社区 OMR 讨论：Music-to-XML 拍号识别弱、PlayScore 节奏更好。
- [S35] https://www.opuscan.com/omr — Opuscan（Tutteo/Flat 同源）：AI OMR API，PDF/照片→MusicXML/MIDI。
- [S36] https://help.flat.io/zh-hans/music-notation-software/omr — Flat 官方 OMR 指南：识别失败因素清单（分辨率/弯曲/涂改/倾斜/谱表数变化）。
- [S37] https://github.com/OMR-Research/omr-research.github.io — OMR-Research 项目索引（含 musicdiff 乐谱 diff 工具）。
- [S38] https://www.titan.music.cam.ac.uk/ — Tony（剑桥/OMR-Research）：音频→符号旋律编辑，非图片 OMR（入口页；功能说明见 OMR-Research 站）。
- [S39] https://github.com/thedivergentai/PDF2Muse — PDF2Muse：oemer 封装的 PDF→MusicXML/.mscx 命令行工具。
- [S40] https://github.com/clquwu/Clarity-OMR — Clarity-OMR 模型工具集。
- [S41] https://magenta.withgoogle.com/magenta-realtime — Google Magenta 现状（音频生成），无乐谱 OMR 产品线。
- [S42] https://apacha.github.io/OMR-Datasets — OMR 数据集大全（DeepScores/DoReMi/GrandStaff 等）。
- [S43] https://arxiv.org/abs/2402.07596 — Sheet Music Transformer：多声部端到端 OMR。
- [S44] https://github.com/topics/optical-music-recognition?o=asc&s=forks — GitHub topic 下出现"Gemini 3 Pro Vision 图片→ABC"类社区 OMR 项目（无公开准确率）。

**结构化输出**
- [S19] https://developers.openai.com/api/docs/guides/structured-outputs — OpenAI Structured Outputs 官方文档：保证 schema 合规（不缺 key、不幻觉 enum）。
- [S20] https://openai.com/index/introducing-structured-outputs-in-the-api/ — OpenAI 博客：结构化输出=约束解码原理（本次访问 403，内容经搜索摘要与开发者文档交叉确认）。
- [S21] https://ai.google.dev/gemini-api/docs/media-resolution — Gemini `media_resolution`：图像 token/分辨率分级（280–2240），决定小符号可见性。
- [S24] https://abdullin.com/structured-output — 工程观察：约束解码会压缩"思考"、复杂任务可能降准确率（非同行评审）。

**简谱工具与转换**
- [S13] https://github.com/Tsukamotoshio/SumisoraOMR — SumisoraOMR：批量五线谱（PDF/图）→简谱 PDF 的完整开源实现（Audiveris+homr+LilyPond+music21），含限制清单。
- [S14] https://github.com/lzh9102/musicxml_to_jianpu — MusicXML→简谱转换器（Python/MIT；限单声部、不支持中途变调变拍）。
- [S15] https://github.com/Kai2510/mxml2jp — MusicXML→jianpu-ly 输入。
- [S16] https://opensheetmusicdisplay.org/blog/jianpu-mode — OSMD Jianpu 模式：任意 MusicXML 渲染为简谱（Sponsor early access）。
- [S17] https://musescore.org/en/project/jianpu-numbered-notation — MuseScore 插件 "Jianpu Numbered Notation"（2.x–4.6）。
- [S45] https://github.com/lodebar2026/jpeditor — jpeditor：简谱在线编辑器 + 简谱图片 OMR（连通域+PaddleOCR）+ MusicXML 导入。
- [S46] https://musescore.org/en/project/add-jianpu-numbers-text-lyrics-wuxianpu-jianpu — MuseScore 插件"五线谱→简谱数字（歌词文本）"。
- [S47] https://github.com/ssb22/jianpu-ly — jianpu-ly（127★）：简谱→LilyPond 排版。
- [S48] https://github.com/topics/jianpu — GitHub jianpu topic 全景（jianpu-ly/react-jianpu/musicxml_to_jianpu/open-fanqie/jpeditor/SumisoraOMR 等 34 个仓库与活跃度）。
- [S49] https://github.com/dlzou/jianpu-omr — jianpu-omr：简谱图片分割（旧，未成熟）。
- [S50] https://github.com/madderscientist/je_score_operator — je_score_operator：五线谱→je谱的初步 OMR（作者自述"效果很糟糕，不能用"）。
- [S51] https://www.happyeo.com — JP-Word 简谱软件官网。
- [S52] https://www.freemindworld.com/blog/2016/160311_the_best_jianpu_software.shtml — JP-Word 评测：开放 JPW-ABC 格式、矢量 PDF、不支持 MIDI 导出。
- [S53] https://www.zuoqu.com — 作曲大师官网：简谱/五线谱互换、多声部排版。
- [S54] https://m.3dmgame.com/soft/259256.html — 番茄简谱/雅乐简谱下载条目（脚本式简谱排版）。
- [S55] https://m.3dmgame.com/soft/259256.html — 雅乐简谱条目（同上页）。
- [S56] https://miaogaichong.com — 反谱：音频→五线谱/简谱在线服务（厂商自报识别率 96.3%，指音频扒谱）。
- [S57] https://aibapu.cn — 爱扒谱：音频→五线谱/MIDI、五线谱 PDF→MIDI/MusicXML。
- [S58] https://acestudio.ai/zh/pdf-to-musicxml — acestudio PDF/图片→MusicXML 在线转换。
- [S59] https://klang.io/zh-hans/scan2notes — Scan2Notes（klang.io）在线乐谱扫描。
- [S60] https://patents.google.com/patent/CN117253240B/zh — 中国专利：基于图像识别的简谱提取转换方法。

**评测配套**
- [S9]（同上）musescore/omr_benchmark 分项指标可复用做自评。
- [S25] https://forums.steinberg.net/t/playscore-2-for-windows-experiences/979017 — Dorico 论坛用户实测 PlayScore 2：多谱表/复调困难（用户反馈）。

---

*本文档所有关键数字均来自上列一手来源并经本次核对；未查到公开量化数据处已显式标注。*
