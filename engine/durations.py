"""The single source of truth for jianpu note durations.

All durations are measured in **quarter-note units** ("beats"), matching
``engine.model.Note.duration`` and ``docs/v2/contracts.md``.

A *notated duration* is written in 简谱 with three independent marks::

    value = (1 / 2**underlines) * (2 - 2**-dots) + dashes

* ``underlines`` — 减时线 below the digit (0 = quarter or longer, 1 = eighth,
  2 = sixteenth, 3 = 32nd, 4 = 64th ...);
* ``dots`` — 附点/双附点 to the right of the digit (0..2);
* ``dashes`` — 增时线 after the digit, each one adds one quarter-note beat.

Integer values >= 1 beat are written with 增时线 only (``2`` -> ``1 -``,
``3`` -> ``1 - -``, ``4`` -> ``1 - - -``), which keeps 简谱 idiomatic and
matches :mod:`engine.numbertab`.  Dotted values below 1 beat (e.g. ``0.75`` =
dotted eighth) stay single symbols.  Values that are not representable by one
symbol (``2.5``, ``3.25``, ``0.5625`` ...) are split into a chain of standard
symbols which the IR joins with 延音线 (ties).

The module is deliberately dependency-free: ``engine.jianpu.ir``, the layout
and the renderer all read their duration shapes from here, so a note can never
be spelled two different ways in two layers.
"""
from __future__ import annotations

from dataclasses import dataclass

EPS = 1e-9
#: Smallest notated value we support (a 128th note).  Values finer than this are
#: snapped with a warning by the IR layer.
MIN_VALUE = 0.03125


@dataclass(frozen=True)
class DurationSymbol:
    """One notatable symbol in a (possibly tied) duration chain."""

    beats: float                 # sounding length in quarter-note units
    underlines: int = 0
    dashes: int = 0
    dots: int = 0
    tuplet: tuple[int, int] | None = None   # (actual, normal), e.g. (3, 2)

    @property
    def marks(self) -> tuple[int, int, int]:
        """``(underlines, dashes, dots)`` for text/SVG/PNG producers."""
        return (self.underlines, self.dashes, self.dots)

    @property
    def is_tuplet(self) -> bool:
        return self.tuplet is not None

    def nominal_value(self) -> float:
        """Value of the symbol without the tuplet ratio applied."""
        if self.tuplet:
            num, den = self.tuplet
            return self.beats * num / den
        return self.beats


@dataclass(frozen=True)
class StandardValue:
    """A single-symbol notated value from the standard duration table."""

    beats: float
    underlines: int
    dots: int


def _base_value(underlines: int, dots: int) -> float:
    base = 1.0 / (2 ** underlines)
    if dots:
        base *= 2.0 - 2.0 ** (-dots)
    return base


def value_of(underlines: int, dashes: int = 0, dots: int = 0) -> float:
    """Duration encoded by the three jianpu marks."""
    underlines = max(0, int(underlines))
    dashes = max(0, int(dashes))
    dots = max(0, int(dots))
    return _base_value(underlines, dots) + dashes


def _make_standard_table() -> tuple[StandardValue, ...]:
    table: list[StandardValue] = []
    # u=0 keeps only dotted quarter / double-dotted quarter (1.5 / 1.75);
    # integer values are spelled with dashes by :func:`decompose`.
    for u in range(0, 6):
        for dots in (0, 1, 2):
            if u == 0 and dots == 0:
                continue
            val = _base_value(u, dots)
            if val < MIN_VALUE - EPS:
                continue
            if u == 0 and val >= 2.0 - EPS:
                continue
            table.append(StandardValue(val, u, dots))
    # De-duplicate (0.5 dotted == 0.75 etc. are distinct; exact duplicates can
    # only appear across the excluded range).
    seen: set[float] = set()
    unique: list[StandardValue] = []
    for sv in sorted(table, key=lambda s: -s.beats):
        key = round(sv.beats, 9)
        if key in seen:
            continue
        seen.add(key)
        unique.append(sv)
    return tuple(unique)


#: Every single-symbol duration, largest first.  ``0.125`` (32nd), ``0.0625``
#: (64th) and ``0.03125`` (128th) are included, with their dotted and double
#: dotted variants.
STANDARD_VALUES: tuple[StandardValue, ...] = _make_standard_table()


