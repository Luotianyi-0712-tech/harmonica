# 验收记录（2qupu provider + 全站曲库）

| AC | 命令/操作 | 结果 | 证据 |
|---|---|---|---|
| AC1 | `curl /api/score-sites/providers` | PASS：返回 jianpujia + 2qupu；2qupu catalog count=27320, kinds=qupu/jianpu/jitapu, image_hosts=file.2qupu.com | `/tmp/prov3.json`（本机） |
| AC2 | `curl /api/score-sites/search?source=2qupu&kind=qupu&q=出塞曲` | PASS：1 条；标题“出塞曲（席慕蓉词 李南华曲）”；detail_url=…/5755.html；image_urls=file.2qupu…；catalog_hits=true | `/tmp/search3.json` |
| AC3 | `search?source=2qupu&kind=jitapu&q=童话` / `kind=jianpu` | PASS：jitapu 只返回 /jita/；jianpu 排除 /jita/；空结果 warning | `/tmp/jita.json`；单测 `test_parse_search_kind_filters` |
| AC4 | `curl /api/score-sites/detail?source=2qupu&url=<target>` | PASS：title/1 张图/kind=jianpu | 单测 `test_parse_detail...`；live detail |
| AC5 | `curl /api/score-sites/image?source=2qupu&url=<image>` | PASS：HTTP 200，`image/webp`，60,162B；Referer 单测；foreign host 403 | `/tmp/2qupu_headers.txt`；`test_fetch_image_sends_2qupu_referer` |
| AC6 | 目标图 `analyze(notation='site')` / OMR job | PASS：147 音、53 小节、partial=false、无 ERR_FORMAT | 本机 `analyze` 输出；浏览器结果“旋律 147 个音” |
| AC7 | 前端 Linux Chrome：图片页→爱曲谱网→搜出塞曲→在线识别 | PASS：显示本地曲库 27,320 首；结果卡“出塞曲”；识别后结果 147 音；简谱之家原有测试不回归 | Chrome 页面；frontend 66 tests |
| AC8 | `pytest -q --ignore=tests/e2e`；`npm test`；`npm run build` | PASS：**552 passed / 1 skipped**；前端 **66 passed**；build 成功 | 命令输出；`frontend/dist` |
| AC9 | Windows 真实浏览器交互 | **BLOCKED**：Windows DSH `deepseek-v4.1-flash` 429 月额度；DSH-Interactive 无法启动。headless Chrome 能打开/搜索/取图，但 OMR 提交在 headless 下未完成；未冒充 PASS | `/home/luo/dsh/bridge/results/2qupu-gui-001/`；`E:\root\evidence\harmonica-tab\20261206-2qupu-headless\` 4 张截图 |
| AC10 | `tools/index_2qupu.py` 全量 + provider | PASS：**27,320** 条，32 分类，DB 10MB；`catalog_hits=true` 搜到目标；词/曲/演唱可搜 | `2qupu.sqlite`；`score_catalog.status()` |
| AC11 | 索引工具/测试 | PASS：原子替换；失败保留旧库；元数据 only；catalog + provider 测试 48 passed | `tests/test_score_catalog.py`、`tests/test_score_sites_2qupu.py` |

## 未验/注意

- **Windows L2/L3 未验**（AC9）：额度 429，需要主人恢复 Windows DSH 额度后重跑 `2qupu-gui-001`（job 已放在 `/home/luo/dsh/bridge/jobs/2qupu-gui-001`，清理 outbox 后重派）。
- headless Chrome 的 OMR 提交问题只出现在 Windows headless；Linux Chrome 与 Windows curl POST 均成功，未定位为产品 bug，但需 Windows 可见浏览器复核。
- 索引为全量重建，非增量；新曲需重跑工具（约 4–5 分钟）。
