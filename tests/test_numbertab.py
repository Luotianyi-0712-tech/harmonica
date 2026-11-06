"""Number-tab (数字谱) generation tests."""
from engine.model import Note
from engine.numbertab import number_tokens


def _notes(pairs):
    return [Note(midi=m, start=i, duration=d) for i, (m, d) in enumerate(pairs)]


class TestNumberTokens:
    def test_c_major_scale_mid_register(self):
        # C5-B5 in the middle register, degree 1 = C5
        tokens = number_tokens(_notes([(72, 1), (74, 1), (76, 1), (77, 1),
                                       (79, 1), (81, 1), (83, 1)]), tonic_pc=0)
        assert tokens == ["1", "2", "3", "4", "5", "6", "7"]

    def test_sharps(self):
        tokens = number_tokens(_notes([(73, 1), (75, 1), (78, 1), (80, 1), (82, 1)]),
                               tonic_pc=0)
        assert tokens == ["b2", "b3", "#4", "b6", "b7"]

    def test_low_and_high_octaves(self):
        # C4 -> (1), C6 -> 【1】
        tokens = number_tokens(_notes([(60, 1), (72, 1), (84, 1)]), tonic_pc=0)
        assert tokens == ["(1)", "1", "【1】"]

    def test_beyond_one_layer(self):
        tokens = number_tokens(_notes([(48, 1), (96, 1)]), tonic_pc=0)
        assert tokens == ["((1))", "【【1】】"]

    def test_ties_for_long_notes(self):
        tokens = number_tokens(_notes([(72, 1), (72, 2), (72, 3), (72, 0.5)]),
                               tonic_pc=0)
        assert tokens == ["1", "1～", "1～～", "1_"]

    def test_d_key_tonic(self):
        # D major: degree 1 = D5 (74); F#5 (78) is degree 3
        tokens = number_tokens(_notes([(74, 1), (78, 1)]), tonic_pc=2)
        assert tokens == ["1", "3"]
