#!/usr/bin/env bash
cd "/home/luo/Desktop/新建文件夹" || exit 1
echo "=== raw /api/omr response (no -f) ==="
curl -sS -X POST http://127.0.0.1:8008/api/omr \
  -F "file=@tests/fixtures/repo-samples/cwmrhondda_p2.png" -F "tempo=90" \
  -o /tmp/omr_out.json -w "HTTP %{http_code}\n" 2>&1
echo "=== body head ==="
head -c 800 /tmp/omr_out.json
echo
echo "=== server log tail (homr errors) ==="
tail -15 logs/uvicorn.log
