# v2 部署（systemd + Tailscale）

## 1. 构建前端
```bash
cd "/home/luo/Desktop/新建文件夹"
npm --prefix frontend ci
npm --prefix frontend run build
```

## 2. 安装 systemd 服务
```bash
sudo cp deploy/harp-tab.service /etc/systemd/system/harp-tab.service
sudo systemctl daemon-reload
sudo systemctl enable --now harp-tab
systemctl status harp-tab --no-pager
curl -fsS http://127.0.0.1:8010/api/health
```

## 3. Tailscale 映射（tailnet only）
```bash
tailscale serve --bg --https=8448 http://127.0.0.1:8010
tailscale serve status
```
访问：https://home-nas.tail4c9a02.ts.net:8448/

## 4. 数据目录
- `/home/luo/harp-tab-data/library.db`：PDMX 222,804 首（约 1.3GB）
- `/home/luo/harp-tab-data/`：cache/exports/jobs
- 曲库重跑：`python scripts/library/ingest_pdmx.py --tar /tmp/pdmx_mid.tar.gz --csv /tmp/PDMX.csv --db /home/luo/harp-tab-data/library.db`
- 中文流行 B 目录：`python scripts/library/seed_cn_catalog.py --db /home/luo/harp-tab-data/library.db`（只写外链，不抓文件）

## 5. 回滚
```bash
sudo systemctl stop harp-tab
cd "/home/luo/Desktop/新建文件夹"
git checkout baseline/wip-2026-11-06
tar -xzf ~/backups/harp-tab-pre-v2-YYYYMMDD-HHMMSS.tar.gz
npm --prefix frontend run build
sudo systemctl start harp-tab
```
数据目录不删；库可保留。

## 6. 日志
```bash
journalctl -u harp-tab -n 200 --no-pager
```
