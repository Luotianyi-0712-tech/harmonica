# 中文趣味“无用网站 / 整蛊网站 / 浪费时间网站”一手资料研究

> 访问与核验日期：2026-08-07
>
> 目标：为中文趣味网站设计提供可落地的交互机制、实现约束和风险清单。
>
> 证据纪律：案例事实只来自案例自己的官网/实际网页、官网部署脚本或作者公开 GitHub；浏览器事实只来自 WHATWG/W3C 规范；心理与注意力事实只来自 PubMed/PMC 可追溯的原始实验论文。未把媒体文章、博客转载或搜索摘要当作事实依据。

## 0. 先给主代理的结论

1. **“无用”不是没有机制，而是把机制的结果从生产力目标中解放出来。** 最稳定的循环仍然是“一个动作 -> 立即可见反馈 -> 小幅变化/进度 -> 未知事件 -> 再来一次”。Checkbox Race、Long Doge、Pointer Pointer 和 Cat Bounce 分别用速度、长路、猜测/定位和物理反馈实现了这个循环。
2. **最值得中文站直接借鉴的是“单一荒谬规则 + 可观察的状态变化”，不是复制动物、梗图或视觉皮肤。** 规则可以是“每次只多出一厘米”“先猜再揭晓”“点击错误会退一步”“指针停住后有人来指它”。
3. **把随机性做成可解释的稀缺事件，而不是纯随机噪声。** The Useless Web 用有限队列避免连续重复；Long Doge 用大 WOW、质数彩虹、秘密 WOW 和 Fibonacci 阶段形成可探索路径；Patience.toys 用呼吸周期和低概率环境事件让等待有纹理。
4. **不要把“让人停不下来”当唯一成功标准。** 原始实验支持“好奇心/预期/反馈可以改变探索、记忆或等待意愿”，但没有支持“任何可变奖励都会让网站上瘾”。中文站应提供清晰的停止、静音、低运动和离开路径。
5. **实现上，默认把后台页、声音、全屏、触控和动效当作状态机处理。** Page Visibility 负责暂停/降载，Fullscreen 只能由用户动作触发，Pointer Events 同时覆盖鼠标/触控/笔，Web Audio 应由用户动作启动并有独立静音/音量，`prefers-reduced-motion` 和 WCAG 的暂停/音频要求应作为最低安全线。
6. **素材与隐私是此类网站最容易被忽略的成本。** Zoomquilt 明确列出多位插画参与者；Pug in a Rug 明确标注 Unsplash 摄影者；One Square Minesweeper 明确说明借用了另一个开源项目的素材与样式。WindowSwap 的核心则是“真实的人分享的窗外画面”，这天然带来位置、人物和家庭环境隐私风险。

## 1. 证据标签与核验边界

- **来源事实**：原网页、原脚本、官方仓库或论文明确写出的内容，或从这些源码直接读出的行为。
- **设计推断**：根据来源事实对“为什么会继续玩”或“适合怎样改造”的解释，不把推断写成作者原话。
- **落地建议**：面向中文站的设计/工程建议，需结合自己的内容、素材授权和目标用户重新验证。
- **源码定位**：对压缩脚本，用函数名、常量名、URL 路径定位；对 GitHub 仓库，用文件路径。没有把未核验的 GitHub 搜索结果当作仓库事实。
- **实际访问的含义**：本次通过网页抓取实际拿到官网 HTML、页面文本或官网部署脚本。没有浏览器自动化点击能力的页面，会单独标注“只核验到 SPA 壳/源码，未宣称完成视觉运行测试”。

## 2. 案例总表

