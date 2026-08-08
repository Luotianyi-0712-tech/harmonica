# 11 — 引擎能力包：tab 解析器 + MIDI 导出 + 示例曲库

**What to build:** 引擎侧三个新能力：①tab/音名文本解析器（栏目①输入，支持常见记法与别名，未知记法定位到 token 报错，格式版本参数预留）；②MIDI 导出模块（SMF type 1，音符流→.mid 字节，可被现有 MIDI 解析器读回）；③示例曲库资源（4–5 首不同风格的 MusicXML/ABC 文件，供网站示例曲库使用）。

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

- [ ] parse_tab 解析标准记法（4B/7D/3d-2/10b-1/OB4）与别名（-3b、3''），输出音符流
- [ ] parse_tab 解析音名谱文本（C4 D4 E4...）
- [ ] 未知记法报错定位到具体 token，错误码明确
- [ ] MIDI 导出：SMF type 1，往返可读回（导出的文件用现有 MIDI 解析器解析，音高/时值一致）
- [ ] 示例曲库 4–5 首资源文件入库（不同风格，含多声部一首）
