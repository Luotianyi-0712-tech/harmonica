# v2 P0 验收报告（2026-11-06）

> 分支 `v2`；部署 systemd `harp-tab.service`（127.0.0.1:8010），Tailscale `https://home-nas.tail4c9a02.ts.net:8448/`。
> 本报告只覆盖已实现并实测的部分；未完成的 P1 在最后一节明确列出，不把“计划”写成“已做”。

## 1. 测试总览

| 层 | 结果 | 说明 |
|---|---|---|
| 后端 pytest | **433 passed, 1 skipped**（109s，含中文搜索） | 含解析/Score/简谱/文本/曲库/OMR/音频/API/jobs |
| 前端 Vitest | **37 passed / 10 files** | api、useSession、useJob、JianpuCanvas、抽屉、复核门禁、导出、路由 |
| 前端 build | 成功 | `dist/index.html 1.10kB`、CSS 39.99kB、JS 182.51kB |
| 端到端 harness | **8/8 passed** | `scripts/e2e/run_full_chain.py --all`（含中文搜索） |
| OMR slow（homr 真模型） | 1 passed / 109s / 峰值 1.19GB | `OMR_SLOW=1 pytest tests/test_omr_homr.py -m slow` |
| 音频真模型 | 60s 端到端 9–10s / 峰值 390MB | basic-pitch ONNX，合成单旋律 F1 0.93 |

## 2. 实测业务数字

### 曲库（M6）
- PDMX 全量入库：**222,804 首 / 1,017MB MIDI / 库文件 1.3GB / 213.7 秒**，跳过 31,231 条许可冲突。
- `/api/library/search?q=minuet` → 681 条；生产库 240ms 量级（冷启动首查略慢）。
- A 级转换示例：Mozart Minuet 114 events，`harp-tab/v2`，CC0/Public Domain 元数据保留。
- B 级：80 条 IMSLP 外链 + MuseScore/IMSLP/BitMidi 原站搜索卡；B 级 `GET file` 403，无服务端抓取。

### 图片 OMR（M7）
- 简谱 `twinkle.jianpu.png`：14/14 音、4/4 小节全对、~6s。
- 五线谱 `cwmrhondda_p2.png`：homr 成功，melody 126 音 / 29 小节，`measures_ok 16/29`，整链 106–152s。
- 封面负例 `cwmrhondda.png`：`unknown 0.46` → 422「看起来是文字或封面，不是乐谱」。
- 六线谱 → 明确「暂不支持自动识别」；oemer 标 broken 且不进默认链；PDF 先 300dpi 渲染。


### 中文/流行搜索（2026-11-06 返工）
- 旧问题：PDMX 222,804 条 **0 条中文标题 / 0 条拼音**；FTS5 不切中文；前端又没渲染 `search_cards`，所以「小星星」显示 0 条。
- 修复：`backend/library/aliases.py`（OpenCC 简繁 + pypinyin 全拼/首字母 + 100 组中英别名）、`search.py` 逐 variant 匹配、`external.py` 中文 B 行/拼音/搜索卡、`LibrarySearch.vue` 渲染 cards/suggestions/别名提示。
- 中文 B 目录：145 条（伍佰 26、洛天依 32、周杰伦/林俊杰/邓紫棋/陈奕迅/五月天等），只存原站搜索链接，不抓取文件。
- 实测：小星星 A 28（matched Twinkle…）、致爱丽丝 A 8、贝多芬 A 397、周杰伦 A 6；伍佰 B 26/洛天依 B 32；突然的自我、挪威的森林、权御天下、达拉崩吧、普通disco、九九八十一均能搜到 B 行；`wubai`/`xiaoxingxing` 拼音可用。
- 新增测试：`tests/test_library_cn_search.py`（4 条）、`frontend/tests/librarySearch.test.js`（2 条）。
- 方案与调研：`docs/v2/library-search-rework-plan.md`。

### 音频 L1（M8）
- 8 秒合成旋律：`/api/jobs/audio` 成功，16 events，阶段 decode→transcribe→quantize→key→score→render。
- 复音输入：`polyphonic_suspected=true` + warning，不崩。
- 不做副歌/伴奏分离/demucs（按 M8 边界）。

### 简谱/文本（M2/M3）
- 标准 A4 2480×3508@300dpi；PDF A4 多页；SVG viewBox 正确；CJK 标题正常；前端支持多页"上一页/下一页"预览（长谱如 Someone You Loved 2 页）。
- 标题居中、词曲/页码右对齐、meta 左对齐；自然宽度打包 + 行内拉伸避免密集 16 分音符重叠。
- f01–f12 fixtures + golden SVG；三连音、跨小节延音、弱起、休止、6/8、小调 `1=C`、和声小调 `#5` 均有断言。
- `text_v2` 双行块可回贴：legacy tab 标节奏有损；v2 块往返 `pitch/rhythm/key` 全 true。

## 3. 线上 smoke

```bash
curl -fsS http://127.0.0.1:8010/api/health
curl -fsS "http://127.0.0.1:8010/api/library/search?q=minuet&page_size=2"
curl -fsS https://home-nas.tail4c9a02.ts.net:8448/api/health
```

已实测：
- `/` 200；`/api/health` 200；`/api/library/search` 200；Tailscale 8448 → 8010 200。
- 曲库转换、目标切换、互转、图片/音频 job、五格式导出均在 8020/8010 实测通过（M5 报告 + Lead 复核）。

## 4. 仍未完成 / P1 清单

1. **完整 32 条 T1–T10 验收语料**（中文搜索已补 4+2 条）：当前 E2E 为 7 条核心链（3 个 MusicXML、互转、曲库、简谱 OMR、音频）；真实钢琴谱照片/多页 PDF/真实录音语料、指标阈值尚未全量跑。
2. **简谱排版观感**：自然宽度打包 + 行内拉伸已解决重叠；标题/词曲/页码/meta 对齐已修；仍可继续 polish 末小节留白、个别梁的视觉连续性。
3. **OMR 质量**：五线谱 16/29 小节拍数正确，低于测试计划 clean ≥0.90 的目标；需要纠正/进一步改进和弦折叠与小节切分。
4. **音频真实录音**：只测合成单旋律；真实口琴/长笛/流行歌 F1 未测。
5. **P1 功能**：反复/房子展开、歌词、整小节休止专用符号、MusicXML 导出、Audiveris、音频 L2、完整 B 级精选目录。
6. **性能**：大曲目 payload ~2MB、7k SVG 节点；前端已折叠 review，但可视行虚拟化未做。

## 5. 回滚

- 备份：`~/backups/harp-tab-pre-v2-20261106-141443.tar.gz`
- 基线：`baseline/wip-2026-11-06`
- 回滚命令见 `deploy/README.md`；数据目录 `/home/luo/harp-tab-data` 不删。