def standard_beats() -> list[float]:
    """All single-symbol notated values (descending), for docs/tests."""
    return [sv.beats for sv in STANDARD_VALUES]


def _is_integer(x: float) -> bool:
    return abs(x - round(x)) < 1e-7


def _standard_match(beats: float) -> StandardValue | None:
    for sv in STANDARD_VALUES:
        if abs(sv.beats - beats) < 1e-7:
            return sv
    return None


def _symbol_from_standard(sv: StandardValue) -> DurationSymbol:
    return DurationSymbol(sv.beats, underlines=sv.underlines, dots=sv.dots)


def _decompose_plain(beats: float, out: list[DurationSymbol]) -> None:
    """Append the standard-symbol decomposition of ``beats`` to ``out``."""
    if beats <= EPS:
        return
    # 1) whole integer values -> one digit + 增时线 (1 -> no dash).
    if _is_integer(beats) and beats >= 1.0 - EPS:
        whole = int(round(beats))
        out.append(DurationSymbol(float(whole), underlines=0, dashes=whole - 1))
        return
    # 2) exactly one standard symbol (dotted quarter, dotted eighth, 64th...).
    match = _standard_match(beats)
    if match is not None:
        out.append(_symbol_from_standard(match))
        return
    # 3) a whole part plus a fractional tail, e.g. 2.5 -> 2 + 0.5.
    if beats > 1.0 + EPS:
        whole = int(beats)          # floor
        out.append(DurationSymbol(float(whole), underlines=0, dashes=whole - 1))
        _decompose_plain(beats - whole, out)
        return
    # 4) greedy binary decomposition of the fractional part.
    remaining = beats
    guard = 0
    while remaining > EPS and guard < 64:
        guard += 1
        picked: StandardValue | None = None
        for sv in STANDARD_VALUES:      # descending; largest fits
            if sv.beats <= remaining + 1e-7:
                picked = sv
                break
        if picked is None:
            # Finer than a 128th note: emit the smallest symbol so the caller
            # can detect the rounding through reverse() != input.
            picked = STANDARD_VALUES[-1]
            out.append(_symbol_from_standard(picked))
            return
        out.append(_symbol_from_standard(picked))
        remaining = round(remaining - picked.beats, 9)
        if remaining < EPS:
            return


def decompose(beats: float,
              *, tuplet: tuple[int, int] | None = None) -> list[DurationSymbol]:
    """Split ``beats`` into one or more standard 简谱 symbols.

    Integer beats become a single digit with 增时线; standard values stay one
    symbol; everything else becomes a chain (the IR marks ties).  When
    ``tuplet=(num, den)`` is given, the symbols are notated with the nominal
    value (``beats * num / den``) and carry the ratio, e.g.
    ``decompose(1/3, tuplet=(3, 2))`` -> one eighth-note symbol with the actual
    length ``1/3``.
    """
    beats = float(beats)
    if beats <= EPS:
        return []
    if tuplet is not None:
        num, den = int(tuplet[0]), int(tuplet[1])
        if num <= 0 or den <= 0:
            raise ValueError(f"invalid tuplet ratio {tuplet!r}")
        nominal = beats * num / den
        plain = decompose(nominal)
        symbols = [
            DurationSymbol(s.beats * den / num, s.underlines, s.dashes, s.dots,
                           (num, den))
            for s in plain
        ]
        # Make the actual total exact despite float noise.
        if symbols:
            total = sum(s.beats for s in symbols)
            if abs(total - beats) > 1e-12:
                last = symbols[-1]
                symbols[-1] = DurationSymbol(
                    last.beats + (beats - total), last.underlines,
                    last.dashes, last.dots, last.tuplet)
        return symbols
    out: list[DurationSymbol] = []
    _decompose_plain(beats, out)
    return out


