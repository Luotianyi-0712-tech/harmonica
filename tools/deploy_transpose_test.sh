#!/usr/bin/env bash
# Verify the transpose endpoint on the running server with a real MusicXML.
cd "/home/luo/Desktop/新建文件夹" || exit 1
VPY=".venv/bin/python"

# build a JSON body from the sample MusicXML
"$VPY" - <<'PY'
import json
xml = open("examples/twinkle.musicxml", encoding="utf-8").read()
json.dump({"musicxml": xml, "semitones": 2}, open("/tmp/tr.json", "w"))
print("body written")
PY

echo "=== POST /api/omr/transpose (semitones=2) ==="
curl -sS -X POST http://127.0.0.1:8008/api/omr/transpose \
  -H "Content-Type: application/json" -d @/tmp/tr.json -o /tmp/tr_out.json \
  -w "HTTP %{http_code}\n"

"$VPY" - <<'PY'
import json
d = json.load(open("/tmp/tr_out.json"))
print("key_label  :", d.get("key_label"))
print("note_names :", d.get("note_names", [])[:6])
print("semitones  :", d.get("semitones"))
print("jianpu[0]  :", d["jianpu"]["events"][0]["degree"] if d.get("jianpu") else None)
print("jianpu_svg :", bool(d.get("jianpu_svg")))
PY
echo "TRANSPOSE_TEST_DONE"
