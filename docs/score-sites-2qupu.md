# 爱曲谱网（2qupu.com）接入说明

## 是什么

图片页「在线简谱站」的第二个曲谱来源。除按关键词走 2qupu 自己的搜索外，本机还维护一份
**全站元数据目录**：32 个叶子栏目、约 **27,320** 首（2026-12-06 索引），搜索优先查本地，
命中后按需抓取详情页和原图；本地没有结果时再回退上游搜索。

- 目标示例：`https://www.2qupu.com/tongsu/20160927/5755.html`（《出塞曲》，简谱）
- 站点分类：民歌/通俗/美声/合唱/少儿/钢琴/电子琴/手风琴/萨克斯/长笛/铜管/笛箫/古筝古琴/
  吉他/葫芦丝/二胡/琵琶/扬琴/口琴/提琴/架子鼓/尺八/京剧/越剧/黄梅戏/花鼓戏/豫剧/评剧/
  二人转/昆曲/锡剧/其他
- 2qupu 没有 sitemap；栏目列表页 `/tongsu/2.html` 等每页 30 条，首类带 `count` 和总页数。

## 数据与版权

- 本地 catalog 只存 **元数据**（标题、详情 URL、分类、词/曲/演唱、发布日期），不存图片、音频。
- 图片通过现有 `/api/score-sites/image` 代理按需下载，不落盘、不建图片库。
- 仅供个人学习/研究；版权归原站与作者，本站不提供商业分发。上线页面保留原站详情链接。
- `file.2qupu.com` 有防盗链：直接 GET 403，必须带 `Referer: https://www.2qupu.com/`；
  服务端已按 provider 配置处理。

## 构建/更新本地目录

```bash
# 全量（约 4–5 分钟，900+ 列表页；失败不会破坏旧库）
.venv/bin/python tools/index_2qupu.py

# 只重建某几个栏目（调试用）
.venv/bin/python tools/index_2qupu.py --categories tongsu,jita --max-pages 3

# 指定位置（默认 /home/luo/harp-tab-data/score_sites/2qupu.sqlite）
.venv/bin/python tools/index_2qupu.py --out /tmp/2qupu.sqlite
```

索引写入临时文件后原子替换；服务端读不到 DB 时自动回退上游搜索。重建后无需重启服务
（每次 provider/search 读取 DB 文件；status 会显示新 count）。

## API

```bash
GET /api/score-sites/providers
GET /api/score-sites/search?source=2qupu&kind=qupu&q=出塞曲
GET /api/score-sites/search?source=2qupu&kind=qupu&q=https://www.2qupu.com/tongsu/20160927/5755.html
GET /api/score-sites/detail?source=2qupu&url=<detail>
GET /api/score-sites/image?source=2qupu&url=<file.2qupu.com image>
```

`search` 返回体带 `catalog_hits: true` 表示命中本地目录；`providers[].catalog` 带
`available/count/updated_at/categories`。前端在「爱曲谱网」源下方显示“本地曲库已收录 N 首”。

## 已知限制

- 目录每页 30 条、栏目页无 sitemap；全量重建需要数百次请求，默认 0.15s 间隔。新曲要重新跑索引。
- 只索引元数据；图片/OMR 逐首按需，首次取图 + 识别约 20–40s。
- 吉他六线谱仍按既有策略只给“去原站”，不强行跑 OMR。
- 2qupu 搜索页/详情页均为中文 UTF-8；上游可能按 UA/Referer 返回 gzip，传输层已解压。
