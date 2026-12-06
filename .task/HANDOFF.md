# 交接（2qupu）

**最贵的三处认知成本**

1. 2qupu 没有 sitemap：全站目录靠 32 个栏目列表页（每页 30 条，约 900+ 页）拼成；`tools/index_2qupu.py` 是唯一入口。
2. 图片有防盗链：`file.2qupu.com` 必须带 `Referer: https://www.2qupu.com/`；provider 配置的 `referer` 是硬约束。
3. 搜索有两条路径：本地 catalog（`catalog_hits=true`）优先，缺库/无结果才回退 2qupu 搜索；不要只改其中一条。

**一条简化建议**：要加第三个谱站，只需要在 `_PROVIDERS` 加 config + 一个搜索 HTML parser；运输/详情/图片代理/OMR 取图都不要复制。

**回滚**：`git revert <本次 commit>`；索引 `rm /home/luo/harp-tab-data/score_sites/2qupu.sqlite` 后服务自动回退上游；前端 rebuild + `systemctl restart harp-tab`。
