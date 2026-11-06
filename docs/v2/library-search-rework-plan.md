# 曲库中文/流行搜索改造：调研与最新计划

> 起因：线上搜「小星星」返回 0 条；UI 显示“没有匹配的曲目”，连 B 级外链卡片都被吞掉。
> 结论先说：这不是“索引坏了一个字段”，而是 **PDMX 元数据里根本没有中文** + **FTS5 不切中文** + **A 级版权不含中文流行** + **前端把外链卡藏了** 四个问题叠在一起。下面给出证据、取舍和分阶段改造。

## 1. 现场证据（2026-11-06 实测）

### 1.1 PDMX 的 222,804 条元数据

```text
total pieces                 222,804
titles containing CJK        0
composers containing CJK     0
title_pinyin non-empty       0
```

PDMX 是 **英文/拉丁转写** 的社区谱元数据，且部分非 ASCII 标题在源 CSV 里已经损坏（如 `äè½èççå` 这类 mojibake）。所以：

- `小星星` 在 `title`/`composer` 里不可能命中；
- `title_pinyin` 全空，`xiaoxingxing` 也不可能命中；
- FTS5 `unicode61` 不切中文，`LIKE` 回退也没有中文文本可匹配；
- 搜 `贝多芬`/`周杰伦` 同样为 0，不是用户输入问题。

### 1.2 但 PDMX 其实有大量“可中文映射”的曲目

| 中文查询 | PDMX 英文关键词 | 命中数（改造前用英文搜） |
|---|---|---|
| 小星星 | Twinkle Twinkle Little Star | 52 |
| 致爱丽丝 | Für Elise / Fur Elise | 22 |
| 生日快乐 | Happy Birthday | 182 |
| 欢乐颂 | Ode to Joy | 29 |
| 天空之城 | Castle in the Sky | 5 |
| 月亮代表我的心 | Moon Represents My Heart | 3 |
| 茉莉花 | Jasmine Flower | 1 |
| 童话 | Fairy Tale | 2 |
| 小幸运 | A Little Happiness | 1 |
| 匆匆那年 | Fleet of Time | 1 |
| 周杰伦 | Jay Chou | 133 |
| 贝多芬 | Beethoven | 397 |

这说明 **中文搜索的第一层不是“再造曲库”，而是“中文/英文/拼音别名解析”**。改造成本低、覆盖立刻可见。

### 1.3 中文流行（伍佰/洛天依）为什么 A 级没有

实测：

```text
Wu Bai / Wubai        0
Luo Tianyi / Tianyi   0
权御天下/达拉崩吧      0
周杰伦（英文名 Jay Chou）133（但多为英文标题/改编，非中文原曲）
```

原因是 **版权**，不是技术：

