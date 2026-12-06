# 口琴参考音频集（harmonica reference notes）

> 用途：为「听歌识曲 / 音频→口琴谱」流水线提供**标准逐音参照音频**（对标钢琴谱识别所用的标准钢琴采样）。
> 构建日期：2026-10-02 ｜ 构建/验收脚本：`tools/build_harmonica_refs.py`、`tools/validate_harmonica_refs.py`

## 三个集合

| 目录 | 内容 | 文件数 | 性质 |
|---|---|---|---|
| `chromatic_C/` | **半音阶口琴 C 调**：24 个半音 C4–B5（C, C#, D … B4, C5 … B5），文件名 `C4.wav`、`Cs4.wav`（升号写作 `s`） | 24 | 全部**真实录音** |
| `tremolo_C/` | **复音口琴 C 调**：同样 24 个半音 | 24 | **派生**：双簧片拍频模型（见下文说明） |
| `diatonic_C/` | **十孔口琴 C 调**（Richter 排列）：10 孔 × 吹/吸 = 20 音，文件名 `hole02_draw_G4.wav` 格式 | 20 | 吹音为 C 调十孔真实录音，吸音为其他真实口琴录音 |

统一规格：44.1 kHz / 单声道 / 16-bit PCM，时长 2.5 s，30ms 淡入淡出，峰值归一化到 −3 dBFS。
处理流水线：截取目标音稳态段（乐句素材不取文件开头）→ 音高校正（消除源样本音差，严格落在十二平均律上）
→ 淡入淡出 → 峰值归一化 → 定长。构建时**逐文件自检**：产出实测音高不合格自动换下一候选源。
每个集合下有 `manifest.json`：逐文件记录**音名、MIDI、实测基频、音分误差、自检音分、来源文件、来源站点、许可、处理步骤**（`derived: true` 表示派生而非直接录音）。

## 素材来源（全部为一手来源，逐文件可溯源）

| 集合代号 | 来源 | 许可 | 说明 |
|---|---|---|---|
| `repos/leeoskar` 等 4 仓 | [github.com/NeoSoundFonts/SimonePiervergili-*](https://github.com/NeoSoundFonts)（Lee Oskar / Hohner Silverstar / Hohner MS Blues Harp / Fender Blues Deluxe） | **CC0-1.0** | Simone Piervergili 录制的**十孔口琴逐音**采样（原 WAV），每琴 10 个吹音 |
| `repos/basicharp` | [github.com/michael02022/basic-harmonica](https://github.com/michael02022/basic-harmonica) | CC0-1.0 | 口琴单音 + 释放尾 |
| `jeffg` | freesound [j_e_f_f_g "Harmonica multisample notes"](https://freesound.org/people/j_e_f_f_g/packs/20090/) | **CC0-1.0**（列表页许可图标核验） | 逐音多样本（2_A…6_E，含 Gb/Eb/Ab 等升降音） |
| `cbeeching` | freesound [CBeeching](https://freesound.org/people/CBeeching/)（Chromatic Harmonica 1–31、12 调口琴系列） | **CC0-1.0**（列表页许可图标核验） | **半音阶口琴**录音（多为乐句，构建时取稳态单音段/单音文件） |
| `freesound_raw2` | freesound 多个上传者（`HarmonicaA4.wav` 系列、Soparnik、gurdonark、d4vidsc 等） | 混合：Soparnik/swapnil_gt **CC0**；gurdonark/PianoYampy **CC-BY**；其余以各文件页为准（licenses.json） | 命名单音：A4/A5/B4/B5/D5/D6/F5/F6、C/B/F/G 短音等 |
| `scale_slices_a/b` | freesound NEDDYBLOWER：[#111385](https://freesound.org/people/NEDDYBLOWER/sounds/111385/)、[#111384](https://freesound.org/people/NEDDYBLOWER/sounds/111384/)（**Hohner Chromatica 263 管弦口琴**半音阶上行 2+ 八度录音切片） | **CC-BY 4.0** | 半音阶口琴真实逐音切片（C4–D6 共 21+10 片），用于填补升降音缺口 |
| `thesoundfontmaker` | [musical-artifacts.com/artifacts/2633](https://musical-artifacts.com/artifacts/2633)（经 archive.org 存档下载） | 见来源页 | 口琴音色库原始采样（C3–A6 自然音） |

> 已排除：打击乐/释放尾/长乐句等非单音素材。所有候选均以 **YIN 实测基频**定音（`tools/f0_track.py`），
> 不采信文件名；验收时再测一遍，容差 ±25 音分。

## 复音（tremolo_C）派生说明 —— 重要

**公开渠道目前不存在可自由下载的复音口琴逐音采样**（已检索：Musical Artifacts、Polyphone、Freesound、
Internet Archive、GitHub、爱给网等；爱给网需登录、Musical Artifacts 有 Cloudflare 盾）。
Freesound 上全部口琴素材经 `tools/scan_tremolo.py` 拍频扫描（3–14 Hz 包络调制深度），
无一具备复音口琴特征性的 ~5–8 Hz 深度拍频（深度 >0.3 的均为 2.5–3 Hz 手震音或释放尾）。

因此 `tremolo_C/` 按**复音口琴的物理构造**派生：每个音 = 同一真实口琴单音采样经带限重采样出
两份相差 24 音分（±12）的信号叠加，产生 ≈4.5 Hz@C4 / 9 Hz@C5 的拍频（符合复音口琴常见拍频范围）。
manifest 中这些文件标记 `"derived": true` 与 `"processing": [... "two-reed-detune-24cents"]`。

**升级路径**：拿到真实复音口琴逐音录音后，把文件放入 `_sources/` 任意子目录、
在 `build_harmonica_refs.py` 的 `COLLECTIONS` 登记来源与许可，删除 `tools/candidates_cache.json`
后重跑构建即可自动替换（校验逻辑会自动验证音高）。

## 工具链

```bash
# 1) 重新构建全部参考集（测量素材 -> 选源 -> 处理 -> 写 manifest）
python tools/build_harmonica_refs.py
python tools/build_harmonica_refs.py --set chromatic_C     # 只构建一个集

# 2) 验收（完整性/格式/响度/音高与文件名一致性/manifest 覆盖），非 0 退出码即有失败
python tools/validate_harmonica_refs.py

# 3) 单文件分析（YIN 音高/音符切分）、拍频检测（区分复音与手震音）
python tools/f0_track.py <file.wav>
python tools/tremolo_detect.py <file.wav>
```

辅助工具：`tools/freesound_discover.py`（freesound 检索/预览下载）、`tools/download_from_jsonl.py`（批量下载转 WAV）、
`tools/batch_pitch.py`（批量定音）、`tools/sf2_map.py`（SF2 音色库键位映射检查）。

## 已知限制

1. **吸音（draw）**暂无逐动作录音，`diatonic_C/` 吸音取自其他真实口琴单音（manifest 有标注）；
   吹/吸簧片音色略有差异，对音高识别无影响，对音色匹配有轻微影响。
2. freesound 部分素材是 **MP3 预览**（原 WAV 下载需登录）；已全部标注在 manifest 的 `provenance`。
3. 少数样本存在 ±10 音分左右的自然音差（真实乐器如此），验收容差 ±25 音分。
4. `tremolo_C/` 为派生音色，识别模型训练时建议优先用真实复音录音替换（见上文升级路径）。
