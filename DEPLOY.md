# 部署到 Linux 服务器

Web 应用 = FastAPI 后端（`backend/`）+ Vue 前端（`frontend/dist`）。后端托管静态前端，单进程即可对外服务。

## 一、Docker（推荐）

```bash
# 仅核心（不含 OMR 引擎，识别引擎显示"未安装"）
docker build -t harp-tab .
docker run -d -p 8000:8000 harp-tab

# 含深度学习 OMR 引擎（homr + oemer，镜像更大）
docker build --build-arg WITH_OMR=1 -t harp-tab:omr .
docker run -d -p 8000:8000 harp-tab:omr

# 需要 Audiveris（Java，适合干净矢量 PDF）再加 Java 运行时
docker build --build-arg WITH_OMR=1 --build-arg WITH_JAVA=1 -t harp-tab:full .
```

访问 `http://<服务器>:8000`，导航栏「图片 → 口琴谱」即 OMR / 简谱识别页面。

## 二、裸机（systemd + uvicorn）

```bash
# 1. 依赖
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# 可选：安装要用的 OMR 引擎
pip install homr oemer        # 深度学习识别
# Audiveris：安装 Java 版并把 `audiveris` 放进 PATH

# 2. 构建前端
npm --prefix frontend ci && npm --prefix frontend run build

# 3. 启动
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

`systemd` 单元示例（`/etc/systemd/system/harp-tab.service`）：

```ini
[Unit]
Description=Harmonica Tab Engine
After=network.target

[Service]
WorkingDirectory=/opt/harp-tab
ExecStart=/opt/harp-tab/.venv/bin/uvicorn backend.main:app --host 0.0.0.0 --port 8000
Restart=always
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now harp-tab
```

## 三、OMR 引擎说明

`/api/omr/engines` 会实时报告每个引擎是否可用；识别时默认按 `homr → oemer → audiveris` 回退。也可在页面/请求里指定 `engine`。

| 引擎 | 适用 | 安装 |
|---|---|---|
| homr | 照片/手机拍摄 | `pip install homr` |
| oemer | 图片（TensorFlow） | `pip install oemer` |
| audiveris | 干净印刷/矢量 PDF | Java CLI，`audiveris` 入 PATH |

命令可用环境变量覆盖：`HOMR_CMD` / `OEMER_CMD` / `AUDIVERIS_CMD`。

**降级契约**：识别出 MusicXML 后，即使简谱生成失败，接口也返回五线谱（MusicXML），前端提示"已退化为钢琴谱"。只有所有识别引擎都失败才返回 `ERR_OMR`。

## 反向代理（Nginx）建议

```nginx
server {
  listen 80;
  server_name your.domain;
  client_max_body_size 40m;      # 乐谱图片/PDF 上传
  location / {
    proxy_pass http://127.0.0.1:8000;
    proxy_set_header Host $host;
  }
}
```
