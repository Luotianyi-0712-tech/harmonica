# 12 — 应用骨架 + 栏目②最小闭环

**What to build:** 网站第一条垂直切片：Vite+Vue3 前端脚手架（导航壳：三栏目+文档入口）、FastAPI 后端（/api/convert 对接引擎、/api/samples、统一错误结构）、示例曲库一键加载、半音阶谱面简易渲染、错误卡片。浏览器打开 → 选示例 → 看到 tab 谱。

**Blocked by:** 11（引擎能力包）

**Status:** ready-for-agent

- [ ] 前端脚手架可构建可测试（Vite+Vue3+Vitest）
- [ ] /api/convert 接收文件与文本输入 + Options，返回结构化结果；异常统一 {code,message,detail}
- [ ] /api/samples 返回示例曲库清单
- [ ] 导航壳：三栏目路由 + 文档入口
- [ ] 示例加载 → 半音阶谱面渲染（音名+tab 文本行，简易版）
- [ ] 错误卡片组件（按 code 渲染，含步骤定位）
- [ ] API 端到端测试（TestClient：convert 各后端、错误码）
