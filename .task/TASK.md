# 接入爱曲谱网（2qupu.com）曲谱搜索与一键转换

## 需求复述

主人发现 `https://www.2qupu.com/tongsu/20160927/5755.html`（爱曲谱网《出塞曲》简谱），希望：

1. 先调研这个站怎么用（搜索/详情/图片/防盗链）；
2. 把我们站图片页的“在线简谱站”搜索扩展到爱曲谱网；
3. 搜索结果能一键取谱、识别、转换成口琴谱/导出口琴谱；
4. 以这个《出塞曲》页面为验收例子，至少能搜到并成功转换。

**我确定：** 目标页是简谱图片，直链在 `file.2qupu.com`，直接 GET 会 403，带 `Referer: https://www.2qupu.com/` 后 200（WebP 60,162B）。现有 OMR `notation='site'` 对该图实测 147 音、46/53 小节，转换链路可行。

**待定：** 是否要把 2qupu 的所有分类（通俗/吉他/电子琴等）都列出；本期先支持“全部曲谱/简谱/吉他谱”三档，吉他六线谱仍按既有策略只给外链、不强行 OMR。

## 验收标准

| AC | 操作/命令 | 期望结果 |
|---|---|---|
| AC1 | `GET /api/score-sites/providers` | 返回 `jianpujia` + `2qupu`；2qupu 有 label、homepage、`searchable=true`、`direct_image=true`、kinds 含 `qupu/jianpu/jitapu`、`image_hosts=['file.2qupu.com']` |
| AC2 | `GET /api/score-sites/search?source=2qupu&kind=qupu&q=出塞曲`（或 `kind=jianpu`） | 至少 1 条；title 含“出塞曲”，`detail_url` 为 `https://www.2qupu.com/tongsu/20160927/5755.html`，`image_urls` 至少 1 条且 host=`file.2qupu.com`，`downloadable=true` |
| AC3 | 2qupu 搜索 `kind=jitapu` / `kind=jianpu` | `jitapu` 只返回 `/jita/` 结果；`jianpu` 排除 `/jita/`；`qupu` 返回全部；空结果有可读 warning |
| AC4 | `GET /api/score-sites/detail?source=2qupu&url=<target>` | title 含“出塞曲”；`image_urls` ≥1；kind=`jianpu` |
| AC5 | `GET /api/score-sites/image?source=2qupu&url=<file.2qupu...>` | 200；content-type 为 image/webp 或 image/gif；bytes > 10KB；请求实际带 `Referer: https://www.2qupu.com/`；非白名单 host 返回 403 |
| AC6 | 对目标图调 `analyze(..., notation='site')`（或经 `/api/jobs/omr`） | `notation=jianpu`、`partial=false`、melody ≥100 音、`measures_ok/checked` ≥ 40/53；不出现 ERR_FORMAT |
| AC7 | 前端图片页：源选“爱曲谱网”→搜“出塞曲”→结果卡片“在线识别” | 面板显示 2qupu 源和结果；点击后取图并进入 OMR，最终结果工作台出现可播放/导出的口琴谱；简谱之家原有搜索仍正常 |
| AC8 | 全量 `pytest -q --ignore=tests/e2e`、`npm --prefix frontend test`、`npm run build` | 0 failed；build 成功 |
| AC9 | Windows 真实浏览器按用户路径操作（新 AGENTS §8） | L2/L3：Windows Chrome 打开 Tailscale 8448 → 图片页 → 爱曲谱网 → 搜出塞曲 → 在线识别 → 出现结果；每步截图进 `E:\root\evidence\...`；fresh-context 验收员全 PASS |
| AC10 | `python tools/index_2qupu.py` 全量建索引 + `GET /api/score-sites/providers` | 本地 catalog ≥25,000 条；providers[2qupu].catalog.count 与实际一致；`search?source=2qupu&q=出塞曲` 命中且 `catalog_hits=true`（不依赖上游搜索）；分类/作词/作曲/演唱可搜 |
| AC11 | 全站目录重建/增量 | 索引工具可重跑、原子替换、失败不破坏旧库；catalog 测试与 provider 测试通过；索引为 metadata only，不落图片 |

## 范围

**做：**
- `backend/library/score_sites.py`：新增 2qupu provider、GET 搜索、详情图解析、Referer、kind 过滤、host 白名单；
- `backend/library/score_catalog.py` + `tools/index_2qupu.py`：把 2qupu 全站 30+ 分类的元数据（标题/详情 URL/分类/词曲/演唱/日期）索引成本地 SQLite，搜索优先本地、缺库/无结果再回退上游；图片仍按需代理；
- `backend/routers/score_sites.py`：kind 允许 `qupu`；
- `frontend/src/components/ScoreSitePanel.vue`（仅在需要时）：源/类型动态选项已支持，验证即可；
- 测试：新增 2qupu fixture/单测；必要时更新现有 provider 测试；
- 线上部署 + Windows 验收 + 独立验收。

**不做：**
- 不抓取全站/不做批量爬虫、不绕过登录/付费/反爬；
- 不把 2qupu 曲谱写入 library.db 或对外分发；本地 catalog 只存元数据，不存图片/音频；
- 不改变吉他六线谱“只外链”的既有策略；
- 不重构现有 Provider 抽象（只做最小泛化）。

## 假设

- 2qupu 搜索无需登录；图片防盗链只检查 Referer/UA。
- 目标页 147 音的 OCR 结果作为“可转换”的证据；不要求音符级 100% 准确，保留人工校正。
- Windows 机器在线且 DSH-Interactive 可用；若不可用，按 AGENTS 写 BLOCKED，不用 Linux 冒充。

## git

分支：`task/2qupu-provider`
基线：`v2` @ `345eb32`
提交：每个 AC 组至少一个 commit，message 带 `AC<n>`。
