# 自我更新 Agent（Self-Updating Agent）长时自主运行研究报告

> 研究日期：2026-08-09
>
> 研究问题（用户原话转译）：「很多模型正在被用于 24h+ 的长任务测试，由自我迭代、自我探索、自我更新驱动。什么 Agent 能适配这种自我更新模型？至少要有自我记忆与自我决策/自我选择。我手上有不错的模型与近乎无限的 token 预算，想跑有趣的实验。具体怎么配置？」
>
> 证据纪律：商用产品的能力陈述只取自官方文档/官方发布页；论文只取自 arXiv 原始页面；开源项目只取自官方仓库与官方文档；架构事实只取自官方文档（LangGraph/Letta/MCP/OpenAI Agents SDK）。凡是没有一手来源支撑的推断，一律标注为【推断】。

## 0. 给主代理的结论（TL;DR）

1. **「自我更新」在当前所有可落地系统里都是「系统外记忆 + 提示词/技能更新」，而不是权重更新**。Voyager 的技能库（arXiv:2305.16291）、Reflexion 的言语强化（arXiv:2303.11366）、Claude Code 的 auto memory（官方文档）、Codex Memories（官方文档）全是这一模式的工程化变体；唯一把「进化」做到参数层面的是实验性的 agent symbolic learning（arXiv:2406.18532）与 TMEM 参数化记忆（arXiv:2606.04536），尚无商用产品采用。
2. **24h+ 长时运行最成熟的两条路线**：① 云托管异步任务（OpenAI Codex 云端 / ChatGPT Work 后台任务、Devin、Jules、Claude Code Web+Routines、AutoGPT Platform 的 continuous agents），崩溃恢复由服务端负责；② 本地框架 + 持久化 checkpoint（LangGraph checkpointer 实现故障恢复与 resume，官方文档明示；Gemini CLI 的 conversation checkpointing）。第三条路线是多智能体编排（LangGraph supervisor / OpenAI Agents SDK handoffs / AutoGen）。
3. **自我记忆的三个工程级实现**：Claude Code 的 CLAUDE.md + auto memory（`~/.claude/projects/<proj>/memory/MEMORY.md`，每次会话加载前 200 行/25KB）；Codex 的本地记忆（`~/.codex/memories/`，含 extract_model/consolidation_model 两级提炼）；Letta 的 memory blocks + 层级上下文（MemGPT 论文的直接产品化，最新 Agent SDK 用 git 追踪的 MemFS）。
4. **自我决策的三套模式**：LLM-as-router（OpenAI Agents SDK handoffs / agents-as-tools 两种所有权模式，官方文档）；supervisor pattern（LangGraph 官方持久化文档 + 社区常见模式【推断】）；事件驱动分布式（AutoGen Core 的 GrpcWorkerAgentRuntime）。
5. **上下文预算管理的现成 API**：OpenAI Responses API 的 server-side compaction（`context_management.compact_threshold`）与独立 `/responses/compact` 端点（官方文档，面向「long-running interactions」设计）；Claude Code 的 `/compact`（压缩后从磁盘重读 CLAUDE.md，官方文档）；Letta 的 compaction + archival memory。
6. **你手上「强模型 + 无限 token」的组合，最值得做的配置是「方案 B（CLI 多会话 + 记忆文件 + 后台/定时任务）或方案 C（LangGraph/Letta 自建持久化循环）」**，详见第 6 节。所有「自我更新闭环」都必须加显式的可验证信号（测试/评分器/证据引用），否则就是自我强化偏见的放大器（参见第 7、8 节）。

---

## 1. 概述：需求拆解

把「自我更新的 Agent」拆成五个可独立配置的能力：

| 能力 | 含义 | 本报告对应章节 |
|---|---|---|
| 长时运行（24h+） | 任务异步执行、可断点续跑、服务端不超时 | §2、§4.1、§6 |
| 自我迭代（self-iteration） | 同一个任务内循环：试 → 看反馈 → 改 → 再试 | §3（Reflexion）、§6.3 |
| 自我探索（self-exploration） | 自己决定下一步探索什么（课程/技能搜索/想法生成） | §3（Voyager、AI Scientist）、§7 |
| 自我更新（self-updating） | 经验跨会话沉淀，使后续行为改变（记忆/技能/工具/提示词） | §3、§4 |
| 自我记忆（self-memory） | 跨会话、跨线程的持久化记忆（文件/数据库/向量库） | §4 |
| 自我决策/自我选择（self-decision / self-selection） | Agent 自主路由：选工具、选子代理、选目标、选何时停止 | §5 |

