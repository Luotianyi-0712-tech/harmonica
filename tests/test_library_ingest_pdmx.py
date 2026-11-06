"""M6b: PDMX ingest — stream tar.gz into SQLite BLOBs, licence filter, limits."""
from __future__ import annotations

import io
import json
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "library"))

import ingest_pdmx  # noqa: E402

from backend.library import db as libdb  # noqa: E402
from backend.library.ingest import iter_pdmx_meta  # noqa: E402
from backend.library.search import search  # noqa: E402

pytestmark = pytest.mark.unit

FIXTURES = Path(__file__).parent / "fixtures" / "library"
MIDI_OK = b"MThd" + b"\x00\x00\x00\x06\x00\x01\x00\x02\x01\xe0" + b"\x00" * 32


def _build_tar(path: Path, members: dict[str, bytes]) -> Path:
    with tarfile.open(path, "w:gz") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return path


@pytest.fixture()
def tar_path(tmp_path):
    return _build_tar(tmp_path / "mid.tar.gz", {
        "mid/1/1/good1.mid": MIDI_OK,
        "mid/1/1/bad.mid": b"not a midi file",
        "mid/1/1/conflict.mid": MIDI_OK,
        "mid/1/1/good2.mid": MIDI_OK + b"\x01" * 8,
    })


class TestCsvFilter:
    def test_filter_counts(self):
        rows = list(iter_pdmx_meta(FIXTURES / "pdmx_small.csv"))
        ids = {r["id"] for r in rows}
        execs = [r for r in rows if r["title"] == "Minuet in G"][0]
        assert execs["license"] == "Public Domain"
        assert execs["composer"] == "Johann Sebastian Bach"
        assert execs["duration"] == 61.2
        # conflict=True and mid=N/A rows are dropped
        assert "pdmx:conflict" not in ids and "pdmx:nomid" not in ids
        assert len(rows) == 4

    def test_member_key(self):
        from backend.library.ingest import pdmx_member_key
        assert pdmx_member_key("./mid/1/2/x.mid") == "mid/1/2/x.mid"
        assert pdmx_member_key("mid/1/2/x.mid") == "mid/1/2/x.mid"


class TestIngest:
    def test_limit_free_ingest(self, tar_path, tmp_path):
        db = tmp_path / "lib.db"
        stats = ingest_pdmx.ingest(tar_path, FIXTURES / "pdmx_small.csv", db, limit=None)
        assert stats["inserted"] == 2  # good1 + good2
        assert stats["skipped_invalid"] == 1   # bad.mid (not MThd)
        assert stats["skipped_no_meta"] == 1   # conflict.mid filtered by CSV
        con = libdb.connect(db)
        assert con.execute("SELECT COUNT(*) FROM pieces").fetchone()[0] == 2
        assert con.execute("SELECT COUNT(*) FROM files").fetchone()[0] == 2
        row = con.execute("SELECT * FROM pieces WHERE id='pdmx:good1'").fetchone()
        assert row["has_midi"] == 1 and row["midi_sha1"] and row["midi_size"] == len(MIDI_OK)
        assert row["license"] == "Public Domain"
        assert search(con, "minuet")["total"] == 1
        assert search(con, "月光")["total"] == 1
        # idempotent re-run refreshes instead of duplicating
        ingest_pdmx.ingest(tar_path, FIXTURES / "pdmx_small.csv", db, limit=None)
        assert con.execute("SELECT COUNT(*) FROM pieces").fetchone()[0] == 2
        con.close()

    def test_limit(self, tar_path, tmp_path):
        db = tmp_path / "lib.db"
        stats = ingest_pdmx.ingest(tar_path, FIXTURES / "pdmx_small.csv", db, limit=1)
        assert stats["inserted"] == 1
        assert stats["truncated"] is True
        con = libdb.connect(db)
        assert con.execute("SELECT COUNT(*) FROM pieces").fetchone()[0] == 1
        con.close()

    def test_storage_guard_stops(self, tar_path, tmp_path):
        db = tmp_path / "lib.db"
        stats = ingest_pdmx.ingest(tar_path, FIXTURES / "pdmx_small.csv", db,
                                   limit=None, batch=1, max_bytes=1)
        assert stats["truncated"] is True
        assert "error" in stats
        assert stats["inserted"] >= 1

    def test_missing_csv_needs_flag(self, tar_path, tmp_path):
        with pytest.raises(SystemExit):
            ingest_pdmx.ingest(tar_path, tmp_path / "nope.csv", tmp_path / "lib.db",
                               limit=10)

    def test_metadata_less_mode(self, tar_path, tmp_path):
        db = tmp_path / "lib.db"
        stats = ingest_pdmx.ingest(tar_path, None, db, limit=2,
                                   allow_metadata_less=True)
        assert stats["inserted"] == 2
        con = libdb.connect(db)
        assert con.execute("SELECT COUNT(*) FROM files").fetchone()[0] == 2
        con.close()


class TestCli:
    def test_main_json(self, tar_path, tmp_path, capsys):
        db = tmp_path / "cli.db"
        code = ingest_pdmx.main(["--db", str(db), "--tar", str(tar_path),
                                 "--csv", str(FIXTURES / "pdmx_small.csv"),
                                 "--limit", "1", "--json"])
        assert code == 0
        out = json.loads(capsys.readouterr().out)
        assert out["inserted"] == 1
        assert out["pieces"] == 1

    def test_main_reports_stats(self, tar_path, tmp_path, capsys):
        db = tmp_path / "cli2.db"
        code = ingest_pdmx.main(["--db", str(db), "--tar", str(tar_path),
                                 "--csv", str(FIXTURES / "pdmx_small.csv")])
        assert code == 0
        text = capsys.readouterr().out
        assert "PDMX 入库" in text and "2 首" in text
