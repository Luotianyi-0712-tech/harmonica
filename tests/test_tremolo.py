"""Seam 3 (tremolo backend): golden case T9 + keyed-harp behaviour."""
from engine.pipeline import Options, convert
from helpers import musicxml


def _t(midis, **opts):
    return convert(musicxml([[tuple(m) for m in midis]]), "musicxml",
                   Options(backend="tremolo", **opts))


class TestTremolo:
    def test_scale_notes_direct_tabs(self):
        r = _t([(60, 0, 1), (62, 1, 1), (64, 2, 1), (71, 3, 1), (95, 4, 1)])
        assert r.tabs == ["1B", "1D", "2B", "4D", "12D"]
        assert r.bends == []
        assert r.substitutions == []

    def test_t9_csharp5_substituted(self):
        r = _t([(72, 0, 1), (73, 1, 1), (74, 2, 1)])
        assert r.tabs[1] == "5D"
        assert r.note_names[1] == "D5"
        assert len(r.substitutions) == 1
        s = r.substitutions[0]
        assert s.original_midi == 73
        assert s.replaced_midi == 74
        assert s.reason == "strong"

    def test_suggestion_on_chromatic_content(self):
        r = _t([(73, 0, 1)])
        assert any("C/G 双面琴" in s for s in r.suggestions)

    def test_keyed_harp_lookup(self):
        r = _t([(62, 0, 1), (64, 1, 1)], harp_key_midi=62)
        assert r.tabs == ["1B", "1D"]
        assert r.note_names == ["D4", "E4"]