- PDMX 只收公版/CC 可再分发谱；中文流行原曲绝大多数在版权保护期。
- **CCMusic 中文流行 midi-wav 库**：官网明确写“涉及版权协议，只对签订协议的大学授权研究使用，之后陆续开放”，不能拿来做公开曲库（[cpop 页面](https://ccmusic-database.github.io/en/database/cpop.html)、[下载页](https://ccmusic-database.github.io/download.html)）。
- **POP909**：909 首中文流行 MIDI，研究数据集；README 未给可再分发许可，且原曲版权复杂，只适合研究，不适合公开托管（[GitHub](https://github.com/ldyim/POP909-Dataset)）。
- MuseScore/虫虫钢琴/Bilibili 有大量中文流行谱，但都要求登录/VIP/人机验证，且 ToS 不允许服务端批量抓取。**只能做外链，不做下载代理**。

### 1.4 前端还有一个独立 bug

`/api/library/search?q=小星星` 实际返回了 `search_cards`（MuseScore/IMSLP/BitMidi 的搜索卡），但 `LibrarySearch.vue` 只把 `results + external_results` 放进列表；`!hasItems` 直接渲染 EmptyState，`search_cards` 从未进入模板。于是“有外链”也显示成“什么都没有”。

## 2. 目标行为（验收口径）

| 查询 | 期望 |
|---|---|
| 小星星 / 一闪一闪亮晶晶 | A 级 Twinkle 结果，标“已按英文别名匹配”，可直接转换 |
| 致爱丽丝 / 献给爱丽丝 | A 级 Für Elise |
| 贝多芬 / 莫扎特 / 巴赫 / 久石让 | A 级作曲家结果 |
| 周杰伦 / 稻香 / 晴天 / 告白气球 | A 级别名命中（有则给），同时给 B 外链 |
| **伍佰** | 至少 10 首中文歌名 B 行 + MuseScore/虫虫/Bilibili 搜索卡 |
| **突然的自我 / 挪威的森林 / 浪人情歌** | 对应 B 行，点击去原站 |
| **洛天依** | 至少 10 首中文歌名 B 行 + 搜索卡 |
| **权御天下 / 达拉崩吧 / 普通disco / 九九八十一** | 对应 B 行 |
| xiaoxingxing / zhaiailisi / wubai / luotianyi | 拼音命中中文别名或 B 行 |
| 繁体（小星星/貝多芬） | OpenCC t2s 后同简体 |
| A 级 0 条但 B 卡存在 | 显示 B 卡，不显示“没有匹配” |
| 无任何 A/B/卡 | 才显示 EmptyState + 上传提示 |

## 3. 已落地的 P0（本次）

### 3.1 查询解析层 `backend/library/aliases.py`

- **OpenCC t2s**：繁体→简体，全角/标点/类型词归一（`钢琴谱`/`简谱`/`口琴谱`/`下载` 等剥离）。
- **pypinyin**：每个中文别名生成全拼 + 首字母，支持 `xiaoxingxing`、`zals`、`wubai`。
- **TITLE_ALIASES / COMPOSER_ALIASES**：约 100 组中文→英文检索词，覆盖小星星、致爱丽丝、卡农、天空之城、生日快乐、欢乐颂、茉莉花、月亮代表我的心、童话、小幸运、周杰伦/林俊杰/邓紫棋/陈奕迅/伍佰/洛天依等。
- `query_variants(q)`：原始查询 → 简体 → 别名英文 → 拼音反查，供 A 搜索逐个尝试；`suggestions(q)` 给空结果 UI 推荐词。

### 3.2 A 级搜索 `backend/library/search.py`

- 对每个 variant 执行原 FTS/LIKE 查询；**第一个有命中的 variant 胜出**。
- 响应增加 `matched_query`、`tried_queries`、`suggestions`；前端显示“已按别名匹配”。
- 不改变 222,804 行数据，纯查询层，重建索引成本为 0。

### 3.3 中文 B 级目录 `scripts/library/seed_cn_catalog.py`

- 145 条中文流行/ACG 歌名，来源只存 **链接**，不存文件：
  - 伍佰 26 首：突然的自我、挪威的森林、浪人情歌、爱情的尽头、你是我的花朵、白鸽、世界第一等、坚强的理由、被动、牵挂、痛哭的人、晚风、孤星泪、如果这都不算爱、你是我的唯一、夏夜晚风、树枝孤鸟、冲冲冲、煞到你、爱情限时批、一生最爱的人、无声的所在、心爱的再会啦、返去故乡、点烟、美丽新世界。
  - 洛天依 32 首：权御天下、达拉崩吧、普通disco、九九八十一、万神纪、大氿歌、牵丝戏、霜雪千年、白石溪、千年食谱颂、追光使者、星愿、一半一半、天行健、天将降大任、繁华唱遍、八辈子、天朝文科生、天朝理科生、神的随波逐流、极乐净土、前前前世、病名为爱、岁月成碑、镜花水月、落花情、梦回还、狐言、逆浪千秋、江山雪、天策枪魂。
  - 周杰伦/林俊杰/邓紫棋/陈奕迅/五月天/薛之谦/李荣浩/毛不易/王菲/张学友/刘德华/周华健/任贤齐/张信哲/孙燕姿/蔡依林/梁静茹/田馥甄/周深/赵雷/朴树/李健/宋冬野/陈粒等。
- 每行 `page_url` 指向 **MuseScore 中文关键词搜索**，`query_url` 指向 **虫虫钢琴搜索**；`license_note` 明确“原站搜索/下载，本站不缓存”。
- 服务端零抓取；B 级 `GET /file` 仍 403。

### 3.4 B 级外链卡

`SEARCH_CARDS` 现在 6 家，默认展示前 5 家：

1. MuseScore（中文曲名可搜；登录/Pro）
2. 虫虫钢琴（中文流行钢琴谱；登录/VIP）
3. Bilibili（视频/专栏找简谱）
4. IMSLP（公版古典）
5. BitMidi（流行/游戏 MIDI）
6. CPDL（合唱）

前端 `LibrarySearch.vue`：

- 渲染 `search_cards`（之前完全没渲染）；
- A 级 0 条但 B 卡存在时，显示“公版库没有收录，去这些站搜”，不再 EmptyState；
- B 行显示歌名/作曲家/来源/许可 + “去原站/下载后拖进来”；
- 拼音/别名命中显示“已按别名匹配：小星星 → Twinkle…”；
- 推荐词 chips（无结果时）；
- placeholder 改为“搜中文 / 英文 / 拼音 / 首字母”。

### 3.5 实测结果（生产库）

```text
小星星     A 28   matched=Twinkle Twinkle Little Star
致爱丽丝   A 8    matched=Für Elise
贝多芬     A 397  matched=Beethoven
周杰伦     A 6    matched=Jay Chou
稻香       A 6 + B 1
伍佰       A 0 + B 20（DB 内 26 首）
洛天依     A 0 + B 20（DB 内 31 首）
突然的自我 A 0 + B 1
权御天下   A 0 + B 1
wubai      A 0 + B 20
xiaoxingxing A 28 matched=Twinkle Twinkle Little Star
```

## 4. 数据来源与取舍

| 来源 | 中文覆盖 | 许可/可用性 | 结论 |
|---|---|---|---|
| PDMX（222,804） | 0 中文标题；英文古典/西文流行 | CC0/PD | **A 级主力**；靠别名映射中文 |
| CCMusic 中文流行 midi-wav | 数百首中文流行 | 版权协议，仅签约大学 | **不能公开托管**；只可作为未来合作方向 |
| POP909 | 909 首中文流行 MIDI | 研究数据集，许可不明 | **不公开托管**；可离线研究 |
| MuseScore | 大量中文流行社区谱 | ToS/Cloudflare/登录 | **B 外链**（搜索跳转） |
| 虫虫钢琴 | 中文流行钢琴谱 | 登录/VIP | **B 外链** |
| Bilibili | 视频/专栏里的简谱 | 按视频 | **B 外链** |
| IMSLP / BitMidi / CPDL | 西文/古典/游戏 | 公版或不明 | **B 外链补充** |
| 用户上传 | 任意 | 用户自担 | **始终保留**的兜底 |

> 结论：**不存在“免费、可公开再分发、覆盖中文流行”的 MIDI 大库**。要做“搜得到”，现实的高质量方案是 **A 级别名映射 + 中文 B 级目录 + 原站搜索卡 + 用户上传**，而不是继续等一个不存在的开放中文流行 MIDI 数据集。

## 5. 分阶段计划

### P0（本次，已落地）
- 别名/pinyin/OpenCC 查询解析；
- 147 条中文 B 目录；
- 6 家 B 搜索卡；
- 前端 cards/suggestions/别名提示/空态修复；
- 测试：后端 `tests/test_library_cn_search.py`；线上 smoke。

### P1（下一步，1–2 天）
- 中文 B 目录扩到 500–1000 首（周杰伦/林俊杰/邓紫棋/陈奕迅/五月天/薛之谦/李荣浩/毛不易/王菲/孙燕姿/梁静茹/田馥甄/周深/赵雷/朴树/李健/宋冬野/陈粒/许嵩/汪苏泷/房东的猫/隔壁老樊等）。
- 加 **MusicBrainz/Wikidata 构建期别名**：用中文名/英文名/别名补全，缓存到 `data/library/aliases.json`，不请求时联网。
- 加 **中文 bigram FTS5 字段**（`search_terms`），避免只靠 LIKE；支持 1 字查询、错别字、繁体。
- 加 **搜索日志/零结果日志**（只记录匿名 query），按真实查询补别名。
- 加 **拼音首字母 fuzzy**（`xxx`、`zals`）、英文/中文混合（`周杰伦 Jay`）。
- UI：B 行增加“在虫虫搜 / 在 MuseScore 搜”两个入口；Provider 过滤真正生效。

### P2（内容/合作，3–4 周）
- 与 CCMusic/POP909 作者沟通研究/授权镜像；若拿到书面许可，导入 A 级中文流行（含 MIDI + 指法转换）。
- 与虫虫钢琴/曲谱站谈 API/联盟合作；拿不到就保持 B 外链。
- 用户贡献/纠错：上传自己拥有的谱，标注来源与许可；审核后进 A 级。
- 中文歌曲结构/歌词/副歌识别（音频 L2）另立切片，不混进搜索。

## 6. 验收测试矩阵

| # | 查询 | 期望 |
|---|---|---|
| 1 | 小星星 | A≥1，matched=Twinkle… |
| 2 | 致爱丽丝 | A≥1，matched=Für Elise |
| 3 | 贝多芬 | A≥100，matched=Beethoven |
| 4 | 周杰伦 | A≥1 或 B≥5 |
| 5 | 稻香 | A≥1 或 B≥1 |
| 6 | **伍佰** | B≥10，含“突然的自我/挪威的森林” |
| 7 | **突然的自我** | B≥1 |
| 8 | **洛天依** | B≥10，含“权御天下/达拉崩吧” |
| 9 | **权御天下** | B≥1 |
| 10 | **达拉崩吧** | B≥1 |
| 11 | wubai | B≥10 |
| 12 | luotianyi | B≥10 |
| 13 | xiaoxingxing | A≥1 |
| 14 | 繁体 貝多芬 | A≥100 |
| 15 | 无结果 query | 至少 5 张 B 卡，不显示“没有匹配” |
| 16 | 空 query | 热门 A 列表，不报错 |

自动化：`pytest tests/test_library_cn_search.py`；线上 smoke：
```bash
curl -s 'http://127.0.0.1:8010/api/library/search?q=伍佰&page_size=3'
curl -s 'http://127.0.0.1:8010/api/library/search?q=洛天依&page_size=3'
```

## 7. 风险与边界

1. **B 站/虫虫/MuseScore 可能人机验证/登录/VIP/地区限制**；我们只保证“搜得到、跳得过去”，不保证原站一定免费可下。
2. **中文流行 A 级仍不会多**：版权是硬约束；要“站内转换中文流行”，只能等授权或用户自传。
3. **别名表是人工维护的**：长尾歌名会漏；P1 用 MusicBrainz/Wikidata + 零结果日志补。
4. **PDMX 的 mojibake 标题不自动修复**：源 CSV 已损坏，修复风险高；中文查询走别名/ B 目录，不依赖它。
5. 不抓取、不代理、不缓存 B 站文件；B 级 `file` 接口保持 403。

## 8. 一句话

**“中文搜不到”不是再买一个曲库能解决的；是把中文查询翻译成 PDMX 的英文标题、把中文流行诚实地做成 B 级外链、并把外链真正显示出来。** 这三件事 P0 已经做了，伍佰/洛天依现在能搜到歌名并跳原站；下一步是把目录和别名扩到千级，并争取中文流行的正式授权。