def decompose_rest(beats: float) -> list[DurationSymbol]:
    """Split a rest into ``0`` symbols (no 增时线: rests are filled with 0s).

    A full 4/4 bar rest becomes four quarter rests — the P0 "fill with 0"
    behaviour from the slice spec; the ``| > 0 < |`` whole-bar sign is P1.
    """
    beats = float(beats)
    if beats <= EPS:
        return []
    out: list[DurationSymbol] = []
    remaining = beats
    guard = 0
    while remaining > EPS and guard < 512:
        guard += 1
        if _is_integer(remaining) and remaining >= 1.0 - EPS:
            # Emit quarter rests (never dashes for rests).
            out.append(DurationSymbol(1.0, underlines=0))
            remaining = round(remaining - 1.0, 9)
            continue
        match = _standard_match(remaining)
        if match is not None:
            out.append(_symbol_from_standard(match))
            remaining = 0.0
            break
        # largest standard < 1 that fits
        picked = None
        for sv in STANDARD_VALUES:
            if sv.beats >= 1.0:
                continue
            if sv.beats <= remaining + 1e-7:
                picked = sv
                break
        if picked is None:
            picked = StandardValue(MIN_VALUE, 4, 0)
        out.append(_symbol_from_standard(picked))
        remaining = round(remaining - picked.beats, 9)
        if remaining < 0 and abs(remaining) < 1e-7:
            remaining = 0.0
    return out


def reverse(symbols: list[DurationSymbol]) -> float:
    """Total sounding length of a symbol chain (quarter-note units)."""
    return float(sum(s.beats for s in symbols))


def is_standard(beats: float) -> bool:
    """True when ``beats`` is a single standard symbol (or an integer)."""
    beats = float(beats)
    if beats <= EPS:
        return False
    if _is_integer(beats) and beats >= 1.0 - EPS:
        return True
    return _standard_match(beats) is not None


def is_representable(beats: float, grid: float = MIN_VALUE) -> bool:
    """True when ``beats`` sits on a grid that the symbol table can express."""
    if beats <= EPS:
        return True
    units = float(beats) / grid
    return abs(units - round(units)) < 1e-6


def notate(beats: float) -> tuple[int, int, int]:
    """Legacy helper: ``(underlines, dashes, dots)`` of the first symbol.

    New code should use :func:`decompose` — complex values need more than one
    symbol.  This wrapper keeps the old ``engine.jianpu.notate`` API working.
    """
    symbols = decompose(beats)
    if not symbols:
        return (0, 0, 0)
    return symbols[0].marks


def parse_meter(meter: str) -> tuple[int, int]:
    """Parse ``"4/4"``; malformed meters fall back to 4/4 (like score.py)."""
    try:
        num, den = str(meter).split("/")
        n, d = int(num), int(den)
        if n <= 0 or d <= 0:
            raise ValueError
        return n, d
    except (ValueError, AttributeError):
        return 4, 4


def meter_beats(meter: str) -> float:
    """Meter length in quarter-note units (6/8 -> 3.0, 3/8 -> 1.5)."""
    num, den = parse_meter(meter)
    return float(num) * 4.0 / float(den)


def beat_groups(meter: str) -> list[float]:
    """Beat-group lengths used for beaming and intra-measure spacing.

    * 4/4 -> ``[1, 1, 1, 1]`` (one group per quarter);
    * 6/8, 9/8, 12/8 -> groups of three eighths (``1.5`` each);
    * 3/8 -> one whole-bar group (``1.5``);
    * 2/2 -> two half-note groups;
    * other x/8 -> groups of one eighth.
    """
    num, den = parse_meter(meter)
    total = float(num) * 4.0 / float(den)
    if den == 8:
        if num <= 3:
            group = total
        elif num % 3 == 0:
            group = 1.5
        else:
            group = 0.5
    elif den == 2:
        group = 2.0
    elif den == 4:
        group = 1.0
    elif den == 16:
        group = 0.25
    else:
        group = 1.0
    groups: list[float] = []
    remaining = total
    while remaining > 1e-9:
        g = min(group, remaining)
        groups.append(g)
        remaining = round(remaining - g, 9)
    return groups


def beat_group_index(meter: str, offset: float) -> int:
    """Index of the beat group containing ``offset`` beats into a measure."""
    groups = beat_groups(meter)
    cursor = 0.0
    for i, g in enumerate(groups):
        if offset < cursor + g - 1e-9:
            return i
        cursor += g
    return max(0, len(groups) - 1)


def offset_of_group(meter: str, index: int) -> float:
    groups = beat_groups(meter)
    return float(sum(groups[:max(0, min(index, len(groups)))]))
