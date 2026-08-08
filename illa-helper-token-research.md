# illa-helper 插件 Token 消耗研究报告

> 研究日期:2026-08-03
> 研究对象:xiao-zaiyi/illa-helper(浸入式学语言助手浏览器插件)
> 研究方式:克隆源码逐文件分析(commit `2a6c3d6`,master 分支,v1.8.2)+ GitHub Issues 检索
> 研究问题:为什么该插件 token 消耗比日常 AI 对话/翻译快很多?是否有 bug?有何改进空间?

---

## 1. 项目概况

| 项目 | 内容 |
|---|---|
| 仓库 | https://github.com/xiao-zaiyi/illa-helper |
| 名称 | Immersive Language Learning Assistant(浸入式学语言助手) |
| 类型 | 浏览器扩展(Chrome/Edge/Firefox,基于 WXT + Vue 3 + TypeScript) |
| 星标 | 约 2.9k,153 forks,MIT 协议 |
| 版本 | 1.8.2(2026-07-02 最后推送) |
| 核心功能 | 基于"可理解输入"(i+1)理论,用 LLM 智能选取网页中的词语/短语,替换成目标语言译文,支持发音悬浮框、词义解释、TTS、懒加载等 |

**一句话架构**:content script 把页面 DOM 按段落分割(每段默认 ≤400 字符),每一段**单独发一次 LLM 请求**;请求通过 background service worker 代理转发到 OpenAI 兼容接口或 Google Gemini。另有"段落翻译模式"(整段翻译)和"悬浮词义解释"(每个词一次 LLM 请求)。

---

## 2. LLM 调用方式分析(带代码引用)

插件共有 **3 个独立的 LLM 调用入口**,全部走统一的 `UniversalApiService`:

### 2.1 单词替换模式(默认模式,逐段调用)

- 分段:`ContentSegmenter` 将页面分割为每段 ≤`maxSegmentLength`(默认 **400 字符**),`minSegmentLength` 20,小段合并。
  - 来源:`src/modules/processing/ContentSegmenter.ts:23-27`、`src/modules/shared/constants/defaults.ts:83`(`maxLength: 400`)
- 每段一次 API 调用,`ProcessingCoordinator` 以 **batchSize=8 并发**批量处理:
  - 来源:`src/modules/processing/ProcessingCoordinator.ts:165`(`const batchSize = 8;`)
- 每次请求携带完整系统提示词(`PromptService.getUnifiedPrompt`,约 600 个英文单词 ≈ **700+ tokens**)+ 用户消息(仅 400 字符文本):
  - 来源:`src/modules/api/providers/OpenAIProvider.ts:30-46`、`src/modules/core/translation/PromptService.ts:23-117`
- **未设置 `max_tokens`**:`OpenAIProvider` 的请求体只有 `model/messages/temperature`,无输出上限(对比同文件的其他入口都设置了上限,见下)。
  - 来源:`src/modules/api/providers/OpenAIProvider.ts:36-52`
- 限流器 `rateLimiter` 以 `requestsPerSecond` 创建,而该值**默认 0 = 关闭限流**:
  - 来源:`src/modules/api/providers/OpenAIProvider.ts:54-58`、`src/modules/shared/ApiConfigHelpers.ts:66`(`requestsPerSecond: 0`)

### 2.2 段落翻译模式(整段直译,每段一次调用)

- 每段(≤3000 字符)单独调用一次 API,每批 5 个并发,批间 200ms 延迟:
  - 来源:`src/modules/core/translation/ParagraphTranslationService.ts:42-43,206-235`、`ParagraphTranslationApi.ts:149-186`(concurrency=3)
- Prompt 为固定模板(约 100 tokens)+ 段落原文,同样**无 `max_tokens`**:
  - 来源:`src/modules/core/translation/ParagraphTranslationApi.ts:16-25`

### 2.3 悬浮词义解释(每次 hover 新词一次调用)

- 每个未缓存单词一次 AI 请求,`maxTokens: 100`,带约 180 tokens 的中文 system prompt:
  - 来源:`src/modules/pronunciation/translation/AITranslationProvider.ts:109-132`

### 2.4 明确排除的假设(未发现这些行为)