| 案例 | 官方实际页面 | 作者/官方仓库 | 本次核验到的主要机制 | 主要风险 |
|---|---|---|---|---|
| The Useless Web | [theuselessweb.com](https://theuselessweb.com/) | Tim Holman；官网部署脚本 | 有限队列中的随机跳转、跨站发现 | 第三方站点、广告/分析、外链安全 |
| Pointer Pointer | [pointerpointer.com](https://pointerpointer.com/) | 当前官网未公开作者；部署 source map | 停住指针，寻找最近的“有人指向它”的照片 | 指针隐私表述、图片版权、只对鼠标友好风险 |
| Cat Bounce | [cat-bounce.com](https://cat-bounce.com/) | Tara Sinn；2017 由 Nick Hulea 更新 | 鼠标/触控施力驱动物理小猫，“Make It Rain” | 动物图片/音频授权、动效和眩晕、输入不等价 |
| Zoomquilt | [zoomquilt.org](https://zoomquilt.org/) | Nikolaus Baumgarten；多位参与插画师 | 46 张图块循环的无限缩放、上下键、全屏 | 版权、眩晕、CPU/电量、全屏退出 |
| Long Doge Challenge | [longdogechallenge.com](https://longdogechallenge.com/) | Tim Holman；官网静态 HTML/JS/CSS | 无限长 ASCII Doge、WOW 收集、隐藏阶段 | 无限 DOM、移动端溢出、字体/梗图权利 |
| Checkbox Race | [checkboxrace.com](https://checkboxrace.com/) | Tim Holman；[GitHub](https://github.com/tholman/checkboxrace) | 100 个复选框，错点退一步，计时和随机加速词 | 键盘/触控可用性、移动布局、源码/素材边界 |
| One Square Minesweeper | [onesquareminesweeper.com](https://onesquareminesweeper.com/) | Tim Holman；[GitHub](https://github.com/tholman/one-square-minesweeper) | 一个格子：右键插旗即赢，左键即爆 | 右键在触屏不自然、键盘/辅助技术、借用素材 |
| Pug in a Rug | [puginarug.com](https://puginarug.com/) | Tim Holman；官网脚本 | 40 层 Canvas 小狗循环、鼠标视差、等待等级 | 摄影素材授权、后台计时语义、持续动效/性能 |
| Paper Toilet | [papertoilet.com](https://papertoilet.com/) | Rafaël Rozendaal；代码 Reinier Feijen | 鼠标/滚轮/方向键卷纸，摩擦、重力、自动下落、Cookie 记忆 | 版权/署名、Cookie 持久化、Canvas 无替代文本 |
| WindowSwap | [window-swap.com](https://window-swap.com/) | 当前官网 HTML 未公开作者 | 打开世界某处的窗，观看真实用户分享的窗口，也可分享自己的窗口 | 地理位置/人物/室内隐私、UGC 审核、隐私政策路径 |
| patience.toys | [patience.toys](https://patience.toys/) | 当前页面 metadata 为 Tim Holman，页面 header 为 toms.toys | 呼吸节奏、ASCII 场景、等待中的低概率环境变化 | 声音、动效、长期运行、伪装成“放松”而不提供控制 |
| OMFGDOGS | [omfgdogs.com](https://www.omfgdogs.com/) | 页面仅露出 `escism.net` 与 `@eataudio`，未明确写作者 | 点击播放后 GIF 狗奔跑并循环音频，Konami code 触发视频 | 自动音频无独立控制、持续 GIF、强刺激 |

## 3. 案例详查

### 3.1 The Useless Web：把“随机发现”做成有限探险

**官方 URL 与作者**

- 官方入口：[https://theuselessweb.com/](https://theuselessweb.com/)。官网 JSON-LD 的 `WebSite` 描述写明它是一个把用户送往随机无用网站的按钮，创建者为 Tim Holman，创建时间写为 2012 年 Hurricane Sandy 期间；页面底部也链接到 [Tim Holman](https://tholman.com)。来源定位：官网 HTML 的 JSON-LD `description`、`creator` 和页面 footer。
- 当前站点清单：[https://theuselessweb.com/sites/](https://theuselessweb.com/sites/)。这是目录维护者自己的页面，不等同于每个被收录站点的原作者声明；作者归属只在各自官网或创作者说明存在时采用。
- 官网部署源码：[https://theuselessweb.com/js/uselessweb.js](https://theuselessweb.com/js/uselessweb.js)。

**来源事实**

- 首页本身只给一个主按钮“TAKE ME TO A USELESS WEBSITE”，meta description 明确称其为随机无用网站按钮，适合无聊或寻找随机网站的人。来源：[首页 HTML](https://theuselessweb.com/)。
- `uselessweb.js` 中 `sitesList` 是一组人工维护的外部 URL；`randomRange = 6`，`selectWebsite()` 不是在整个列表中均匀抽样，而是在当前数组前最多 6 个候选中抽一个，然后用 `sites.splice(index, 1)` 移除它。来源：[uselessweb.js](https://theuselessweb.com/js/uselessweb.js)，定位：`randomRange`、`sitesList`、`selectWebsite`。
- 当当前候选耗尽时，`onButtonClick()` 用 `sitesList.slice()` 重建队列；剩余列表写进 `localStorage[sitelistName]`，当前键名为 `sitelist-mar-19`。来源：[uselessweb.js](https://theuselessweb.com/js/uselessweb.js)，定位：`onButtonClick`、`localStorage`、`sitelist-mar-19`。
- 脚本用 `matchMedia('(hover: hover) and (pointer: fine)')` 判断桌面能力，并预留了在触控设备过滤桌面专属站点的机制。来源：[uselessweb.js](https://theuselessweb.com/js/uselessweb.js)，定位：`isDesktop`、`desktopOnlySites`。
- 官网隐私页明示会记录 IP、浏览器、ISP、时间、来源/退出页和可能的点击，并使用 Cookie、广告和第三方广告技术；条款页明示按钮会链接到不受其控制的第三方网站。来源：[Privacy](https://theuselessweb.com/privacy)、[Terms](https://theuselessweb.com/terms)。

**核心交互与继续玩的原因**

- 核心交互：按下一个按钮，跳到一个外部无用站；返回后再按一次，继续探索未访问候选。
- **设计推断**：它把“下一站是什么”的信息缺口和“已经见过哪些”的有限收集结合起来。不是每次完全独立的随机数，而是一个带记忆的探索队列，所以用户可以产生“再按一次也许是新东西”的轻量期待。
- **设计推断**：`randomRange = 6` 让列表顺序不完全可预测，但 `splice` 又避免短期重复；这种“局部不可预测、全局可收集”比纯随机更适合做中文“今日废物抽签”。

**可借鉴点**

- 使用人工审核的站点池，池内维护 `id/title/url/riskLevel`，不要直接接受任意用户 URL。
- 给用户一个清晰的“本次已发现 N 个”本地状态；可提供收藏，但不要求登录。
- 对桌面专属机制先做输入能力判断，移动端替换为触控等价物，而不是让按钮进入死路。
- 借鉴“局部随机 + 去重队列”，不要照搬整个站点清单。

**不能照搬的风险**

- 外链会继承第三方站点的内容、隐私和恶意脚本风险；官方 Terms 自己也明确不控制这些站点。中文站应采用白名单、`noopener`、新窗口提示和失效链接巡检。
- 不应把官网的广告/分析实践当作趣味机制；如果收集点击或来源，应在中文隐私说明中明确目的、范围和退出方式。
- “随机把人送走”可能丢失上下文；应保留返回、暂停和“打开前查看标题/域名”的选择。

### 3.2 Pointer Pointer：用停顿把指针变成“被回应的对象”

**官方 URL 与作者/源码**

- 官方页面：[https://pointerpointer.com/](https://pointerpointer.com/)。页面 description 是“Please hold still while we locate your pointer...”。
- 官网部署 HTML：[https://pointerpointer.com/](https://pointerpointer.com/)，实际是 React 应用壳。
- 当前部署 source map：[https://pointerpointer.com/static/js/main.919b6db1.chunk.js.map](https://pointerpointer.com/static/js/main.919b6db1.chunk.js.map)。source map 内含 `App.tsx`、`use-debounced-position.tsx`、`use-closest-grid-image.tsx`、`closest.ts` 等源码内容。
- 当前官网页面和部署 source map 没有公开作者字段；本次没有追到作者自己的 GitHub 仓库，因此不使用二手资料补全作者。

**来源事实**

- 页面加载提示分成“Please move your pointer / Please tap on the screen”“Finding pointer... Please hold still.”和“Pointer located. Pointing...”。来源：[官网 HTML](https://pointerpointer.com/)。
- `useDebouncedPosition` 通过鼠标移动或触控拖动收集坐标，并用 `useDebounce(position, 2000)` 在停住约 2 秒后提交给后续逻辑。来源：[部署 source map](https://pointerpointer.com/static/js/main.919b6db1.chunk.js.map)，定位：`useDebouncedPosition`、`useDebounce(position, 2000)`。
- `fetchPositions()` 只从 `/new-positions.json` 取归一化坐标数组；`useClosestGridImage()` 用窗口尺寸把本地指针坐标归一化，再用 `useClosest()` / `bruteClosest()` 找最近的照片位置，加载 `/images/{index}.jpg`。来源：[source map](https://pointerpointer.com/static/js/main.919b6db1.chunk.js.map)，定位：`fetchPositions`、`useClosestGridImage`、`bruteClosest`。
- `bruteClosest()` 会维护 `lastPicked`，最多保留最近 4 个索引并排除它们，因此连续几次不会立即重复同一张最近照片。来源：[source map](https://pointerpointer.com/static/js/main.919b6db1.chunk.js.map)，定位：`lastPicked`、`bruteClosest`。
- 桌面端显示叠合后的指人照片；非鼠标设备会渲染一个本地 cursor 图标，照片的 alt 文本是“someone pointing at your pointer”。来源：[source map](https://pointerpointer.com/static/js/main.919b6db1.chunk.js.map)，定位：`App`、`Cursor`、`alt`。
- 从可读的部署源码看，指针坐标参与的是前端本地归一化/最近邻计算，静态请求是坐标表和图片；但官网 HTML 仍嵌有 Google Analytics，因此不能把它宣传为“完全无追踪”。来源：[source map](https://pointerpointer.com/static/js/main.919b6db1.chunk.js.map)、[官网 HTML](https://pointerpointer.com/)。

**核心交互与继续玩的原因**

- 核心交互：移动指针，停住，等待系统“找到”它，再看一张恰好指向当前位置的人像。
- **设计推断**：2 秒延迟把普通的移动变成一个小仪式；用户不是立即得到结果，而是在“我停住后它会不会找到”的等待中继续参与。
- **设计推断**：结果是“针对我的坐标”拼出来的错觉，命中感比随机图片强；排除最近 4 张又给重复体验加了记忆。

**可借鉴点**

- 中文版本可以做“把鼠标停在一句话上，等一个路人/物件来吐槽它”，但核心数据应是本地预置资产，不上传原始坐标。
- 把停顿做成明确可理解的时间窗，例如 800–1500 ms；给出“正在找”“找到了”两级反馈。
- 最近邻映射比全屏随机更有个体回应感；可以用归一化二维坐标把不同屏幕尺寸映射到同一素材池。

**不能照搬的风险**

- 指针位置属于用户行为数据；即使本地计算，也应在隐私说明中明示是否上传，避免把“看起来像魔法”变成隐蔽跟踪。
- 站点照片的作者、肖像许可和再分发权在当前页面/source map 中没有说明，不能直接下载并放进中文站。
- 只依靠鼠标移动会排除键盘、触控、屏幕阅读器用户；应提供触控拖动、键盘焦点或一个明确的“点击/停留”替代动作。

### 3.3 Cat Bounce：把“施力大小”变成可感知的废物理

**官方 URL 与作者**

- 官方入口：[https://cat-bounce.com/](https://cat-bounce.com/)。
- 官方 About：[https://cat-bounce.com/about/index.html](https://cat-bounce.com/about/index.html)。页面明确写明 Cat Bounce 由 Tara Sinn 于 2012 年创建，2017 年由 Nick Hulea 更新到现代浏览器。
- 官网部署 HTML：[https://cat-bounce.com/](https://cat-bounce.com/)，入口脚本为 `js/11d97a73ddd23f0c7ee2.js`。

**来源事实**

- About 页明确把它定义为“interactive website of bouncing cats”，并说明用 JavaScript 模拟二维物理，摩擦、重力和速度依用户与猫的交互而定；页面用一句话总结为“more force = more bounce”。来源：[官方 About](https://cat-bounce.com/about/index.html)，定位标题“About this website”。
- 当前首页有 `Make It Rain` 按钮、`MESSAGE FROM CAT` 页面和分享入口；弹层说明也重复“more force = more bounce”，并提醒不要弹得太狠。来源：[官网 HTML](https://cat-bounce.com/)。
- About 页的“Why cats?”不是技术事实，而是作者自己的主题说明：猫被选为可爱、神秘、互联网流行且有不同性格的对象。来源：[官方 About](https://cat-bounce.com/about/index.html)，定位标题“Why cats?”。

**核心交互与继续玩的原因**

- 核心交互：直接拖/推猫，施力决定弹跳；额外按钮可以让猫从上方落下；刷新或调整窗口会改变视觉状态。来源：[首页](https://cat-bounce.com/)、[About](https://cat-bounce.com/about/index.html)。
- **设计推断**：物理反馈给用户连续控制感，用户会自然尝试“轻推/重推/集中推/全部下雨”等不同操作，而不是只点击一次看结果。
- **设计推断**：对象是熟悉的猫，规则是陌生的“猫的物理”，降低理解成本又保留探索空间。

**可借鉴点**

- 选择一个中文日常物件，例如塑料袋、包子、工牌或“未读消息”，只给一个物理规则：拖得越快，弹得越高；不必一开始就做完整游戏。
- 让输入强度映射到结果，而不是把每次点击都做成固定动画；低端设备可降低对象数量和碰撞精度。
- 保留一个“全部出现”按钮作为可分享的瞬间，但默认不要一打开就把整个屏幕塞满。

**不能照搬的风险**

- 猫图片、音频、字体和具体视觉设计不能因为“网上流行”就复制；应使用自制或明确授权资产。
- 持续弹跳可能引发眩晕、注意力干扰或性能问题；需要低运动模式、暂停和帧率/对象数上限。
- 触控设备和鼠标的“施力”并不相同；不能只把 `mousemove` 粗暴映射到触屏。

### 3.4 Zoomquilt：把“没有终点”做成可操控的视觉空间

**官方 URL 与作者/素材**

- 官方页面：[https://zoomquilt.org/](https://zoomquilt.org/)。页面写明“The Zoomquilt”“A collaborative infinitely zooming painting”“Created in 2004”，项目由 Nikolaus Baumgarten 发起，并列出参与插画师。
- 官方历史说明：[https://zoomquilt.org/#history](https://zoomquilt.org/)，当前 UI 通过“Read about the history of this project”打开历史层；页面源码中标题为“About the Zoomquilt”。
- 官方动画脚本：[https://zoomquilt.org/zoomquilt.js?v13](https://zoomquilt.org/zoomquilt.js?v13)。
- 官方隐私/法律页：[https://zoomquilt.org/impressum.html](https://zoomquilt.org/impressum.html)。

**来源事实**

- 官方历史页解释它来自早期互联网协作拼贴，目标是做出无缝的无限缩放幻觉；当前站点的说明是上下方向键导航。来源：[首页](https://zoomquilt.org/)，定位标题“The Zoomquilt”；[历史文字](https://zoomquilt.org/)。
- `zoomquilt.js` 默认构造 46 个 `artlarge/{n}.jpg` 图块，使用 Canvas 和 `requestAnimationFrame`；每帧计算 `z_position`，把 5 个可见步骤循环绘制，缩放比例使用 `Math.pow(2, (z_position % 1))`。来源：[zoomquilt.js](https://zoomquilt.org/zoomquilt.js?v13)，定位：`imgarray`、`visiblesteps = 5`、`loop(timestamp)`。
- 脚本监听上下方向键修改 `z_position`；页面还把双击画面和全屏按钮接到 Fullscreen API，并在进入全屏时请求 Screen Wake Lock。来源：[zoomquilt.js](https://zoomquilt.org/zoomquilt.js?v13)，定位：`keyboardMap`、`toggleFullScreen`、`requestWakelock`。
- 法律页列出控制者 Nikolaus Baumgarten，并说明服务器日志可能收集浏览器、操作系统、来源页、访问页、时间、IP 和 ISP；欧盟/英国以外可能使用 Google AdSense。来源：[Privacy Policy & Legal Notice](https://zoomquilt.org/impressum.html)。

**核心交互与继续玩的原因**

- 核心交互：画面持续缩放；用户可用上下键改变方向/速度，双击进入全屏，观看画面在不同图层之间转化。
- **设计推断**：无限边界取消了“通关”压力，但图像连续变形又不断提出“下一层会是什么”的视觉问题；用户继续看不是为了积分，而是为了等下一次语义转换。
- **设计推断**：上下键把纯观看改成低负担控制，用户能反向检查自己刚刚错过的层次。

**可借鉴点**

- 中文站可以用一组自制 2D 图层做“无限进入某件小事”的视觉循环；把“无穷”拆成有限图层循环，工程上比真正生成无穷内容可控。
- 预加载当前层加前后少数层，避免一次加载全部大图；使用 Canvas 或 CSS transform，避免不断创建 DOM。
- 把全屏设为主动选项，并保留退出提示；允许键盘、触控和按钮三种方向控制。

**不能照搬的风险**

- 当前页面明确列出多位参与插画师；这些画面、角色、构图和衍生 App 不能复制到中文站，除非逐项获得授权。来源：[Zoomquilt 首页](https://zoomquilt.org/)。
- 无尽缩放、自动循环和全屏容易造成眩晕；W3C WCAG 2.3.3 明确指出非必要的交互动效应可关闭，详见[Animation from Interactions](https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions.html)。
- Wake Lock 会延长屏幕保持唤醒时间；不能默认启用，应只在用户主动全屏且明确告知时启用，并在隐藏/退出时释放。
- 页面存在日志和广告隐私处理；中文版本不要复制“免费但隐式收集”的默认模式。

### 3.5 Long Doge Challenge：用长路、稀有事件和隐藏规则制造“再刷一下”

**官方 URL 与作者/源码**

- 官方页面：[https://longdogechallenge.com/](https://longdogechallenge.com/)。
- 作者自己的说明页：[The Useless Web 的 Long Doge Challenge 页面](https://theuselessweb.com/sites/long-doge-challenge/)，页面明确标注“By Tim Holman”，并链接回实际站点。
- 官网脚本：[https://longdogechallenge.com/index.js](https://longdogechallenge.com/index.js)。

**来源事实**

- 实际 HTML 有 `LONG DOGE CHALLENGE`、`wows`、`LARGE wows`、`rainbow wows`、`DogePrime`、`100 Secret Wows` 和 `FibonacciDoge` 等状态区，并有 `CLICK TO PRINT!`。来源：[官网 HTML](https://longdogechallenge.com/)。
- `index.js` 用 `IntersectionObserver` 观察 ASCII neck；当 neck 接近视口时克隆一个 neck 并 `injectWow()`，观察器的 `rootMargin` 为 `0px 0px 200% 0px`。来源：[index.js](https://longdogechallenge.com/index.js)，定位：`new IntersectionObserver`、`injectNeck`。
- 每生成一段，`injectWow()` 增加 `wows`，在页面随机位置添加可点击的 `WOW`；当 `wows > 200 && Math.random() > 0.99` 时生成 LARGE WOW。来源：[index.js](https://longdogechallenge.com/index.js)，定位：`injectWow`、`injectLargeWow`。
- 大 WOW 达到 `largeWowsRequired = 10` 后，普通 WOW 才可用于彩虹化；源码还用质数、100 个 Secret WOW 和 Fibonacci 序列/左右旋转状态构造后续挑战。来源：[index.js](https://longdogechallenge.com/index.js)，定位：`primeWows`、`setupSecretWows`、`isFibonacci`、`checkAllFiboWows`。
- 作者自己的说明明确写出设计目的：把“完全无用”和“绝对浪费时间”结合起来，可能玩 3 小时，只得到 bragging rights；他也明确说明想加入轻度 gamification，且规则故意有些 obtuse。来源：[作者说明页](https://theuselessweb.com/sites/long-doge-challenge/)，定位标题“when I was building this site”“How long does this challenge take?”。
- 作者说明页还写明站点是静态 HTML、JS、CSS，并解释最初无限延长是因为没有合适的 ASCII body。来源：[作者说明页](https://theuselessweb.com/sites/long-doge-challenge/)，定位标题“How did you make it?”。

**核心交互与继续玩的原因**

- 核心交互：向下滚动，ASCII Doge 继续生长；在很长的路上收集 WOW，等待低概率大 WOW，再按隐藏规则点击和旋转。
- **来源事实 + 设计推断**：作者明确承认“长、痛、难”和轻度 gamification；源码则把它落实成可见计数、稀有掉落、阶段解锁和打印结局。用户继续玩的动力不是功能价值，而是“我能否找到下一个秘密阶段”。
- **设计推断**：隐藏规则要有可观察的中间状态，否则用户会把失败理解成 bug；这里的状态区逐段显示“INACTIVE / x/y / COMPLETE”，给了试错反馈。

**可借鉴点**

- 设计一个“看起来没有尽头，但每次滚动都多一个可数单位”的页面；每 10/50/100 次出现文本或构图变化，让长路不是纯空白。
- 把稀有事件做成低概率但可追踪的阶段，而不是永远随机；在状态区告诉用户“已进入第 2 阶段”，不要强迫用户读源代码才能知道是否成功。
- 用 `IntersectionObserver` 延迟追加长内容；设 DOM 上限、清理远离视口的内容或用虚拟列表，避免把作者的“静态无限 DOM”原样搬来。

**不能照搬的风险**

- 官网当前 `html, body` 设置了 `min-width: 800px`；在手机上会产生明显横向溢出。来源：[官网 HTML](https://longdogechallenge.com/)。这可作为“不能照搬”的具体反例。
- 无限追加的 DOM、随机浮动 WOW 和 `document.body` 全局点击会增加性能、键盘焦点和屏幕阅读器负担；应提供低内容密度模式和重置。
- Doge 字符画、名称和具体阶段设计属于原作表达；可借鉴“长路 + 阶段解锁”，不要复制原图和文案。

### 3.6 Checkbox Race：把一个原生控件变成速度与失误游戏

**官方 URL、作者与仓库**

- 实际页面：[https://checkboxrace.com/](https://checkboxrace.com/)。页面描述是“A racing game for quick clickers”，提示是“Check the first box and we're off to the races!”。
- 作者说明页：[The Useless Web 的 Checkbox Race 页面](https://theuselessweb.com/sites/checkbox-race/)，页面明确标注 Tim Holman。
- 官方 GitHub：[https://github.com/tholman/checkboxrace](https://github.com/tholman/checkboxrace)。仓库 README 把它定义为“point-and-click racing minigame”，并说明是 checkbox based race。
- 源码：[script.js](https://raw.githubusercontent.com/tholman/checkboxrace/master/script.js)。

**来源事实**

- 实际 HTML 连续放置 100 个 checkbox，第一个有 `scrollIndex="-1"`，其余初始 `disabled`；页面显示 `000/100`、计时器和 reset。来源：[官网 HTML](https://checkboxrace.com/)。
- `script.js` 维护 `currentIndex`；点击当前 checkbox 后启用下一个并把容器向左移动，同时给下一个 checkbox 施加随机垂直位移；`Math.random() > 0.6` 时附加一个随机鼓励词。来源：[GitHub script.js](https://raw.githubusercontent.com/tholman/checkboxrace/master/script.js)，定位：`currentIndex`、`randomPosOrNeg`、`addBoost`。
- 点击 body 的其他位置会把当前进度退回一步：当前 checkbox 禁用、上一项取消勾选并重新启用，计数减一。来源：[GitHub script.js](https://raw.githubusercontent.com/tholman/checkboxrace/master/script.js)，定位：`document.body.addEventListener("click"`。
- 首次点击启动 `requestAnimationFrame` 计时；达到最后一项后取消动画帧，显示最终时间。来源：[GitHub script.js](https://raw.githubusercontent.com/tholman/checkboxrace/master/script.js)，定位：`startTimer`、`tick`、`cancelAnimationFrame`。
- 作者自己的说明写明它依赖 RNG 和无误点，作者曾为测试玩约 1000 次；作者把它描述为“annoying and challenging”而不只是好玩，并说明站点已开源。来源：[作者说明页](https://theuselessweb.com/sites/checkbox-race/)，定位标题“Is checkbox race open source?”、“What is your fastest time?”。

**核心交互与继续玩的原因**

- 核心交互：连续快速点击正确的 checkbox；一次误点退一步，目标是刷新个人最快时间。
- **来源事实 + 设计推断**：计时、100 格进度、随机位移和退步规则把极其单调的动作变成“速度 + 精准”的短回合；回合足够短，失败成本低，所以用户容易重开。
- **设计推断**：随机位移不需要复杂内容，却能防止手指形成完全机械节奏；但随机幅度必须受限，否则变成不可控惩罚。

**可借鉴点**

- 任何中文无用控件都可以做成 30–100 步的短回合：盖章、敲章、点“确认”、给空气填表。
- 保留三个反馈：当前进度、实时计时、最终结果；额外反馈可做成概率性但不影响可完成性的小词条。
- 把“误点退一步”限定为同一回合内部，不要在刷新或关闭后惩罚用户。

**不能照搬的风险**

- 原生 checkbox 虽然带部分语义，但动态禁用、位置移动和 body 级退步可能破坏键盘导航、焦点可见性和辅助技术理解；必须增加键盘等价操作和清晰焦点样式。
- 作者说明页已经承认移动体验仍有改进空间；不要直接复用桌面坐标和 CSS。
- 开源仓库不等于所有外部字体、图片、嵌入服务都可任意复制；复用源码时仍需检查仓库许可证与第三方资产。

### 3.7 One Square Minesweeper：把熟悉游戏压缩成二选一笑话

**官方 URL、作者与仓库**

- 实际页面：[https://onesquareminesweeper.com/](https://onesquareminesweeper.com/)。
- 作者说明页：[The Useless Web 的 One Square Minesweeper 页面](https://theuselessweb.com/sites/one-square-minesweeper/)，页面明确标注 Tim Holman。
- 官方 GitHub：[https://github.com/tholman/one-square-minesweeper](https://github.com/tholman/one-square-minesweeper)。README 明确给出三条规则：右键/`ctrl + click` 是 flag，普通点击扫雷，点击脸重置。
- 源码：[index.js](https://raw.githubusercontent.com/tholman/one-square-minesweeper/master/index.js)。

**来源事实**

- 实际 HTML 只有一个 `.one-square` 棋盘格、脸部按钮、三位计时器和状态图片。来源：[官网 HTML](https://onesquareminesweeper.com/)。
- `index.js` 在格子 `mouseup` 中判断 `e.ctrlKey || e.which === 3`：满足时加 `flagged` 并显示胜利，否则加 `exploded` 并显示失败；脸部按钮调用 `reset()`。来源：[GitHub index.js](https://raw.githubusercontent.com/tholman/one-square-minesweeper/master/index.js)，定位：`oneSquare.addEventListener("mouseup"`、`reset`。
- 计时器在页面启动时就开始，使用 `requestAnimationFrame` 更新；胜负发生后取消动画帧。来源：[GitHub index.js](https://raw.githubusercontent.com/tholman/one-square-minesweeper/master/index.js)，定位：`startTimer`、`tick`、`cancelAnimationFrame`。
- README 明确说明图片资产和部分样式借用了 [leyanlo/minesweeper](https://github.com/leyanlo/minesweeper/) 这个开源扫雷项目。来源：[官方 README](https://github.com/tholman/one-square-minesweeper)。
- 作者说明页写明作者原本想做“几乎最快能赢、也同样容易输”的游戏，并观察到许多玩家因为忘记扫雷需要右键而直接点爆。来源：[作者说明页](https://theuselessweb.com/sites/one-square-minesweeper/)，定位标题“Why A Single Square?”、“What is the win to loss ratio?”。

**核心交互与继续玩的原因**

- 核心交互：玩家以为看到的是一个极简单的扫雷，必须决定“普通点”还是“插旗”；结果立即胜负。
- **设计推断**：它利用了用户对经典 UI 的先验预期，再用最小化规则制造反差；失败非常便宜，用户会立刻重试确认“刚才是不是操作错了”。

**可借鉴点**

- 把中文用户熟悉的复杂流程压缩为一个控件和一个关键隐性规则，例如“提交按钮其实要长按”“一个拨杆同时决定两件事”。
- 让正确操作可用普通点击、键盘和触控表达；不要把“右键”当成唯一谜底。
- 失败和胜利都应在 100–300 ms 内给出可理解反馈，并提供显眼重置。

**不能照搬的风险**

- 右键/`ctrl` 组合在手机、键盘、屏幕阅读器和辅助输入设备上都不等价；这是可玩性笑话，不应直接成为中文产品的唯一入口。
- 复用仓库时必须保留对上游开源扫雷项目的署名，并重新确认上游许可证和图片是否允许当前用途。来源：[官方 README](https://github.com/tholman/one-square-minesweeper)。
- 计时器页面启动即运行，容易造成“我还没准备好就开始计时”的压力；中文站可改为首次用户动作才开始。

### 3.8 Pug in a Rug：等待计时本身就是内容

**官方 URL、作者与素材来源**

- 实际页面：[https://puginarug.com/](https://puginarug.com/)。页面文本显示“honoring the pug”计时和“Assistant of pug”。
- 作者说明页：[The Useless Web 的 Pug in a Rug 页面](https://theuselessweb.com/sites/pug-in-a-rug/)，页面明确标注 Tim Holman。
- 官网脚本：[https://puginarug.com/index.js](https://puginarug.com/index.js)。

**来源事实**

- 页面 HTML 使用全屏 Canvas，底部有“honoring the pug”秒数和等级文本。来源：[官网 HTML](https://puginarug.com/)。
- `index.js` 设置 `loopingPugs = 40`，加载 `./assets/pug.png`，通过 `requestAnimationFrame` 反复绘制 40 层不同偏移的小狗；鼠标移动改变 `mouseOffset`，再用线性插值形成视差。来源：[index.js](https://puginarug.com/index.js)，定位：`loopingPugs`、`draw`、`onMouseMove`、`loopDraw`。
- 等级表是按精确秒数映射的，如 5 秒、10 秒、15 秒、35 秒等；秒数由 `Date.now() - startTime` 计算。来源：[index.js](https://puginarug.com/index.js)，定位：`levels`、`startTime`、`newTime`。
- 实际脚本注释明确写出照片 credit 为 Matthew Henry，并链接 Unsplash 图片。来源：[index.js](https://puginarug.com/index.js)，定位：`image.src = "./assets/pug.png"` 后的 photo credit 注释。
- 作者说明页进一步写明原图来自 Unsplash 的 Matthew Henry，并把当前“19 个 level”和后台标签仍会继续计时、但浏览器可能因资源节流而错过精确升级称为意外效果。来源：[作者说明页](https://theuselessweb.com/sites/pug-in-a-rug/)，定位标题“First things first, is this your pug?”、“How many levels?”、“special sauce”。

**核心交互与继续玩的原因**

- 核心交互：用户看着一个循环的视觉对象，鼠标移动改变景深；停留时间越长，称号越高。
- **来源事实 + 设计推断**：页面没有要求完成任务，却给等待赋予可见秒数和称号；这使“我已经浪费了多久”变成内容，容易引发“再等一个等级”的短期目标。
- **设计推断**：层叠绘制提供持续微动，即使没有点击也不完全静止；但这也正是需要低运动模式的地方。

**可借鉴点**

- 中文站可做“等待某个完全无用的称号”，但应默认将计时设计为本地、透明、可关闭，不偷偷在后台累计。
- 用少量重复图层做视觉深度，先测设备性能，再决定是否使用 WebGL/Canvas。
- 称号间距要先快后慢：前几级让用户在 5–30 秒内获得反馈，后面再进入“愿意继续等”的长尾。

**不能照搬的风险**

- 摄影者和 Unsplash 许可信息是具体资产事实，不可仅复制图片 URL；应取得允许的图片或自制替代物。来源：[官方脚本](https://puginarug.com/index.js)、[作者说明](https://theuselessweb.com/sites/pug-in-a-rug/)。
- 后台标签仍增加计时这一行为来自作者的描述，但“用户是否应获得后台成就”是产品选择；中文站应在切页时暂停或明确展示“后台也算”。
- 40 层 Canvas 和每帧重绘会消耗 CPU/电量；必须用 Page Visibility 暂停隐藏页，用 `prefers-reduced-motion` 切换静态画面。

### 3.9 Paper Toilet：可逆的物理进度与持久状态

**官方 URL、作者与源码**

- 官方页面：[https://papertoilet.com/](https://papertoilet.com/)。
- 页面源码顶部注释明确写出：`PAPER TOILET .COM BY RAFAEL ROZENDAAL - 2006`、`COLLECTION OF FELLOWSHIP`、`CODE BY REINIER FEIJEN`。来源：[官网 HTML](https://papertoilet.com/)。
- 官网源码文件：[Piece.js](https://papertoilet.com/Piece.js)、[Config.js](https://papertoilet.com/Config.js)、[Util.js](https://papertoilet.com/Util.js)。

**来源事实**

- HTML 在 `body onload` 时调用 `init('myCanvas', Piece, Config)`，页面主交互是 Canvas。来源：[官网 HTML](https://papertoilet.com/)。
- `Piece.js` 绑定 `stagemousedown`、`stagemousemove`、`stagemouseup` 和 `wheel`；拖动会改变卷纸 trail/speed，松开后有摩擦，接近末端时会触发 falling/重力效果；双击在空卷状态下可以重置。来源：[Piece.js](https://papertoilet.com/Piece.js)，定位：`initInteraction`、`handleMouseDown`、`handleMouseMove`、`handleMouseUp`、`handleMouseWheel`、`updateFalling`。
- `Config.js` 把纸卷设为 100 张、初始 trail 250、最大速度 50、摩擦 `0.97`、重力 `1.1`，并启用 Cookie 记忆卷纸状态。来源：[Config.js](https://papertoilet.com/Config.js)。
- `Piece.js` 的 `onbeforeunload` 调用 CookieUtil 写入 trail，过期时间是 9999 天；`Util.js` 实现读写 Cookie。来源：[Piece.js](https://papertoilet.com/Piece.js)、[Util.js](https://papertoilet.com/Util.js)。

**核心交互与继续玩的原因**

- 核心交互：卷纸可以向上/下滚，速度会受拖动、摩擦和重力影响；用户在“卷完”前后都能继续操纵。
- **设计推断**：进度是连续的、可逆的、物理上有惯性，用户会尝试不同方向/速度；这比“点击一次减少一个数字”更像一个小玩具。
- **设计推断**：Cookie 让用户下次回来看到上次状态，形成轻量的连续性，但也让“无用玩具”进入了持久数据领域。

**可借鉴点**

- 为中文站选择一个日常动作，把进度映射成连续物理量：撕胶带、卷发票、抖一张纸、吹走桌面便签。
- 允许反向操作和一键复位；“永远不会真的卡死”比故意让用户无法退出更友好。
- 把长任务的状态保存在本地时，显示“已在本机保存”并提供清除按钮。

**不能照搬的风险**

- 版权和署名信息就在原始 HTML 里；作者、代码作者、Collection of Fellowship 的关系不能被删除或改写。来源：[官网 HTML](https://papertoilet.com/)。
- 9999 天 Cookie 是非常长期的持久化；中文站如要记忆，应设置合理期限、使用明确键名、提供清除入口，不要默认把行为永久保存。
- Canvas 中的卷纸状态没有天然可访问文本；应提供“向上卷/向下卷/重置”的按钮、键盘操作和状态文本。

### 3.10 WindowSwap：真实窗口素材带来的安静好奇心

**官方 URL 与核验边界**

- 官方页面：[https://window-swap.com/](https://window-swap.com/)。本次成功抓到官网 HTML 和 SPA 壳，标题为“WindowSwap - the calmest place on the internet”。
- 页面 meta description 明确写道：“Open a new window somewhere in the world. Look through windows shared by real people, and share yours to become a part of this global community.” 来源：[官网 HTML](https://window-swap.com/)。
- 当前 HTML 载入 Angular bundle `main.70d6ab13775113bf5c8a.js`，但该 bundle 超过本次网页抓取工具的 5 MB 限制；因此本文只把 meta 与 SPA 壳作为已核验事实，不声称已核验具体视频选择 API、上传流程或播放器实现。
- 官网 HTML 没有作者字段；本次没有使用二手文章补充作者。直接尝试的 `/about`、`/privacy`、`/terms` 路径返回 404，见“无法核验”章节。

**来源事实与设计推断**

- **来源事实**：官方定位是打开一个世界某处的“新窗口”，观看真实人分享的窗，并允许用户分享自己的窗。[官网 HTML](https://window-swap.com/)。
- **设计推断**：它把“随机内容”从网页梗图换成真实地点的低频生活片段；用户继续看的原因是下一扇窗的地点、天气、声音和日常活动都不可预测，但观看动作很低负担。
- **设计推断**：这种机制很适合中文站的“城市窗台/宿舍窗/工位窗”主题，但应把“真实”当作授权和隐私工程问题，而不是只当作内容卖点。

**可借鉴点**

- 若做中文版本，先从编辑挑选的公开视频开始，不要一开始允许任意上传；每段只需 10–30 秒、低分辨率、无身份信息。
- 用地点大区而不是精确地址做标签；“今天来自海边/高架/小城”足够产生探索，不需要暴露家庭位置。
- 提供“下一扇窗”“静音”“暂停”“报告/撤下”控制；用户能选择只看，不被要求提交自己的窗口。

**不能照搬的风险**

- “真实用户分享”意味着画面可能包含人脸、儿童、门牌、车牌、住宅布局、地理线索或他人声音；这是从官方“shared by real people”定位推导出的隐私风险，不是对当前站点审核实践的断言。
- 需要上传时应先取得明确许可、去除 EXIF/定位信息、审核画面和音频、规定保留期限并提供撤回；没有这些条件就不应做 UGC。
- 当前可核验的官网页面没有给出可访问的 privacy/terms 路径；不能照抄其数据政策，也不能替它推断“没有收集”。

### 3.11 patience.toys：把“浪费时间”改成带控制的等待练习

**官方 URL、作者与源码**

- 官方入口：[https://patience.toys/](https://patience.toys/)。入口描述是“A small collection of patience toys. One second at a time.”
- 页面 metadata 的 `author`/`creator` 是 Tim Holman；子页面 header 写有 `[ patience.toys by toms.toys ]`。来源：[入口 HTML](https://patience.toys/)、[Garden 页面 HTML](https://patience.toys/garden-of-breathing)。这里保留两种当前页面 attribution，不把它们解释成法律所有权。
- 当前页面使用 Next.js 部署 chunk；入口 HTML、[Garden 页面](https://patience.toys/garden-of-breathing)、[Night 页面](https://patience.toys/night-of-stillness)和页面引用的自定义 chunk 是本次核验来源。

**来源事实**

- 入口把内容分成 `the river of reverence`、`the garden of breathing`、`the night of stillness`，并分别给出“十个石头/一分钟耐心”“六个呼吸场景”“do nothing”等说明。来源：[入口](https://patience.toys/)。
- Garden 页面提供 coherent、tide、box、sigh、4·7·8 等节奏、慢/快 pace 选择；页面明确显示“go gently · there is no score”。来源：[Garden 页面](https://patience.toys/garden-of-breathing)。
- 当前部署 chunk 的 `PATTERNS` 定义了具体节奏，例如 coherent 为吸 5500 ms/呼 5500 ms，tide 为吸 4000 ms/呼 6000 ms，box 为四段各 4000 ms，relaxing 为吸 4 秒/停 7 秒/呼 8 秒并最多 4 个周期。来源：[Garden 页面引用的当前部署 chunk](https://patience.toys/_next/static/chunks/063a5d09eb31818e.js)，定位：`PATTERNS`、`RHYTHMS`。
- Night 页面是全屏 ASCII 场景；当前部署源码用 `mousemove`、`pointerdown`、`wheel`、`keydown`、`touchmove` 改变 depth/weather 变量，用 `requestAnimationFrame` 渲染星空、月亮、星座和低概率 whisper/leaf/owl 事件。来源：[Night 页面](https://patience.toys/night-of-stillness)、[当前部署 chunk](https://patience.toys/_next/static/chunks/4a7bc47bc68f6844.js)，定位：`window.addEventListener`、`requestAnimationFrame`、`onWhisper`、`onConstellation`。
- 当前音频 hook 使用 `AudioContext`、GainNode、OscillatorNode、AudioWorklet/sound bank，并把静音偏好写入 `localStorage`；页面有 `[ sound off ]` / `[ sound on ]` 控制。来源：[当前部署音频 chunk](https://patience.toys/_next/static/chunks/7fc89975732d024b.js)，定位：`useAmbientAudio`、`AudioContext`、`localStorage.setItem("patience-toys-audio-muted"`；[Night 页面](https://patience.toys/night-of-stillness)。

**核心交互与继续玩的原因**

- 核心交互：选择一个节奏，跟随视觉/声音变化；或在无分数的夜空里什么也不做，让时间、输入和低概率事件逐步改变场景。
- **设计推断**：它不是用“再赢一局”留人，而是用多入口、多节奏和等待中的微事件让用户自愿留下；这是一种“可退出的浪费时间”。
- **设计推断**：`there is no score` 是重要的反目标声明，可以让中文站的趣味感不必依赖排行榜或羞辱式计时。

**可借鉴点**

- 把中文站拆成短而独立的“废练习”：一分钟看一朵花长出来、三十秒等一只虚构昆虫出现、跟着节拍让一块无用石头变色。
- 允许节奏、音量、运动量三种独立调节；把“放松”做成控制权，而不是强迫用户听声音。
- 低概率事件要有上限和可复现种子，避免用户以为页面坏了。

**不能照搬的风险**

- 呼吸/夜空动效和持续声音仍可能造成不适；W3C WCAG 2.3.3 的“可关闭非必要交互动效”与 1.4.2 的音频控制仍然适用。
- 当前源码包含较复杂的 Web Audio 合成和 `AudioWorklet`/sound bank，不能为了“有氛围”盲目照搬；先用单个短音效和主音量 GainNode。
- “无分数”不代表没有注意力风险；应有返回、停止、静音和页面隐藏时暂停。

### 3.12 OMFGDOGS：一次点击解锁视觉、声音和隐藏彩蛋

**官方 URL 与源码**

- 官方页面：[https://www.omfgdogs.com/](https://www.omfgdogs.com/)。
- 官网 HTML：[https://www.omfgdogs.com/](https://www.omfgdogs.com/)，样式为 [omfgdogs.css](https://www.omfgdogs.com/omfgdogs.css)，彩蛋脚本为 [js/wat.js](https://www.omfgdogs.com/js/wat.js)。
- 页面 footer 只露出 `escism.net` 和 `@eataudio`，没有明确写出“created by”句子；作者栏因此记为“页面露出账号，原作者未明确”。

**来源事实**

- HTML 用一个全屏 overlay 和 play 按钮拦截首次点击；`off()` 隐藏 overlay 并调用 `audio.play()`，音频元素设置 `loop`，来源是 `omfgdogs.mp3`。来源：[官网 HTML](https://www.omfgdogs.com/)。
- CSS 把 `omfgdogs.gif` 设置为 body 背景，意味着主要视觉是持续 GIF；播放层的 SVG 只负责引导第一次点击。来源：[omfgdogs.css](https://www.omfgdogs.com/omfgdogs.css)。
- `js/wat.js` 监听 Konami code；首次触发时暂停音频并追加一个 autoplay、controls、loop 的 WebM 视频，再次触发时移除视频并恢复音频。来源：[wat.js](https://www.omfgdogs.com/js/wat.js)。
- 页面还链接三个狗类组织捐款入口。来源：[官网 HTML](https://www.omfgdogs.com/)。

**核心交互与继续玩的原因**

- 核心交互：先点击解锁声音和奔跑狗 GIF；知道“还有一个 Konami code”后，用户继续探索隐藏层。
- **设计推断**：单一素材被推到荒谬极限，第一次反馈非常直接；隐藏彩蛋为熟悉键盘用户提供第二次探索，不需要增加主界面复杂度。

**可借鉴点**

- 中文站可以设计“点击一次改变整页状态，输入一组常见键再改变一次”的双层结构，但彩蛋应有可选提示，不能把主要功能藏在键盘秘籍里。
- 声音必须在用户明确点击后启动，音量控制应在第一屏可达；这是可借鉴其解锁时机、不可借鉴其无控制的部分。

**不能照搬的风险**

- 页面主体验是循环 GIF + 循环音频；音频由首次点击启动，因此不直接等同于 WCAG 1.4.2 所说的“自动播放”，但当前 HTML 没有页面内独立暂停/音量控件，用户点击后难以独立停止声音，仍应把它当作音频控制的反例。来源：[官网 HTML](https://www.omfgdogs.com/)、[Audio Control](https://www.w3.org/WAI/WCAG22/Understanding/audio-control.html)。
- GIF、音频、视频和捐款品牌都涉及第三方权利或维护关系，不能直接搬运。

## 4. 浏览器规范与可落地实现约束

### 4.1 Page Visibility：隐藏页必须暂停或降载

**来源事实**

- 当前 HTML Living Standard 的 Page Visibility 章节定义文档状态为 `hidden` 或 `visible`，`document.visibilityState` 读取状态，状态改变时触发 `visibilitychange`。来源：[WHATWG HTML §6.2 Page visibility](https://html.spec.whatwg.org/multipage/interaction.html#page-visibility)。
- W3C 的旧 Page Visibility 文档已经标注为 discontinued draft，并明确要求后续技术工作参考 WHATWG HTML；旧文档的非规范示例仍很直白：隐藏时暂停视频，显示时恢复，并可暂停/节流动画、分析和其他处理。来源：[W3C Page Visibility Level 2](https://www.w3.org/TR/page-visibility-2/)，注意其 Status of This Document。
- WHATWG 还说明用户激活和隐藏/后台状态会影响浏览器对页面工作的处理；隐藏页面可能被节流。来源：[WHATWG Page Visibility](https://html.spec.whatwg.org/multipage/interaction.html#page-visibility)。

**对中文趣味站的建议**

- 默认策略：`hidden` 时停止 `requestAnimationFrame`、暂停音频、停止产生随机事件、冻结可见计时；`visible` 时从当前状态恢复。
- 如果产品故意让“后台挂机时间”继续累计，必须把“后台也算时间”写在计时器附近，并接受浏览器节流导致的非精确性；Pug in a Rug 的作者自己把这种现象称为浏览器资源节流造成的“happy accident”。来源：[作者说明](https://theuselessweb.com/sites/pug-in-a-rug/)。
- 访问统计若只想记录一次会话，不要用每帧循环；页面隐藏时也不要继续上报高频坐标或事件。

### 4.2 Fullscreen API：必须是用户主动进入，并保证可退出

**来源事实**

- Fullscreen Standard 的 `Element.requestFullscreen()` 需要 fully active 文档、Fullscreen 权限和 transient user activation；不满足条件会拒绝 Promise。来源：[WHATWG Fullscreen §3 API](https://fullscreen.spec.whatwg.org/#dom-element-requestfullscreen)。
- 同一规范定义 `document.fullscreenElement`、`exitFullscreen()`、`fullscreenchange` 和 `fullscreenerror`；用户代理也可以在必要时结束全屏。来源：[Fullscreen API](https://fullscreen.spec.whatwg.org/)，定位“API”“UI”“Security and Privacy Considerations”。
- Fullscreen 是 Permissions Policy 控制特性，默认 allowlist 为 `'self'`；嵌套 iframe 需要明确允许。来源：[Fullscreen §7 Permissions Policy Integration](https://fullscreen.spec.whatwg.org/#permissions-policy-integration)。

**对中文趣味站的建议**

- 只在“进入沉浸模式”按钮或明确双击后调用 `requestFullscreen()`，不要页面加载自动全屏。
- 监听 `fullscreenchange` 更新 UI；始终显示“退出沉浸”提示，接受 Esc/浏览器退出，不要用键盘锁困住用户。
- 进入全屏后再可选请求 Wake Lock，退出或页面隐藏时释放；不能把屏幕常亮当作留存机制。

### 4.3 Pointer Events：统一鼠标、笔和触控，但不能替代键盘可访问性

**来源事实**

- Pointer Events Level 3 的目标是用同一抽象处理鼠标、笔、触控，并提供 `pointerdown`、`pointermove`、`pointerup`、`pointerType`、压力和接触几何等信息。来源：[W3C Pointer Events Level 3 §1 Introduction](https://www.w3.org/TR/pointerevents3/#intro)。
- `pointerType` 的规范值包括 `mouse`、`pen`、`touch`；规范同时说明 Pointer Events 不覆盖键盘或类似键盘接口，作者应补充键盘事件或更高层的 focus/click 等等价操作。来源：[Pointer Events §4.1 PointerEvent interface](https://www.w3.org/TR/pointerevents3/#pointerevent-interface)、[§1 Introduction](https://www.w3.org/TR/pointerevents3/#intro)。
- 直接操作设备在 `pointerdown` 时可能隐式建立 pointer capture；规范提供 `setPointerCapture`/`releasePointerCapture`，适合拖拽过程中指针离开元素的情况。来源：[Pointer Events §9 Pointer capture](https://www.w3.org/TR/pointerevents3/#pointer-capture)。

**对中文趣味站的建议**

- 拖拽玩具使用 `pointerdown/move/up/cancel`，在 `pointerdown` 后调用 `setPointerCapture(pointerId)`；清理时释放。
- 读取 `pointerType` 只用于调整反馈，不要把“移动端”当成“没有鼠标”的唯一判断；CSS 的 `hover`/`pointer` media query 可辅助布局。
- 每个鼠标玩法至少给一个触控或键盘替代动作；“Pointer Pointer”可以把“停住指针”替换成“聚焦并停住一个焦点对象”。

### 4.4 Web Audio 与 HTML User Activation：声音应被用户解锁并可独立关闭

**来源事实**

- Web Audio 规范把 `AudioContext` 的初始状态定义为 `suspended`；`running` 才表示音频正在处理。来源：[Web Audio API §1.1 BaseAudioContext](https://webaudio.github.io/web-audio-api/#BaseAudioContext)。
- Web Audio 提供音频节点图、GainNode、OscillatorNode、AudioBufferSourceNode、AudioWorklet 等；规范明确适用于游戏和交互应用，但其当前页面是 Editor's Draft，应在工程实现中同时测试浏览器差异。来源：[Web Audio API](https://webaudio.github.io/web-audio-api/)，定位“Status of this document”“Features”。
- WHATWG HTML 定义 transient user activation，并把它作为部分令人烦扰的 API 的门槛；Fullscreen 是明确例子。来源：[WHATWG HTML §6.4 Tracking user activation](https://html.spec.whatwg.org/multipage/interaction.html#tracking-user-activation)。
- WCAG 1.4.2 要求：若音频自动播放超过 3 秒，应有独立暂停/停止或独立音量机制；W3C 还建议声音由用户动作启动，避免妨碍屏幕阅读器。来源：[W3C Audio Control](https://www.w3.org/WAI/WCAG22/Understanding/audio-control.html)。

**对中文趣味站的建议**

- 首次按钮动作中创建/恢复 `AudioContext`，把所有音源接到一个 master GainNode；首屏提供可见 `[声音：开/关]`，而不是要求用户寻找隐藏的 HTML audio 控件。
- 事件音效用短 one-shot 并设置淡入/淡出；循环环境声默认低音量，离开页面或 `visibilityState=hidden` 时暂停/关闭。
- 若声音承担信息，不要只给听觉反馈；提供文字状态或视觉反馈。若是纯装饰，则允许彻底关闭。

### 4.5 Intersection Observer：无限内容应延迟产生

**来源事实**

- Intersection Observer 以异步方式报告目标元素相对 root/viewport 的交叉状态，适合预加载、延迟加载和只渲染可见子集；其设计目标之一是避免持续轮询布局造成的性能开销。来源：[W3C Intersection Observer §1 Introduction](https://w3c.github.io/IntersectionObserver/#introduction)。
- `rootMargin` 可以扩大或缩小 root 的交叉矩形，阈值在交叉比例跨越时触发；回调是异步投递的。来源：[Intersection Observer §2.2/§2.4](https://w3c.github.io/IntersectionObserver/#intersection-observer-interface)。
- Long Doge 的 `rootMargin: 0px 0px 200% 0px` 是实际应用案例：靠近视口时提前追加内容。来源：[Long Doge index.js](https://longdogechallenge.com/index.js)。

**对中文趣味站的建议**

- 对“无限长”页面只提前生成 1–2 屏；远离视口的内容用可复用模板或虚拟化，不要永久累积 DOM。
- 观测到元素后立即 `unobserve()`，避免已经完成加载的目标持续触发；这也是规范为懒加载列出的用法。
- 交叉观察只负责“何时生成/加载”，不要在回调里做重型同步布局或一次创建几千个节点。

### 4.6 `prefers-reduced-motion` 与暂停/停止/隐藏

**来源事实**

- Media Queries Level 5 定义 `prefers-reduced-motion` 作为用户对较少非必要运动的偏好查询。来源：[CSS Media Queries Level 5 §12.1](https://drafts.csswg.org/mediaqueries-5/#prefers-reduced-motion)。
- WCAG 2.3.3 说明交互触发的非必要运动应可关闭，或使用用户代理/操作系统的 reduced-motion 偏好；文档明确提到眩晕、恶心、头痛等风险。来源：[W3C Animation from Interactions](https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions.html)。
- WCAG 2.2.2 对自动开始、超过 5 秒、与其他内容并行的移动/滚动/自动更新内容要求暂停、停止或隐藏机制，除非运动是活动必需部分。来源：[W3C Pause, Stop, Hide](https://www.w3.org/WAI/WCAG22/Understanding/pause-stop-hide.html)。

**对中文趣味站的建议**

- CSS 至少提供：

```css
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 0.01ms !important;
    scroll-behavior: auto !important;
  }
}
```

- 对 Canvas/Web Audio/JS 定时器不能只靠 CSS：启动时读取 `matchMedia('(prefers-reduced-motion: reduce)')`，在 JS 状态机中切换静态图、停止 parallax、减少粒子和关闭自动事件。
- 第一屏放置一个独立“暂停全部动效”控制；不要让 hover 离开后自动恢复，因为 W3C 对可暂停机制要求不能绑架焦点。
- 强刺激页面应避免大面积高亮闪烁；若确有快速闪烁，另行按 WCAG 2.3/闪烁阈值测试，不把“只是整蛊”当豁免。

## 5. 注意力、好奇心与奖励反馈：只采用可追溯的原始研究

### 5.1 Kang 等，2009：好奇心会提高探索成本意愿，并与记忆相关

- 原始论文记录：[PubMed PMID 19619181](https://pubmed.ncbi.nlm.nih.gov/19619181/)，DOI：[10.1111/j.1467-9280.2009.02402.x](https://doi.org/10.1111/j.1467-9280.2009.02402.x)。
- 研究事实：参与者阅读 trivia 问题时，好奇心水平与尾状核等预期奖励相关区域活动相关；行为实验中，好奇心高时，人们愿意付出有限 token 或等待时间来获得答案；后续记忆测试中，好奇心高的问题答案更容易被回忆。
- 研究边界：这是 trivia、fMRI、等待/资源成本和记忆任务，不是网站留存实验；不能把结果直接表述为“好奇心一定使用户在线更久”。
- **设计推断**：中文站可以在揭晓前让用户先猜一个答案或做一个低成本选择；“先产生自己的预测，再揭晓”比凭空延迟更容易形成有意义的期待。

### 5.2 Gruber、Gelman、Ranganath，2014：期待阶段比结果阶段更值得设计

- 原始论文：[PubMed PMID 25284006](https://pubmed.ncbi.nlm.nih.gov/25284006/)，免费作者稿：[PMC4252494](https://pmc.ncbi.nlm.nih.gov/articles/PMC4252494/)，DOI：[10.1016/j.neuron.2014.08.060](https://doi.org/10.1016/j.neuron.2014.08.060)。
- 研究事实：高好奇心状态下，参与者对 trivia 答案以及同时出现的无关面孔都有更好的记忆；高好奇心与中脑、伏隔核活动增强相关；预测记忆收益的关键活动主要发生在答案出现前的期待阶段；效果在即时/延迟一天的测试中都出现。
- 研究边界：样本是实验室 fMRI 和记忆任务，作者也提醒对日常兴趣的近似有限；不能把神经影像结果简化成“多巴胺按钮”。
- **设计推断**：一个中文趣味回合可分为“提示/猜测 -> 100–1500 ms 等待 -> 回答/视觉结果 -> 一句状态反馈”。应设计期待阶段的视觉和声音，而不是只做最终大爆炸。

### 5.3 Brod、Breitwieser，2019：让用户预测，知识缺口会更具体

- 原始论文：[PubMed PMID 31646002](https://pubmed.ncbi.nlm.nih.gov/31646002/)，免费全文：[PMC6803639](https://pmc.ncbi.nlm.nih.gov/articles/PMC6803639/)，DOI：[10.1038/s41539-019-0056-y](https://doi.org/10.1038/s41539-019-0056-y)。
- 研究事实：参与者对数字事实先做预测或举例，再看正确答案；预测条件产生更多高好奇心评价，高好奇心与更好的正确答案记忆及更大的瞳孔变化相关。
- **设计推断**：把“猜”做成中文网站的最小交互原语：先让用户点“左/右”、拖到一个位置、输入一个字，再揭晓荒谬结果；预测不必正确，但会让结果与用户自己的行动建立关系。
- 研究边界：这是学习任务，不是证明“用户会长期回来”的证据；不要把一个小实验外推成增长承诺。

### 5.4 Killingsworth、Gilbert，2010：不要把所有离题时间都包装成幸福

- 原始研究记录：[PubMed PMID 21071660](https://pubmed.ncbi.nlm.nih.gov/21071660/)，DOI：[10.1126/science.1192439](https://doi.org/10.1126/science.1192439)。
- 研究事实：作者用手机技术采样人们当下的想法、感受和行为，报告人们想到当下之外的事情几乎与想到当下的事情一样频繁，并且这种状态通常使人更不快乐。
- 研究边界：它研究的是日常心智游移，不是趣味网站，也不能推出“所有浪费时间都不好”。
- **设计推断**：中文站可以把“有意休息”与“被强行拖住”区分开：一眼可见的退出、暂停、返回、静音、重置和本地清除，不设置羞辱式“你已经浪费了 X 小时还不能走”的阻断。

### 5.5 不采用的泛化说法

- 本次没有把“可变奖励必然让人上瘾”“多巴胺让人停不下来”“随机奖励越不透明越有效”写成研究结论。
- 原始论文支持的是具体实验中的好奇心、预测、期待、资源/等待成本、神经活动或记忆差异；把它们迁移到网站循环只能标为设计推断，并应通过用户测试验证。
- 对中文站而言，使用稀有事件的目的应是增加可探索性和幽默节奏，而不是通过隐藏退出、自动声音或无限后台运行制造被动留存。

## 6. 给中文趣味网站的机制组合建议

### 6.1 推荐的最小回合

1. **一句话规则**：例如“先猜这只纸箱会滚向哪边”。
2. **一个主输入**：点击、拖拽、停住、滚轮或键盘中的一个；同时提供触控/键盘等价操作。
3. **即时反馈**：动作后的第一反馈应在用户仍能把动作和结果联系起来时出现；视觉可以 100–300 ms 内响应，声音仅在用户开启后出现。
4. **一个可见状态**：次数、称号、当前阶段或“已发现 N 个”，不要把唯一进度藏在后台。
5. **一个未知量**：下一张图、下一句吐槽、罕见事件或一条局部路径；未知量要能在合理次数内出现。
6. **一个出口**：暂停、返回、静音、低运动、重置、清除本地状态。

### 6.2 三种可以直接原型化的中文机制

**机制 A：中文“先猜再揭晓”**

- 页面展示一个非常普通的中文物件，例如“这杯奶茶还有几口会自己消失？”
- 用户拖动滑块或点一个选项先猜；随后系统用轻微延迟揭晓一个荒谬结果。
- 每轮把用户预测映射到不同的动画路径；不存原始输入到服务器。
- 依据：[Kang](https://pubmed.ncbi.nlm.nih.gov/19619181/)、[Brod](https://pubmed.ncbi.nlm.nih.gov/31646002/)。

**机制 B：中文“无尽但可数”**

- 页面是不断延长的中文 ASCII 物件，例如“永远没有尽头的外卖小票/排队号码/免责声明”。
- 每 10、50、100 个单位出现一次文案或版式变化；每个阶段可能出现一个稀有按钮。
- 用 `IntersectionObserver` 只生成即将出现的内容；远处内容回收或使用固定窗口。
- 依据：[Long Doge 官网源码](https://longdogechallenge.com/index.js)、[Intersection Observer](https://w3c.github.io/IntersectionObserver/)。

**机制 C：中文“被回应的光标/触控点”**

- 用户在屏幕上移动或拖动一个点，停住后，系统从本地图片/插画中选择一位“路人”来指向、吐槽或注视该位置。
- 只传静态资源，坐标留在本地；每次排除最近几次素材，避免重复。
- 移动端采用拖动/点击固定点；键盘可用焦点对象代替真实鼠标。
- 依据：[Pointer Pointer source map](https://pointerpointer.com/static/js/main.919b6db1.chunk.js.map)、[Pointer Events](https://www.w3.org/TR/pointerevents3/)。

### 6.3 工程默认值与验收项

| 领域 | 默认建议 | 验收问题 |
|---|---|---|
| 计时 | 用户第一次主动动作后开始；隐藏页默认暂停 | 切后台后是否仍悄悄加时间？是否解释过？ |
| 动画 | `requestAnimationFrame` + 可暂停状态机 | 关闭动效后是否真的停止 Canvas/粒子/视差？ |
| 触控 | Pointer Events + capture + `touch-action` | 手指移出目标后拖动是否仍稳定？ |
| 键盘 | 所有核心动作有 focus/Enter/Space 或键盘替代 | 不使用鼠标能否开始、暂停、退出、重置？ |
| 声音 | 用户动作解锁；master GainNode；首屏静音 | 屏幕阅读器音频是否被盖住？是否可独立静音？ |
| 全屏 | 只在用户动作中调用；监听 change/error | Esc、浏览器按钮和自有按钮能否退出？ |
| 无限内容 | `IntersectionObserver` 预加载；限制 DOM | 滚动一小时后 DOM/内存是否线性失控？ |
| 隐私 | 默认无账号、无上传、无原始坐标上报 | 页面是否能明确回答“收集了什么、为何收集、保存多久”？ |
| 素材 | 自制、明确授权或逐项署名 | 是否能为每张图片/声音提供来源和许可？ |
| 无障碍 | reduced motion、暂停、静音、文字状态 | 动效/声音关闭后核心玩具是否仍可理解？ |

## 7. 已实际验证的来源清单

### 案例官网与源码

- [The Useless Web 首页](https://theuselessweb.com/)
- [The Useless Web 部署脚本](https://theuselessweb.com/js/uselessweb.js)
- [The Useless Web Sites 目录](https://theuselessweb.com/sites/)
- [The Useless Web Long Doge 作者说明](https://theuselessweb.com/sites/long-doge-challenge/)
- [The Useless Web Checkbox Race 作者说明](https://theuselessweb.com/sites/checkbox-race/)
- [The Useless Web One Square Minesweeper 作者说明](https://theuselessweb.com/sites/one-square-minesweeper/)
- [The Useless Web Pug in a Rug 作者说明](https://theuselessweb.com/sites/pug-in-a-rug/)
- [The Useless Web Privacy](https://theuselessweb.com/privacy)
- [The Useless Web Terms](https://theuselessweb.com/terms)
- [Pointer Pointer 官网](https://pointerpointer.com/)
- [Pointer Pointer deployed source map](https://pointerpointer.com/static/js/main.919b6db1.chunk.js.map)
- [Cat Bounce 官网](https://cat-bounce.com/)
- [Cat Bounce About](https://cat-bounce.com/about/index.html)
- [Cat Bounce deployed HTML](https://cat-bounce.com/)
- [Zoomquilt 官网](https://zoomquilt.org/)
- [Zoomquilt animation script](https://zoomquilt.org/zoomquilt.js?v13)
- [Zoomquilt Privacy & Legal Notice](https://zoomquilt.org/impressum.html)
- [Long Doge 官网](https://longdogechallenge.com/)
- [Long Doge `index.js`](https://longdogechallenge.com/index.js)
- [Checkbox Race 官网](https://checkboxrace.com/)
- [Checkbox Race 官方 GitHub](https://github.com/tholman/checkboxrace)
- [Checkbox Race `script.js`](https://raw.githubusercontent.com/tholman/checkboxrace/master/script.js)
- [One Square Minesweeper 官网](https://onesquareminesweeper.com/)
- [One Square Minesweeper 官方 GitHub](https://github.com/tholman/one-square-minesweeper)
- [One Square Minesweeper `index.js`](https://raw.githubusercontent.com/tholman/one-square-minesweeper/master/index.js)
- [Pug in a Rug 官网](https://puginarug.com/)
- [Pug in a Rug `index.js`](https://puginarug.com/index.js)
- [Paper Toilet 官网 HTML](https://papertoilet.com/)
- [Paper Toilet `Piece.js`](https://papertoilet.com/Piece.js)
- [Paper Toilet `Config.js`](https://papertoilet.com/Config.js)
- [Paper Toilet `Util.js`](https://papertoilet.com/Util.js)
- [WindowSwap 官网 HTML/metadata](https://window-swap.com/)
- [patience.toys 入口](https://patience.toys/)
- [patience.toys Garden](https://patience.toys/garden-of-breathing)
- [patience.toys Night](https://patience.toys/night-of-stillness)
- [patience.toys breathing scene chunk](https://patience.toys/_next/static/chunks/063a5d09eb31818e.js)
- [patience.toys night scene chunk](https://patience.toys/_next/static/chunks/4a7bc47bc68f6844.js)
- [patience.toys audio chunk](https://patience.toys/_next/static/chunks/7fc89975732d024b.js)
- [OMFGDOGS 官网](https://www.omfgdogs.com/)
- [OMFGDOGS CSS](https://www.omfgdogs.com/omfgdogs.css)
- [OMFGDOGS `wat.js`](https://www.omfgdogs.com/js/wat.js)

### 规范与官方无障碍资料

- [WHATWG HTML Page Visibility](https://html.spec.whatwg.org/multipage/interaction.html#page-visibility)
- [WHATWG HTML User Activation](https://html.spec.whatwg.org/multipage/interaction.html#tracking-user-activation)
- [WHATWG Fullscreen Standard](https://fullscreen.spec.whatwg.org/)
- [W3C Pointer Events Level 3](https://www.w3.org/TR/pointerevents3/)
- [Web Audio API](https://webaudio.github.io/web-audio-api/)
- [W3C Intersection Observer](https://w3c.github.io/IntersectionObserver/)
- [CSS Media Queries Level 5: `prefers-reduced-motion`](https://drafts.csswg.org/mediaqueries-5/#prefers-reduced-motion)
- [W3C WCAG 2.2 Pause, Stop, Hide](https://www.w3.org/WAI/WCAG22/Understanding/pause-stop-hide.html)
- [W3C WCAG 2.2 Audio Control](https://www.w3.org/WAI/WCAG22/Understanding/audio-control.html)
- [W3C WCAG 2.2 Animation from Interactions](https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions.html)

### 原始研究论文/官方论文记录

- [Kang et al. 2009, PubMed PMID 19619181](https://pubmed.ncbi.nlm.nih.gov/19619181/)
- [Kang et al. 2009, DOI](https://doi.org/10.1111/j.1467-9280.2009.02402.x)
- [Gruber et al. 2014, PubMed PMID 25284006](https://pubmed.ncbi.nlm.nih.gov/25284006/)
- [Gruber et al. 2014, PMC4252494](https://pmc.ncbi.nlm.nih.gov/articles/PMC4252494/)
- [Gruber et al. 2014, DOI](https://doi.org/10.1016/j.neuron.2014.08.060)
- [Brod & Breitwieser 2019, PubMed PMID 31646002](https://pubmed.ncbi.nlm.nih.gov/31646002/)
- [Brod & Breitwieser 2019, PMC6803639](https://pmc.ncbi.nlm.nih.gov/articles/PMC6803639/)
- [Brod & Breitwieser 2019, DOI](https://doi.org/10.1038/s41539-019-0056-y)
- [Killingsworth & Gilbert 2010, PubMed PMID 21071660](https://pubmed.ncbi.nlm.nih.gov/21071660/)
- [Killingsworth & Gilbert 2010, DOI](https://doi.org/10.1126/science.1192439)

## 8. 当前环境无法核验或不应当作已验证事实的链接

以下链接在本次环境中返回 transport error、非 2xx、SPA 空壳或超出抓取限制；它们没有被用来支撑正文中的已核验事实。

- [staggeringbeauty.com](https://staggeringbeauty.com/)：本次抓取 transport error；The Useless Web 的[官方部署脚本](https://theuselessweb.com/js/uselessweb.js)仍把旧 HTTP URL 列在站点池中，但这不足以证明当前页面可用，因此未计入已核验案例。
- [endless.horse](https://endless.horse/)：本次抓取 transport error；[The Useless Web 的 Endless Horse 说明页](https://theuselessweb.com/sites/endless-horse/)的作者访谈和机制故事已核验，但实际站点当前可用性未核验，未把它列入“当前可访问案例”。
- [donothingfor2minutes.com](https://www.donothingfor2minutes.com/)：本次抓取 transport error；官网部署脚本中该旧链接还是注释状态，未把它当作当前可访问案例。
- [eelslap.com](https://eelslap.com/)：本次抓取 transport error，未把它当作当前可访问案例。
- [window-swap.com/about](https://window-swap.com/about)、[window-swap.com/privacy](https://window-swap.com/privacy)、[window-swap.com/terms](https://window-swap.com/terms)：均未得到可用页面；因此 WindowSwap 部分只使用官网首页 HTML metadata，不推断其隐私政策、上传协议或作者身份。
- [github.com/timholman/theuselessweb](https://github.com/timholman/theuselessweb)：本次返回 404；The Useless Web 的正文机制使用官网 HTML/部署脚本，不把该 URL 当作仓库。
- [github.com/timholman/pug-in-a-rug](https://github.com/timholman/pug-in-a-rug)：本次返回 404；Pug in a Rug 使用官网脚本和作者自己的 Useless Web 说明页，不把该 URL 当作仓库。
- [github.com/zoomquilt/zoomquilt](https://github.com/zoomquilt/zoomquilt)：本次返回 404；Zoomquilt 使用官网历史页和官网 `zoomquilt.js`，不把该 URL 当作仓库。
- `patience.toys/site.webmanifest`：本次返回 404；不影响已从入口、子页面和部署 chunk 核验的页面/机制事实。
- WindowSwap 主 bundle：官网 HTML 引用的 `main.70d6ab13775113bf5c8a.js` 超过本次抓取工具 5 MB 限制；没有根据未读到的 bundle 猜测 API 或上传实现。

## 9. 研究过程与限制

- 实际使用了官网 HTML/Markdown、官网部署 JavaScript/source map、官方 GitHub 页面/raw 文件、WHATWG/W3C 页面和 PubMed/PMC 页面。
- PubMed 的检索页只用于定位正确 PMID；正文事实均追到单篇 PubMed 记录或 PMC 全文，不把检索摘要之外的二手内容当依据。
- 由于当前环境没有浏览器自动化点击/视觉录制工具，“实际验证”主要是网络可访问性、页面 HTML、脚本和源码行为静态核验；Pointer Pointer、WindowSwap 等 JavaScript 应用不能据此宣称在屏幕上完成了完整交互测试。
- 本报告没有修改任何现有研究笔记；只新增本文件。
