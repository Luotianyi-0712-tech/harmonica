# 02 — 输入解析层：MusicXML/MIDI/ABC → 音符流

**What to build:** 三种乐谱格式解析为统一音符流模型（声部/音符：MIDI 号、时值、声部索引、小节引用）。空谱/无声部返回结构化错误；超界音钳制到 C1–C8 并告警；分数半音四舍五入并告警；MIDI 打击乐通道丢弃；装饰音以标记保留（默认丢弃发生在旋律提取阶段）。

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

- [ ] 三格式解析为同一 Score/Voice/Note 模型，输出含调号、拍号
- [ ] 空谱/无声部返回 ERR_NO_VOICES
- [ ] 超界音（<C1、>C8）钳制 + 告警列表记录
- [ ] 分数半音四舍五入 + 告警
- [ ] MIDI 打击乐通道（ch 10）丢弃
- [ ] 多声部/多小节 MusicXML 样例解析不崩溃，时值换算正确