| 假设 | 结论 | 证据 |
|---|---|---|
| 历史对话/全文上下文反复塞入请求 | **否**。每次请求仅含"系统提示 + 当前一段文本",无对话历史、无学习进度、无全文 | `OpenAIProvider.ts:38-43` 消息仅 2 条 |
| 多轮重试导致请求翻倍 | **否**。`sendApiRequest` 无任何重试逻辑;失败仅返回原文 | `src/modules/api/utils/requestUtils.ts:12-63`、`TextReplacerService.ts:221-230`(注释:"简化后不再有降级逻辑") |
| 同时调用多个模型/代理回退 | **否**。只使用 `activeApiConfigId` 对应的单一配置 | `UniversalApiService.ts:421-447` |
| 语言检测消耗 LLM token | **否**。用浏览器本地 `browser.i18n.detectLanguage`,零成本 | `LanguageService.ts:225-243` |
| 上下文压缩/重写逻辑 | **无**。不存在任何压缩逻辑 | 全库检索无相关代码 |

---

## 3. Token 消耗高的根因分析

> 结论先行:**不是某一个 bug,而是"逐段调用 × 大系统提示 × 无输出上限 × 缓存易失效"四个设计因素叠加**导致的系统性低效。以下按影响排序。

### 根因 1:请求次数 ≈ 段落数,一个页面几十到上百次调用(最大头)

- 单词模式默认每 400 字符一段;一个 5000 词的英文新闻页约 3.5 万字符 ≈ **90 段 ≈ 90 次 API 请求**;每段 100-400 字符内容却要各付一次"起步价"(固定 system prompt)。
- 段落模式同样"一段一请求",一篇长文 30-60 段 = 30-60 次请求。
- 对比:日常 AI 对话一次请求就是几千 tokens;而本插件**一次页面翻译 = 数十次请求**,每次还都带完整指令。

### 根因 2:系统提示词占比畸形(输入中 85% 以上是"废话")

- `getUnifiedPrompt()` 拼接 5 大段指令(基础指令、任务规则 6 条、6 个等级定义、格式要求、示例+语言名),约 **700+ tokens**。
- 而每次实际翻译内容只有 400 字符 ≈ 100-150 tokens。
- 即:**每发 100 tokens 的翻译请求,实际要付 ~850 tokens 的账单**,其中 82% 是重复发送的固定指令。段数越多,浪费越大(90 段 × 700 = **6.3 万 tokens 纯提示词开销**)。

### 根因 3:替换请求无 `max_tokens`,输出不受控

- 单词替换请求体**没有 `max_tokens`**(OpenAIProvider.ts:36-52),模型可输出到上下文上限;若模型"话痨"或解析兜底失败,输出 token 会远超预期。
- 对比:AITranslationProvider 设了 100(上限 200 字符截断),quickCall 设了 1000,唯独主流程没设。

### 根因 4:缓存全部在内存,刷新即失效 → 重复计费

- 翻译结果缓存:`Map`,上限 **100 条**,无 TTL、无持久化(chrome.storage/localStorage 均未用):
  - 来源:`TextReplacerService.ts:52-67,288-302`(`CACHE_MAX_SIZE = 100`)
- 词义缓存:内存 Map 500 条 / 24h TTL,同样不落盘:
  - 来源:`AITranslationProvider.ts:32-36,246-277`
- **后果**:刷新页面 → 同一内容全部重新翻译、重新计费;SPA 切换路由、重开标签页同理。README 宣称"Smart Caching: Multi-level caching strategy for translation results"与实际(内存级)存在落差。

### 根因 5:默认无限流 + 8 并发突发

- `requestsPerSecond` 默认 0(无限),`ProcessingCoordinator` 直接 8 并发 + `executeBatch` 串行消费:
  - 来源:`RateLimiterService.ts:122-140`、`ProcessingCoordinator.ts:174-179`
- 结果:整页翻译时 8 个请求瞬间齐发,可能触发 429;同时说明开发者本可节流但默认没开。

### 根因 6:设置变更强制整页刷新,旧缓存全作废

- 用户修改"用户等级 / 目标语言 / 是否启用 API"等 6 项中的任意一项,插件直接 `window.location.reload()`:
  - 来源:`ListenerService.ts:159-175`
