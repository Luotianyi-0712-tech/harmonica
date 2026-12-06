# 复用检索（2qupu provider）

查询词：`2qupu 爬虫 github`、`爱曲谱网 2qupu 下载 脚本`、`2qupu 曲谱 API`、GitHub API `search/repositories?q=2qupu`。

| # | 候选 | URL / 来源 | License | 最近活动 | 覆盖需求 | 结论 |
|---|---|---|---|---|---|---|
| 1 | 本项目现有 `backend/library/score_sites.py` provider 抽象 + `/api/score-sites/*` + `notation='site'` | 本仓库 | 本项目 | 本仓库 | 搜索/详情/图片代理/One-click OMR 契约都已具备 | **采用**。只加第二个 provider 和最小泛化，不引新依赖 |
| 2 | `iSharpener/qupu_reptile` | https://github.com/iSharpener/qupu_reptile | 未见明确 LICENSE（GitHub 页面未标注） | 2023 仓库，Selenium 时代脚本 | 中国曲谱网图片抓取 | 不采用：Selenium/Chrome 重、无 2qupu 适配、license 不明；仅参考“防盗链需 Referer”经验 |
| 3 | 学术原型（MDPI Computers 2026, MSMP/Jianpu extraction） | https://www.mdpi.com/2073-431X/15/5/298 | 论文（非代码许可） | 2026 | 提到 2qupu.com 作为数据源，无公开可复用抓取器 | 不采用：无代码/无维护，不能作为依赖 |
| 4 | Python `beautifulsoup4`（解析搜索/详情 HTML） | PyPI | MIT | 活跃 | HTML 解析 | 不采用：项目已有 stdlib `HTMLParser` 解析器，避免为两个简单页面加依赖 |

## 采用方案

- **复用现有内部 seam**：provider registry、`_request`（HTTPS/host allow-list/size caps）、`/api/score-sites/*`、ImagePage 的 `pick-image` → OMR 流程。
- 新增 2qupu 配置 + 两个解析函数（搜索/详情），不复制 jianpujia 的运输层。
- 图片防盗链通过 provider 级 `referer` 解决（`file.2qupu.com` 直接 GET 403，带 `https://www.2qupu.com/` 200）。
- 无新增 Python/npm 依赖。

## 上游事实（2026-12-06 实测）

- 搜索：`GET https://www.2qupu.com/index.php?m=search&c=index&a=init&typeid=1&siteid=1&q=<q>`，结果 `<ul class="list_box"><li><h5><a href="https://www.2qupu.com/<category>/<date>/<id>.html">…`。
- 目标页：`/tongsu/20160927/5755.html`，`<h1>出塞曲（席慕蓉词 李南华曲）`，图片 `https://file.2qupu.com/2016/0927/201609272329335.gif`（实际 WebP）。
- 防盗链：无 Referer 403；带 `Referer: https://www.2qupu.com/` 200，`content-type: image/webp`。
- 同页多图：`后来` 3 张、`北方女王` 2 张；详情页 `<img>` 列表可直接复用。
- 全站目录：无 sitemap；栏目的列表页 `/tongsu/2.html`… 每页 30 条，首类有 `count` 和总页数；观察 30 个叶子分类合计约 **27,299 条**（民歌 7,363、通俗 6,067、少儿 2,165、合唱 1,892、吉他 1,873…）。因此采用“栏目元数据索引 + 详情按需取图”，不做全站图片预抓。
