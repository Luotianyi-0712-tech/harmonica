#!/usr/bin/env bash
# End-to-end OMR test through the running web API (/api/omr).
cd "/home/luo/Desktop/新建文件夹" || exit 1
VPY=".venv/bin/python"

curl -fsS -X POST http://127.0.0.1:8008/api/omr \
  -F "file=@tests/fixtures/repo-samples/cwmrhondda_p2.png" -F "tempo=90" \
  -o /tmp/omr_result.json 2>/tmp/omr_err.txt
rc=$?
if [ $rc -ne 0 ]; then
  echo "CURL_FAIL rc=$rc"; cat /tmp/omr_err.txt; exit 1
fi

"$VPY" - <<'PY'
import json
d = json.load(open("/tmp/omr_result.json"))
print("engine       :", d.get("engine"))
print("key/meter    :", d.get("key_label"), d.get("meter"))
print("voices       :", d.get("voice_count"))
print("musicxml len :", len(d.get("musicxml", "")))
j = d.get("jianpu")
print("jianpu       :", "OK events=%d" % len(j["events"]) if j else "None (degraded)")
print("jianpu_svg   :", "yes" if d.get("jianpu_svg") else "no")
print("melody notes :", len(d.get("melody", [])))
print("warnings     :", d.get("warnings", [])[:4])
if j:
    digs = " ".join(e["degree"] for e in j["events"][:24])
    print("first 24 dig :", digs)
PY
echo "OMR_API_TEST_DONE"