- 刷新后内存缓存清空 + 缓存 key 含 `userLevel` 等参数,旧结果本就不可复用 → 整页重新计费一遍。

### 附带观察

- 懒加载已默认开启(滚动到可见才翻译),缓解了"打开即整页翻"的问题,但**滚动读完整个长页面 = 最终仍把整页翻完**;动态 DOM(MutationObserver)新增内容也会继续调用:
  - 来源:`defaults.ts:56-60`、`ListenerService.ts:191-228`
- "思考模式"(`enable_thinking`)默认关闭,排除该因素(仅用户手动开启会放大 DeepSeek 类模型的 reasoning tokens 计费)。

---

## 4. Bug 判定:是 bug 还是设计如此?

**判定:这不是"功能出错"意义上的 bug,而是"架构性低效设计"(design flaw);但其中 2 点可视为缺陷。**

1. **设计如此(主流)**:
   - 逐段独立请求、"一段一付起步价"是插件为"按 DOM 精确替换 + 免历史依赖"做的架构取舍;
   - 系统提示词偏大是"效果优先"的取舍(README 多次强调翻译质量);
   - GitHub issue #25「token消耗的有点快了」(2025-06-27,用户 punnpkin)已被开发者关闭,随后项目增加了懒加载功能——说明开发者已意识到该问题并部分缓解,但未根治。

2. **可视为缺陷的部分**:
   - **主流程缺失 `max_tokens`**(其他入口都有),输出成本不可控;
   - **缓存不持久化**,刷新页面重复计费,与 README"Multi-level caching"宣传不符;
   - **默认无限流**,与设置页建议"建议设置适当限制避免 429"的文案自相矛盾(`zh-CN.json:313`)。

3. **用户侧强烈佐证**:
   - issue #25 直接反馈"token消耗的有点快了";
   - issue #102(第三方"免费、不限量"机器翻译接口替代,专为省 LLM token)+8 个 👍,是该项目 issue 区获赞最多的话题之一;
   - issue #40、#90 多人要求支持 Ollama 本地模型"避免费用问题"。

---

## 5. Token 消耗量级估算(基于代码常量,仅供参考)

以"单词替换模式 + 整页翻译一篇 5000 词英文文章"为例:

| 项 | 估算 |
|---|---|
| 段落数(400 字符/段) | ~90 段 |
| 每请求输入 | ~850 tokens(≈700 系统提示 + ~150 内容) |
| 输入合计 | ~76,500 tokens |
| 每请求输出(30% 替换率) | ~100-300 tokens |
| 输出合计 | ~9,000-27,000 tokens |
| **单页总消耗** | **≈ 8.5 万-10 万 tokens** |

对照:日常 AI 对话单轮通常 1-5 千 tokens。**一次整页翻译 ≈ 20-50 轮日常对话的消耗**,这解释了用户"消耗快很多"的体感。若再叠加刷新页面(缓存失效)、滚动长文(懒加载逐段触发)、hover 新词(每词 ~280 tokens 输入),消耗会进一步放大。

---

## 6. 改进建议(按性价比排序)

1. **加大单次请求的文本量**(降请求数):`maxLength` 400 → 1500-2000 字符,请求数降 4-5 倍,系统提示开销同比例下降;或改为"一次请求分析多段(以分隔符标记),返回结构化结果"。这是收益最大的一步。
2. **压缩系统提示词**:删减示例、等级描述、冗长规则(当前 ~700 tokens),保留 ≤150 tokens 的紧凑版本;`StructuredTextParser` 已有 `||` 与 5 种兜底分隔符,格式约束可大幅简化。
3. **给主流程补上 `max_tokens`**(如 500-1000),封顶输出成本。
4. **缓存持久化**:翻译结果与词义缓存写入 `chrome.storage.local`(带 TTL + 设置版本号),刷新页面、重开标签页不再重复计费。
5. **默认开启限流**(如 2-3 req/s),避免 429 与突发并发;或将默认值改为建议值而非 0。
6. **设置变更去 reload**:用户等级等 6 项变更改为热更新(现有 `updateConfiguration` 已支持),避免整页重新翻译。
7. **已学词表**:issue #57 用户建议的"单词本/已学词不翻译"机制,可显著减少重复段落请求。
8. **文档透明化**:FAQ 中说明估算消耗与省钱建议(低成本模型如 gpt-4o-mini / 本地模型 Ollama 已可兼容配置)。
9. 修正 README 中与实现不符的描述("retry mechanisms"——代码无重试;"Multi-level caching"——仅内存级)。

