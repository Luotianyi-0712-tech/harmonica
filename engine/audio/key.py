"""Key detection for audio scores (M8c).

Audio never carries a key signature, so the audio path must guess.  We try
music21's Krumhansl-Schmuckler analysis first (it is what musicians expect from
"auto key"), fall back to the engine's own pure-Python KS implementation when
music21 is unavailable, and cross-check the two when both run.

Honesty rules (``contracts.md`` §9, ADR 0003):

* a short/low-confidence clip is **not** promoted to a key — the score keeps
  C major and a warning tells the user to override it;
* when music21 and the histogram disagree we keep music21 but say so;
* ``fifths`` follows the MusicXML convention, so a minor key returns the
  *relative major* signature (A minor → 0) with ``mode="minor"``.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..keys import FIFTHS_TO_PC, PC_TO_FIFTHS, detect_key as _ks_detect
from ..model import Note, Score

M21_MIN_NOTES = 8
M21_MIN_SPAN_BEATS = 4.0
DEFAULT_CONFIDENCE = 0.45

_PC_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


@dataclass
class KeyGuess:
    fifths: int = 0
    mode: str = "major"
    confidence: float = 0.0
    source: str = "default"        # music21|histogram|default
    warnings: list[str] = field(default_factory=list)
    alternative: str = ""

    @property
    def tonic_pc(self) -> int:
        """Actual tonic (minor keys store the *relative major* signature)."""
        pc = FIFTHS_TO_PC[self.fifths % 12]
        return (pc - 3) % 12 if self.mode == "minor" else pc

    @property
    def label(self) -> str:
        name = _PC_NAMES[self.tonic_pc % 12]
        return f"{name} {'minor' if self.mode == 'minor' else 'major'}"


def _music21_key(notes: list[Note]) -> tuple[int, str, float] | None:
    try:
        from music21 import note as m21note
        from music21 import stream as m21stream
    except Exception:
        return None
    try:
        s = m21stream.Stream()
        for n in notes:
            if getattr(n, "is_rest", False):
                continue
            s.append(m21note.Note(midi=int(n.midi),
                                  quarterLength=max(0.25, float(n.duration or 0.25))))
        if len(s.notes) == 0:
            return None
        k = s.analyze("key")
        fifths = int(k.sharps)
        mode = "minor" if k.mode == "minor" else "major"
        try:
            conf = float(k.tonalCertainty())
        except Exception:
            conf = 0.5
        return fifths, mode, max(0.0, min(1.0, conf))
    except Exception:
        return None


def _histogram_key(notes: list[Note]):
    """Engine's pure-Python Krumhansl-Schmuckler (no music21 needed)."""
    try:
        return _ks_detect(notes)
    except Exception:
        return None


def detect(notes: list[Note]) -> KeyGuess:
    """Best-effort key for a note stream (no side effects)."""
    pitched = [n for n in notes if not getattr(n, "is_rest", False)]
    if not pitched:
        return KeyGuess(warnings=["没有可用于调性判断的音符，默认 C 调"])

    span = max(n.start + n.duration for n in pitched) - min(n.start for n in pitched)
    short_clip = len(pitched) < M21_MIN_NOTES or span < M21_MIN_SPAN_BEATS

    m21 = _music21_key(pitched)
    hist = _histogram_key(pitched)
    warnings: list[str] = []

    if m21 is not None:
        fifths, mode, conf = m21
        source = "music21"
        if hist is not None:
            m21_tonic = KeyGuess(fifths, mode).tonic_pc
            if m21_tonic == hist.tonic_pc and hist.mode != mode:
                # C major scale vs C minor: same tonic, KS is ambiguous. Real
                # music is mostly major and the relative-minor profile fits a
                # major scale too, so prefer major and say so.
                fifths = PC_TO_FIFTHS[m21_tonic]
                mode = "major"
                warnings.append("同名大/小调存在歧义，已按大调处理，可在界面改调")
            elif (hist.fifths % 12) == (fifths % 12) and hist.mode != mode:
                # relative major/minor share a signature → same jianpu tonic and
                # same tabs; label the brighter one and keep the signature.
                mode = "major"
                warnings.append("关系大/小调存在歧义，已按大调记谱（调号相同，指法不变）")
            elif hist.mode != mode or hist.tonic_pc != m21_tonic:
                alt = hist.label if hasattr(hist, "label") else KeyGuess(hist.fifths, hist.mode).label
                warnings.append(
                    f"调性判断不一致：music21 认为 {KeyGuess(fifths, mode).label}，"
                    f"直方图为 {alt}，已采用 music21，请核对")
        if short_clip:
            warnings.append(
                "片段较短（少于 8 个音或不足 4 拍），调性未确定，已默认 C 调；可在界面改调")
            return KeyGuess(0, "major", conf, "default", warnings,
                            alternative=KeyGuess(fifths, mode).label)
        threshold = DEFAULT_CONFIDENCE
        if conf < threshold:
            warnings.append(
                f"调性检测置信度低（{conf:.2f}），已默认 C 调；可在界面覆盖")
            return KeyGuess(0, "major", conf, "default", warnings)
        if short_clip:
            warnings.append("片段较短，调性仅供参考，可在界面覆盖")
        return KeyGuess(fifths, mode, conf, source, warnings)

    if hist is not None:
        if short_clip:
            warnings.append(
                "片段较短（少于 8 个音或不足 4 拍），调性未确定，已默认 C 调；可在界面改调")
            return KeyGuess(0, "major", hist.confidence, "default", warnings,
                            alternative=KeyGuess(hist.fifths, hist.mode).label)
        threshold = DEFAULT_CONFIDENCE
        if hist.confidence >= threshold:
            return KeyGuess(hist.fifths, hist.mode, hist.confidence, "histogram",
                            warnings + (["片段较短，调性仅供参考"] if short_clip else []))
        warnings.append(f"调性检测置信度低（{hist.confidence:.2f}），已默认 C 调；可在界面覆盖")
        return KeyGuess(0, "major", hist.confidence, "default", warnings)

    warnings.append("调性检测组件不可用，已默认 C 调")
    return KeyGuess(0, "major", 0.0, "default", warnings)


def apply_to_score(score: Score, *, min_confidence: float = DEFAULT_CONFIDENCE) -> KeyGuess:
    """Detect and apply a key to ``score`` when it is confident enough."""
    guess = detect(score.all_notes())
    score.warnings.extend(guess.warnings)
    if guess.source != "default" and guess.confidence >= min_confidence:
        score.fifths = guess.fifths
        score.mode = guess.mode
        score.key_explicit = True
    else:
        score.fifths = 0
        score.mode = "major"
        score.key_explicit = False
    return guess