**「自我更新」的定义按最新综述的框架**：A Survey of Self-Evolving Agents: What, When, How, and Where to Evolve（arXiv:2507.21046，已收录于 TMLR 2026-01）把领域组织为三个维度——演化什么（模型/记忆/工具/架构）、何时演化（intra-test-time / inter-test-time）、怎么演化（标量奖励/文本反馈/单智能体/多智能体）。注意：**用户原任务中给出的 arXiv:2508.02930 经核验是错的**（那是 MAML 步态传感论文），正确编号是 2507.21046；Reflexion 的正确编号是 2303.11366 而非 2303.11341（那是算力监管论文）。见 §3 与文末「未确认事项」。

---

## 2. 现有支持长时自主运行的 Agent 盘点

### 2.1 商用

#### 2.1.1 OpenAI Codex（云端 + CLI）

- **官方来源**：[Introducing Codex](https://openai.com/index/introducing-codex/)（2025-05-16）、[Codex 文档中心](https://developers.openai.com/codex/)
- **长时运行**：云端沙箱异步任务，任务独立跑在隔离容器里，可在 ChatGPT 侧边栏/Web/桌面端发起并后台执行；官方明确"任务通常 1–30 分钟"但后续演进方向是"异步协作"，官方原文："As model capabilities advance, we anticipate agents handling more complex tasks over extended periods"（[Introducing Codex](https://openai.com/index/introducing-codex/)）。**最新文档提供 Goal mode**：`/goal` 定义目标 + 完成标准，运行中可暂停/恢复/编辑，进程可跨断线恢复（[Long-running work 官方文档](https://developers.openai.com/codex/long-running-work)）。
- **记忆机制**：本地记忆（默认 `~/.codex/memories/`），由 extract model 提炼单会话记忆、consolidation model 全局合并；`config.toml` 里 `memories.generate_memories` / `memories.use_memories` 等开关（[Memories 官方文档](https://developers.openai.com/codex/customization/memories)）。另需 `AGENTS.md` 提供项目指令（[AGENTS.md 文档](https://developers.openai.com/codex/agent-configuration/agents-md)，以及 Codex 系统消息里的 AGENTS.md 规范，见 [Introducing Codex 附录](https://openai.com/index/introducing-codex/)）。
- **自我决策**：并行多任务各自独立决策；API 层有多智能体 handoffs（§5）。定时触发走 [Scheduled tasks](https://developers.openai.com/codex/automations)。
- **局限**：记忆默认关闭；沙箱默认断网（[Introducing Codex](https://openai.com/index/introducing-codex/) 原文："During task execution, internet access is disabled"）；本地 CLI 长任务需要机器保持在线（文档建议"Prevent sleep while running"）。

#### 2.1.2 Claude Code（Anthropic）

- **官方来源**：[Claude Code Overview](https://code.claude.com/docs/en/overview)、[Memory 文档](https://code.claude.com/docs/en/memory)、[Subagents 文档](https://code.claude.com/docs/en/sub-agents)
- **长时运行**：Web/桌面端云会话（"kick off long-running tasks and check back when they're done"，[Overview](https://code.claude.com/docs/en/overview)）；Routines 定时云任务（"run in the cloud, so they keep running even when your computer is off"，可被 API 或 GitHub 事件触发）；桌面定时任务；`/loop` 会话内循环；`claude --teleport` 把任务迁移到另一台设备。
- **记忆机制（三层）**：
  1. `CLAUDE.md`（用户写的项目/用户/组织级指令，每次会话启动加载，可用 `@import` 引入其他文件）；
  2. **auto memory**（Claude 自己写）：`~/.claude/projects/<project>/memory/MEMORY.md`，会话启动加载前 200 行或 25KB，超限时提示 Claude 精简（[Memory 文档](https://code.claude.com/docs/en/memory)）；
  3. **subagent 持久记忆**：子代理 frontmatter 加 `memory: user|project|local` 即获得独立记忆目录，跨会话积累（[Subagents 文档](https://code.claude.com/docs/en/sub-agents)）。
- **自我决策**：主代理按 description 自主委派 subagent；`background: true` 让子代理后台运行；`maxTurns` 限步数；permissionMode/hooks 做护栏。
- **局限**：官方明确 CLAUDE.md/auto memory 是「上下文而非强制配置」（"context rather than enforced configuration"），不保证遵守；长任务仍需订阅/额度；Web 云会话需 claude.ai 订阅【来源：Overview 定价页链接】。

#### 2.1.3 Devin（Cognition）

- **官方来源**：[cognition.ai](https://cognition.ai/) → [devin.ai](https://devin.ai)
- **长时运行**：云端 VM 中自主规划、写、测、发 PR；"works inside your codebase and the tools your team already uses"，按任务异步执行，用户事后审 PR/diff（[cognition.ai](https://cognition.ai/)）。
- **记忆/决策细节**：官方首页未公开架构细节【未确认】；官方博客（[SWE-1.7](https://cognition.com/blog/swe-1-7)、[Devin 2.2](https://cognition.com/blog/introducing-devin-2-2) 等）为次要来源，未引用具体机制。支持 AGENTS.md（agents.md 官网列明 Devin 为支持者之一，见 [agents.md](https://agents.md/)）。

#### 2.1.4 Google Jules（云端异步编码代理）

- **官方来源**：[jules.google](https://jules.google/)
- **长时运行**：把仓库克隆进 Cloud VM，Gemini 3 Pro 制定计划 → 执行 → 出 diff → 提 PR；任务以「天/并发数」计费（Pro 100 任务/天、15 并发；Ultra 300/天、60 并发），即官方按并发异步任务模型设计，适合批量并行长任务（[jules.google](https://jules.google/)）。
- **记忆/决策**：官方首页未公开记忆机制【未确认】；AGENTS.md 支持者（[agents.md](https://agents.md/)）。

#### 2.1.5 Gemini CLI（开源 CLI）

- **官方来源**：[github.com/google-gemini/gemini-cli](https://github.com/google-gemini/gemini-cli)（Apache-2.0，106k stars）
- **长时运行**：**conversation checkpointing**——保存并恢复复杂会话（README 官方特性列表）；headless 模式可脚本化；1M token 上下文（官方 README："Gemini 3 models with 1M token context window"）。
- **记忆**：GEMINI.md 上下文文件 + 支持 AGENTS.md（README 配置文档）；无官方 auto-memory【未确认】。
- **局限**：官方文档未宣称云托管长任务；checkpoint 恢复依赖本地会话文件【推断】。

#### 2.1.6 小结表

| 产品 | 官方文档 | 长时运行机制 | 记忆机制 | 自我决策 | 局限 |
|---|---|---|---|---|---|
| OpenAI Codex | [发布页](https://openai.com/index/introducing-codex/) + [文档](https://developers.openai.com/codex/) | 云端沙箱异步；Goal mode 暂停/恢复 | ~/.codex/memories/（两级提炼） | 多任务并行、handoffs | 记忆默认关、沙箱默认断网 |
| Claude Code | [Overview](https://code.claude.com/docs/en/overview) | Web 云会话、Routines 定时、/loop、teleport | CLAUDE.md + auto memory（MEMORY.md）+ subagent memory | 自主委派 subagent、background、maxTurns | 记忆是"建议非强制" |
| Devin | [cognition.ai](https://cognition.ai/) | 云端 VM 异步任务 | 未公开 | 自主规划执行 | 架构细节未公开 |
| Google Jules | [jules.google](https://jules.google/) | 云端 VM、任务制并发 | 未公开 | 计划→执行→PR | 架构细节未公开 |
| Gemini CLI | [GitHub](https://github.com/google-gemini/gemini-cli) | 本地 checkpointing、headless | GEMINI.md/AGENTS.md | MCP、脚本编排 | 本地运行、无云任务 |

### 2.2 开源

#### 2.2.1 OpenHands（原 OpenDevin）

- **官方来源**：[docs.all-hands.dev](https://docs.all-hands.dev/)（已迁移至 docs.openhands.dev，官方文档含 llms.txt 索引）、[GitHub](https://github.com/OpenHands/OpenHands)（MIT，enterprise/ 目录除外）
- **长时运行**：Agent Canvas（浏览器 UI + 后端，`agent-canvas` 一键起本地全栈）用于"running agents and automations"；Software Agent SDK 可本地跑或"scale to 1000s of agents in the cloud"（[docs.all-hands.dev](https://docs.all-hands.dev/)）。
- **记忆/决策**：官方文档未在主页面详述记忆架构【未确认】；支持任意 LLM 后端（"power it with Claude, GPT, or any other LLM"），适合套用自己的强模型。

#### 2.2.2 AutoGPT（平台化）

- **官方来源**：[docs.agpt.co](https://docs.agpt.co/)（官方文档称 "continuous agents that run indefinitely, activating on relevant triggers"，即**常驻/触发式无限运行**是平台第一公民特性）
- **架构**：AutoGPT Server + Frontend（Agent Builder、Workflow 管理、市场）；Blocks 为可组合集成；支持绝大多数模型厂商（官方文档列出的模型列表包括 DeepSeek R1/V3、Qwen 3、GPT-5 等，即**可直接接你自己的模型**）（[What is the AutoGPT Platform](https://docs.agpt.co/docs/platform/what-is-autogpt-platform.md)）。
- **局限**：平台化重心在低代码工作流而非研究级自主性【推断】；记忆机制未在文档首页公开【未确认】。

#### 2.2.3 SWE-agent / mini-SWE-agent（研究级基准工具）

- **官方来源**：[github.com/SWE-agent/SWE-agent](https://github.com/SWE-agent/SWE-agent)（MIT，arXiv:2405.15793，NeurIPS 2024）
- **定位**：给任意 LLM 一个 agent-computer interface，自主修 GitHub issue；单 YAML 配置、完全可 hack，"Made for research"；官方已推荐新项目 [mini-swe-agent](https://github.com/SWE-agent/mini-swe-agent)（100 行 Python 达 SWE-bench verified 65%）。**它是评估循环/自我修复实验的最佳起点之一**（§7）。
- **长时/记忆**：单次任务制（一次 issue → 一次修复），无内建跨会话记忆【推断】；配合外部循环可做多轮。

#### 2.2.4 AgentOS（注意：名字有歧义）

- 「AgentOS」没有唯一 canonical 项目【核验结论】：GitHub API 检索同名仓库 1000+，stars 最高的几个互不相关：
  - [rivet-dev/agentos](https://github.com/rivet-dev/agentos)（Rust，4.3k★）：把「操作系统」做成库——WASM/V8 隔离的 agent 沙箱运行时，无 VM/无 SaaS；
  - [framerslab/agentos](https://github.com/framerslab/agentos)（TypeScript，613★）：认知记忆 + 运行时工具锻造 + 多代理编排；
  - [iii-experimental/agentos](https://github.com/iii-experimental/agentos)（Rust，163★）：自称 "The agent OS that evolves itself"，topic 含 self-evolving——与本题最相关但规模很小、活跃度低【来源：GitHub API 元数据】。
- 结论：**若用户指的是"agent 的操作系统"概念，优先看 rivet-dev/agentos（沙箱化）或直接走 LangGraph/Letta 组合，不必依赖 AgentOS 这一命名**【推断】。

#### 2.2.5 小结表

| 项目 | 官方来源 | 长时运行 | 记忆 | 决策 | 适配自己模型 |
|---|---|---|---|---|---|
| OpenHands | [docs](https://docs.all-hands.dev/) / [GitHub](https://github.com/OpenHands/OpenHands) | Agent Canvas、云端规模化 | 未公开 | 主代理委派 | 任意 LLM |
| AutoGPT | [docs.agpt.co](https://docs.agpt.co/) | continuous agents（常驻+触发） | 未公开 | Workflow 编排 | 几乎全厂商 |
| SWE-agent | [GitHub](https://github.com/SWE-agent/SWE-agent) | 单任务制 | 无内建 | LM 自主 | 任意 LLM |
| AgentOS 系 | 见上 | 沙箱运行时 | 各项目不同 | 各项目不同 | 各项目不同 |

---

## 3. 自我更新 / 自我进化 / 自我探索的机制（论文层面，全部为 arXiv 一手来源）

| 论文 | arXiv | 核心机制 | 对"自我更新"的贡献 |
|---|---|---|---|
| Voyager | [2305.16291](https://arxiv.org/abs/2305.16291) | ① 自动课程（最大化探索）；② **可增长的技能库**（可执行代码，可检索可组合）；③ 迭代提示（环境反馈+执行错误+自验证） | 「技能积累」范式鼻祖：经验→可复用技能→跨世界泛化；缓解灾难性遗忘 |
| Reflexion | [2303.11366](https://arxiv.org/abs/2303.11366)（注意：不是 2303.11341） | **言语强化学习**：不更新权重，把失败反馈转成反思文本存入 episodic memory buffer，下一轮读取 | 「自我迭代」最小闭环：试→反思→再试；HumanEval pass@1 91% |
| MemGPT | [2310.08560](https://arxiv.org/abs/2310.08560) | **虚拟上下文管理**（仿 OS 分层存储）：内存分层（main/archival/external），中断控制流 | 记忆分层的理论奠基 → 产品化为 Letta（§4.2） |
| Generative Agents | [2304.03442](https://arxiv.org/abs/2304.03442) | 记忆流（完整经验记录）→ **随时间反思合成高层记忆** → 动态检索 → 规划 | 「记忆→反思→规划」三件套；观察/规划/反思消融实验证明三者都必要 |
| Self-Evolving Agents 综述 | [2507.21046](https://arxiv.org/abs/2507.21046)（注意：不是 2508.02930） | what/when/how 三维框架；intra-test vs inter-test 演化 | 最系统的领域地图：模型/记忆/工具/架构四个可演化组件 |
| The AI Scientist | [2408.06292](https://arxiv.org/abs/2408.06292) | 想法生成→写码→跑实验→出图→写论文→**模拟审稿**；可开环重复；<15$/篇 | 「自动科研循环」：自我生成假设+自我评估，全开环模板（§7 实验 E4） |
| Agent Memory 综述 | [2602.06052](https://arxiv.org/abs/2602.06052) | 记忆三轴：substrate（参数/检索存储）、认知机制（感官/工作/情景/语义/程序）、主体（用户/智能体） | 记忆操作正在变成可训练能力（RL 学上下文策展） |
| Symbolic Learning Enables Self-Evolving Agents | [2406.18532](https://arxiv.org/abs/2406.18532) | **agent symbolic learning**：把提示词/工具/结构当"符号权重"，用自然语言版反向传播/梯度下降自优化 | 少有的「部署后自更新」系统性框架（data-centric） |
| TMEM | [2606.04536](https://arxiv.org/abs/2606.04536) | 参数化记忆：历史蒸馏进**快速 LoRA 权重** Δt，单 episode 内真正改变策略 | 「自我更新」的最激进形态（改权重而非改上下文），仍实验性 |
| EXG | [2605.17721](https://arxiv.org/abs/2605.17721) | 经验图：成败经验组织成关系图，在线增长+离线复用 | 经验的结构化组织（对抗"无结构记忆"） |
| Self-Consolidation | [2602.01966](https://arxiv.org/abs/2602.01966) | 对比反思提炼易错模式 + 把文本经验蒸馏进紧凑可学习参数 | 解决"文本经验膨胀+检索噪声" |
| EVE-Agent | [2605.22905](https://arxiv.org/abs/2605.22905) | **证据可验证**：每条自生成训练样本必须带来源 span，验证器按边际增益打分 | 自我进化数据质量护栏（呼应 §8 记忆污染） |

**一条主线（【推断】基于上述一手摘要的归纳）**：2023–2024 的范式是「外部记忆+文本反馈」（Reflexion/MemGPT/Voyager），2025–2026 的方向是「记忆管理的可学习化/参数化」（TMEM、Self-Consolidation、Agent Memory 综述的 RL-over-memory-operations 观点）与「进化数据的可验证性」（EVE-Agent）。对实验者而言：**先用外部记忆路线（成熟、可控、可审计），把参数化/可学习记忆作为远期实验**。

---

## 4. 记忆与持久化架构（官方文档）

### 4.1 LangGraph：checkpointer（短时/线程内）+ store（长时/跨线程）

- **官方来源**：[LangGraph Persistence 文档](https://docs.langchain.com/oss/python/langgraph/persistence/)（原 langchain-ai.github.io 已重定向至 docs.langchain.com）
- **Checkpointer**：持久化线程图状态快照——用于"conversation continuity, human-in-the-loop workflows, **time travel, and fault tolerance**"。生产用 PostgresSaver / SqliteSaver（官方明示 MemorySaver 重启即丢）。
- **Store**：应用自定义键值数据，跨线程——"user preferences, facts, and shared knowledge"，即长时记忆。
- **崩溃恢复**：官方文档直接把 checkpointer 列为故障恢复手段；checkpoint 无限累积需定期清理（官方给了 prune 建议）。

### 4.2 Letta（MemGPT 产品化）

- **官方来源**：[docs.letta.com](https://docs.letta.com/)（V1 SDK 页）+ [V1 SDK 概念文档](https://docs.letta.com/v1-sdk/concepts/stateful-agents/)（memory blocks / archival memory / compaction / context hierarchy 导航项）
- **记忆**：memory blocks（可编辑的常驻核心记忆，persona/human）+ archival memory（可检索长记忆）+ **context hierarchy**；**compaction** 压缩对话。
- **V1 SDK 已弃用，官方推荐 Agent SDK**（TypeScript）：新增 **MemFS（git 追踪的记忆文件系统）+ agent dreaming**、subagents、skills、channels（[V1 SDK 文档对比表](https://docs.letta.com/v1-sdk/)）。V1 的 Python SDK 无自托管；Agent SDK 可连自托管。
- **局限**：Agent SDK 目前仅 TypeScript（官方表格明示）；Letta 是平台服务，自托管选项见官方文档【部分未确认细节】。

### 4.3 文件式记忆标准：CLAUDE.md / AGENTS.md / GEMINI.md

- **Claude Code**：CLAUDE.md 分 5 个作用域（managed policy / user / project / local），目录树向上合并加载；`@import` 引入外部文件（最深 4 层）；auto memory 的 MEMORY.md 限 200 行/25KB，超限写失败并提示重写（[Memory 文档](https://code.claude.com/docs/en/memory)）。
- **AGENTS.md**：开放格式，60k+ 项目使用；嵌套规则"closest wins"；支持者含 Codex/Jules/Devin/Cursor/Gemini CLI/opencode 等；现由 Linux Foundation 下的 Agentic AI Foundation 托管（[agents.md](https://agents.md/)）。
- **Claude Code 官方明确"读 CLAUDE.md 而非 AGENTS.md"，建议用 `@AGENTS.md` 导入桥接**（[Memory 文档](https://code.claude.com/docs/en/memory)）——多 Agent 共存项目的关键技巧。

### 4.4 OpenAI：Responses API 的会话与压缩

- **官方来源**：[Background mode](https://developers.openai.com/api/docs/guides/background)、[Compaction](https://developers.openai.com/api/docs/guides/compaction)、[Agents SDK Results and state](https://developers.openai.com/api/docs/guides/agents/results)
- **Background mode**：`background: true` 异步执行长任务，轮询 GET /responses 取状态，可 cancel，可 `stream=true + sequence_number` 断线续流——**官方为"长任务无需担心超时"设计**。
- **Compaction**：① server-side：`context_management: [{type:"compaction", compact_threshold: N}]`，超阈值自动压缩，压缩项不透明但携带关键状态与推理；② 独立端点 `/responses/compact`（stateless、ZDR-friendly），把完整窗口换回压缩窗口。**这是"无限 token 预算 + 无限长对话"的官方答案**。
- **Agents SDK 会话**：session 持久化由 SDK 管理（"keep passing the same session and let the SDK load and persist history"）；`to_state()/state` 是可序列化的**恢复快照**，中断（审批）后可恢复；`last_agent` 决定下一轮归谁。

### 4.5 Gemini CLI / 其他

- **Gemini CLI checkpointing**：官方 README 特性列表（[GitHub](https://github.com/google-gemini/gemini-cli)："Conversation checkpointing to save and resume complex sessions"，文档见 [geminicli.com/docs/cli/checkpointing](https://www.geminicli.com/docs/cli/checkpointing)）。

---

## 5. 自我决策 / 自我选择（官方文档）

| 模式 | 官方来源 | 机制 | 适用 |
|---|---|---|---|
| Handoffs（交接） | [OpenAI Agents SDK Orchestration](https://developers.openai.com/api/docs/guides/agents/orchestration) | 专门代理接管该分支对话的"所有权"，控制权转移 | 分支确实需要不同指令/工具/策略 |
| Agents as tools（代理即工具） | 同上 | 管理器保持控制，把专家当有界工具调用，由管理器合成最终答案 | 有界子任务（摘要/分类）；外层工作流稳定 |
| Supervisor pattern | [LangGraph](https://docs.langchain.com/oss/python/langgraph/)（官方文档未专设 supervisor 页，社区模式【推断】） | 主图路由到子图，checkpointer/store 共享状态 | 状态机式编排 + 可恢复 |
| 事件驱动分布式 | [AutoGen Core](https://microsoft.github.io/autogen/stable/) | GrpcWorkerAgentRuntime、DockerCommandLineCodeExecutor、McpWorkbench | 多语言/多机规模化 |
| Tool 选择标准化 | [MCP 规范](https://modelcontextprotocol.io/specification/2025-06-18/architecture) | 客户端-主机-服务器；capability 协商；服务器互相不可见（"servers should not be able to read the whole conversation"） | 工具生态互操作；隔离安全边界 |
| 生命周期钩子/护栏 | [Claude Code Hooks](https://code.claude.com/docs/en/hooks)、[OpenAI Agents SDK Guardrails](https://developers.openai.com/api/docs/guides/agents/guardrails-approvals) | 工具调用前后强制脚本/规则；approval 中断+恢复 | 把"自我决策"圈在护栏内 |

**关键设计选择（官方文档原话）**：OpenAI 官方建议「先从一个 agent 开始，仅在能力/策略/提示/追踪可观测性确实需要时才拆专家」("Add specialists only when the contract changes")——自我选择的第一步是**克制**。

---

## 6. 具体配置方案（强模型 + 近乎无限 token）

> 通用前提：所有方案都建议用 `AGENTS.md`（跨工具通用）或 `CLAUDE.md`（Claude 系）写死项目指令；所有方案都要落「记忆文件 + 日志 + 评估信号」三件套。

### 方案 A：自建持久化循环（LangGraph 或 Letta）——可控性最强

**适合**：想深度定制自我更新逻辑、需要精确的崩溃恢复与审计。

1. **骨架**：LangGraph 图，`compile(checkpointer=PostgresSaver, store=PostgresStore)`（[官方文档](https://docs.langchain.com/oss/python/langgraph/persistence/)）。
2. **长时运行**：外部进程（cron / 自己的调度器）每轮 `graph.invoke(config={"configurable":{"thread_id":...}})`；进程崩了用同一 thread_id 续跑（checkpointer 官方定位即 fault tolerance）。OpenAI 模型接 [Responses API background mode](https://developers.openai.com/api/docs/guides/background) 防单次调用超时。
3. **自我记忆**：store 存跨轮事实/技能；每轮结束让 agent 写 `MEMORY.md` 风格的精简索引（照抄 Claude Code 的 200 行/25KB 纪律，[官方文档](https://code.claude.com/docs/en/memory)）；archive 全量转写。
4. **上下文预算**：接 [server-side compaction](https://developers.openai.com/api/docs/guides/compaction)（`compact_threshold`）或手动 `/responses/compact`；或换 Letta（自带 compaction + archival + memory blocks，V1 SDK 见 [docs.letta.com](https://docs.letta.com/v1-sdk/concepts/stateful-agents/)）。
5. **自我更新闭环**：Reflexion 循环（[2303.11366](https://arxiv.org/abs/2303.11366)）——每轮跑验证器（测试/评分器）→ 失败进反思 → 反思进 store → 下轮注入。**验证器必须是确定性信号或至少可复现的评分器**【推断：出自 Reflexion 论文对 feedback signal 的讨论 + EVE-Agent 的证据可验证主张 [2605.22905](https://arxiv.org/abs/2605.22905)】。
6. **成本与速率**：token 无限也要设轮数上限、timeout、每日预算日志【推断】。

### 方案 B：CLI 类 Agent 编排（Claude Code / Codex CLI / Gemini CLI + opencode）——最快落地

**适合**：先在现成 Agent 上跑通「自我更新」概念，零自研基础设施。

1. **记忆**：仓库里写 `CLAUDE.md`（`@AGENTS.md` 桥接，[官方文档](https://code.claude.com/docs/en/memory)）+ 开启 auto memory；给关键子代理加 `memory: project`（[Subagents 文档](https://code.claude.com/docs/en/sub-agents)）。
2. **长时运行**：Claude Code 的 Web 云会话 / Routines（定时、关机也跑，[Overview](https://code.claude.com/docs/en/overview)）；或桌面任务；Codex 用 `/goal` Goal mode（暂停/恢复，[官方文档](https://developers.openai.com/codex/long-running-work)）。
3. **自我迭代**：用 `--agents`/`.claude/agents/` 定义「实现者 + 评审者」两个子代理，主会话循环：实现 → 评审（独立上下文）→ 反馈注入 → 再实现；评审者意见写进 `.claude/rules/` 或 memory（自我更新落点）。
4. **上下文预算**：`/compact` 后 CLAUDE.md 会从磁盘重注入（[Memory 文档](https://code.claude.com/docs/en/memory) 明示）；长任务分阶段拆 prompt，避免单会话无限膨胀【推断】。
5. **崩溃恢复**：`claude --resume`（官方 CLI 参考：会话可恢复【部分未确认——resume 会话命令存在，见 [CLI reference](https://code.claude.com/docs/en/cli-reference)】）+ git 作为事实源：**每完成一个子任务就 commit**，让 git 成为终极记忆与回滚点【推断，git 作为状态源是 Codex 系统消息的官方实践：任务完成必须 commit（[Introducing Codex 附录](https://openai.com/index/introducing-codex/)）】。

### 方案 C：多智能体自我对弈 / 自我评估循环——最"实验"

**适合**：探索类实验（§7 E1/E3/E4），把"自我选择"做成显式结构。

1. **生成-批评对**：OpenAI Agents SDK 的 [agents-as-tools](https://developers.openai.com/api/docs/guides/agents/orchestration)（管理器保持控制）或 handoffs（所有权转移）——生成器 vs 批评者各自独立 prompt/工具。
2. **评估闭环**：AutoGen AgentChat 的裁判模式（[microsoft.github.io/autogen](https://microsoft.github.io/autogen/stable/)）或自写 grader；EVE-Agent 式**证据要求**（答案必须带可核验来源，[2605.22905](https://arxiv.org/abs/2605.22905)）。
3. **进化存储**：Voyager 式技能库——通过 MCP 暴露一个 `skills` 文件系统（[MCP 规范](https://modelcontextprotocol.io/specification/2025-06-18/architecture)），agent 可读写；新技能通过后进库（检索时注入）。
4. **长期基线**：同一任务跑 N 个种子，全程记录，用 SWE-bench 类基准或自建基准量化「更新是否真的变好」（呼应综述 [2507.21046](https://arxiv.org/abs/2507.21046) 对 eval metrics 的强调）。

---

## 7. 实验想法清单（每个给配置要点）

| # | 实验 | 论文/产品依据 | 配置要点 |
|---|---|---|---|
| E1 | **自我对弈/生成-批评循环**（文本生成、代码、辩论） | Reflexion [2303.11366](https://arxiv.org/abs/2303.11366)、AI Scientist 的自动审稿 [2408.06292](https://arxiv.org/abs/2408.06292) | 方案 C；批评者用不同 system prompt 或不同温度；记录胜率曲线 |
| E2 | **自我修复循环**（给一个坏代码库，让 agent 自己找 bug、修、验、总结进记忆） | SWE-agent [GitHub](https://github.com/SWE-agent/SWE-agent)、Claude Code auto memory [文档](https://code.claude.com/docs/en/memory) | 方案 B；mini-SWE-agent 做基准；修复经验写 memory；次日测「是否记得」 |
| E3 | **Voyager 式技能库开放探索**（自定任务领域，如数学/爬虫/游戏脚本） | Voyager [2305.16291](https://arxiv.org/abs/2305.16291) | 方案 A/C；技能=可执行脚本+描述+验证器；自动课程（难度随成功提升） |
| E4 | **AI-Scientist 式自动研究**（自定小领域，产出笔记/代码/报告循环） | [2408.06292](https://arxiv.org/abs/2408.06292)（<15$/篇） | 方案 C；想法→实验→写文→自审→迭代；预算监控；**人工审阅所有输出** |
| E5 | **长时间持续编码任务**（24h+ 把一个小项目从 0 做到可运行+文档+测试） | Codex [Long-running work](https://developers.openai.com/codex/long-running-work)、Claude Code [Routines](https://code.claude.com/docs/en/overview) | 方案 B；每步 commit；分阶段 goal（里程碑式 `/goal`）；日志留痕 |
| E6 | **记忆系统对比实验**（同一任务：无记忆 vs 文件记忆 vs 向量库记忆 vs 压缩 API） | 综述 [2602.06052](https://arxiv.org/abs/2602.06052) 的记忆三轴框架 | 方案 A；控制变量：同一模型同一任务集；量化 token 与成功率 |
| E7 | **参数化记忆实验**（把经验蒸馏进 LoRA） | TMEM [2606.04536](https://arxiv.org/abs/2606.04536) | 需要可训模型；高门槛；先读论文复现其 LoCoMo/LongMemEval 协议 |

---

## 8. 风险与局限

1. **上下文窗口是物理上限，压缩有损**：官方 compaction 输出"opaque, not intended to be human-interpretable"（[Compaction](https://developers.openai.com/api/docs/guides/compaction)）；MemGPT 的虚拟上下文本质上仍是有限窗口内的调度（[2310.08560](https://arxiv.org/abs/2310.08560)）。无限 token 预算 ≠ 无限上下文。
2. **记忆污染 / 灾难性遗忘**：Voyager 论文明确技能库缓解 catastrophic forgetting（[2305.16291](https://arxiv.org/abs/2305.16291)），反过来说明无结构记忆会遗忘且会互相污染；EXG 指出"无结构记忆积累碎片化经验且延迟可用"（[2605.17721](https://arxiv.org/abs/2605.17721)）。**对策：层级记忆 + 定期人工审计记忆文件**（Claude Code 官方建议 `/memory` 审查，[文档](https://code.claude.com/docs/en/memory)）。
3. **自我评估退化（self-grading drift）**：agent 自己给自己打分会趋于自洽而非正确；EVE-Agent 提出证据可验证性作为前提（[2605.22905](https://arxiv.org/abs/2605.22905)）。**对策：至少一个外部确定性信号（测试套件/真实工具结果）+ 抽样人工复核**。
4. **成本失控**：官方 API 提供 rate limits / spend limits（[OpenAI API 文档](https://developers.openai.com/api/docs/guides/spend-limits)）；AutoGPT 平台有 budgeting enforcement（[docs.agpt.co](https://docs.agpt.co/)）。无限预算也要设**实验级上限**（轮数、日 token、最长 wall-clock）【推断】。
5. **自我更新 = 越权风险**：CLI 代理的 permissionMode/钩子/沙箱是唯一硬护栏（Claude Code 官方："CLAUDE.md 不是强制层，要用 hook 阻止动作"，[Memory 文档](https://code.claude.com/docs/en/memory)）；MCP 服务器互相隔离、看不到完整对话（[MCP 规范](https://modelcontextprotocol.io/specification/2025-06-18/architecture)）。**长跑前先在沙箱/只读模式验证闭环**。
6. **产品层记忆是"建议性"**：Claude Code 明示 auto memory 不保证被遵守；Codex 记忆默认关闭。**依赖记忆文件时要有显式 prompt 指令 + 验证（如 /context 检查）**。

---

## 9. 未能从一手来源确认的事项

1. **Devin / Jules 的记忆与自我决策内部机制**：官方首页/文档未公开（只有产品行为描述），未引用任何"记忆架构"或"反思机制"的一手说明。
2. **OpenHands / AutoGPT 的跨会话记忆机制**：官方文档首页未详述；需要深入各自 SDK 源码才能确认。
3. **Claude Code `--resume` 跨进程恢复的完整语义**：CLI reference 有会话恢复命令，但"崩溃后自动恢复"的保证程度未在文档中明示。
4. **LangGraph supervisor pattern**：官方文档无专页，模式归纳来自社区实践（已标注【推断】）。
5. **AgentOS 的指代**：无 canonical 项目，无法给出单一"官方"答案（已列出三个代表性仓库）。
6. **用户给出的两个 arXiv 编号经核验均错误**：Reflexion 应为 [arXiv:2303.11366](https://arxiv.org/abs/2303.11366)（2303.11341 是算力监管论文）；Self-Evolving Agents 综述应为 [arXiv:2507.21046](https://arxiv.org/abs/2507.21046)（2508.02930 是可穿戴步态传感论文）。本报告已全部改用正确编号并附核验页面。