---

## 7. 信息来源清单

| # | 论断 | 来源(URL / 文件) |
|---|---|---|
| 1 | 仓库存在、描述、星标、协议、版本 | https://api.github.com/search/repositories?q=illa+helper → `xiao-zaiyi/illa-helper` |
| 2 | 功能与特性宣称 | https://github.com/xiao-zaiyi/illa-helper/blob/master/README.md |
| 3 | 默认模型 gpt-4o-mini、maxLength=400、懒加载默认开 | `src/modules/shared/constants/defaults.ts:26-93`(已克隆本地 `C:\Users\luo\AppData\Local\Temp\opencode\illa-helper`) |
| 4 | 分段 400 字符、合并小段 | `src/modules/processing/ContentSegmenter.ts:23-27,153-202` |
| 5 | 8 并发批处理 | `src/modules/processing/ProcessingCoordinator.ts:165` |
| 6 | 统一系统提示词 5 段拼接(700+ tokens) | `src/modules/core/translation/PromptService.ts:23-117` |
| 7 | 单词替换请求体无 max_tokens、限流默认 0 | `src/modules/api/providers/OpenAIProvider.ts:36-66`、`src/modules/shared/ApiConfigHelpers.ts:66` |
| 8 | 段落翻译模板与并发 3、批 5 | `src/modules/core/translation/ParagraphTranslationApi.ts:16-25,149-186`、`ParagraphTranslationService.ts:42-43,206-235` |
| 9 | hover 词义:maxTokens=100、内存缓存 500 条/24h | `src/modules/pronunciation/translation/AITranslationProvider.ts:109-132,246-277` |
| 10 | 翻译结果缓存:内存 100 条、无 TTL | `src/modules/core/translation/TextReplacerService.ts:52-67,288-302` |
| 11 | 无重试、无降级 | `src/modules/api/utils/requestUtils.ts:12-63`、`TextReplacerService.ts:221-230` |
| 12 | 单配置调用,无多模型并发 | `src/modules/api/services/UniversalApiService.ts:421-447` |
| 13 | 语言检测本地 i18n,不耗 token | `src/modules/core/translation/LanguageService.ts:225-243` |
| 14 | 设置变更强制 reload | `src/modules/content/services/ListenerService.ts:159-175` |
| 15 | 动态 DOM 触发翻译 | `src/modules/content/services/ListenerService.ts:191-282` |
| 16 | 自动触发模式整页处理 | `src/modules/content/ContentManager.ts:449-476` |
| 17 | 用户反馈"token消耗的有点快了" | https://github.com/xiao-zaiyi/illa-helper/issues/25 |
| 18 | 用户寻求免费替代接口(8 个 👍) | https://github.com/xiao-zaiyi/illa-helper/issues/102 |
| 19 | 用户建议"单词本省 token" | https://github.com/xiao-zaiyi/illa-helper/issues/57 |
| 20 | 用户请求 Ollama 本地模型(免费用) | https://github.com/xiao-zaiyi/illa-helper/issues/40、https://github.com/xiao-zaiyi/illa-helper/issues/90 |
| 21 | 限流设置文案(建议设置避免 429) | `src/modules/i18n/locales/zh-CN.json:313` |

---

## 8. 研究过程备注

- 搜索过程:`https://api.github.com/search/repositories?q=illa-helper` 一次请求失败后,重试 `q=illa+helper` 命中唯一真实项目 `xiao-zaiyi/illa-helper`(另一同名 `illadvised` 为无关 iOS 项目)。
- 源码获取:git clone(浅克隆)至 `C:\Users\luo\AppData\Local\Temp\opencode\illa-helper`,共分析 `src/` 下 60+ 文件。
- GitHub API 中途出现 403 限流,issue 内容改用 HTML 页面抓取,信息完整。
- 未发现 npm 包 / Greasy Fork 版本;插件商店分发见 README(Chrome Web Store 与 Firefox Add-ons)。
- token 量级估算基于代码常量的近似换算,非实测(未配置 API Key 实跑)。
