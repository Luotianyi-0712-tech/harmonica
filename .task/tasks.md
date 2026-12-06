# 任务拆解（M）

| # | 工作包 | AC | 写范围 | 依赖 | Owner | 状态 |
|---|---|---|---|---|---|---|
| 1 | 2qupu provider + 搜索/详情解析 + Referer | AC1–AC5 | `backend/library/score_sites.py`, `backend/routers/score_sites.py` | REUSE | lead | pending |
| 2 | 离线 fixture/单测 + 现有 provider 回归 | AC1–AC5, AC8 | `tests/test_score_sites.py`（或新文件）、fixture | 1 | lead | pending |
| 3 | 前端源/类型选择 + 一键识别验证 | AC7 | `frontend/src/components/ScoreSitePanel.vue`（仅必要处） | 1 | lead | pending |
| 4 | 部署 + 浏览器 E2E + Windows L1/L2/L3 | AC6–AC9 | 服务、Windows evidence | 1–3 | lead | pending |
| 5 | 独立验收（fresh context） | AC1–AC9 | 只读 | 1–4 | verifier | pending |

## 接口契约

- `providers()[].kinds` 仍为 `{id,label}`；新增 `qupu` 只对 2qupu 有效。
- `search(q, source='2qupu', kind='qupu'|'jianpu'|'jitapu')`：`items[]` 字段保持现有结构（id/title/source/source_label/kind/kind_label/detail_url/image_urls/image_count/downloadable/license_note）。
- `fetch_image` 必须使用 provider 级 Referer；不改图片代理的 SSRF/size/content-type 防线。
- 详情 `kind`：`/jita/` → `jitapu`，其余 → `jianpu`；吉他六线谱仍由 ImagePage 拒绝 OMR、保留“去原站”。

## 非目标

- 不做全站爬取、不绕过登录/付费、不写库、不批量分发。
- 不改 `engine/melody.py`、`engine/omr/*`、`tools/jianpu_omr_rapid.py`。
