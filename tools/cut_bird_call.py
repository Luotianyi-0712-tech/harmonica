"""Cut a short bird-call recording into reusable, documented samples.

The command analyses RMS energy to propose boundaries, while accepting explicit
boundaries for the final, reproducible cut. It intentionally does not pitch
shift the source: preserving the rise/fall contour is the first validation step.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np


@dataclass(frozen=True)
class Clip:
    samples: np.ndarray
    sample_rate: int
    channels: int = 1
    sample_width: int = 2


@dataclass(frozen=True)
class Segment:
    name: str
    start: float
    end: float

    @property
    def duration(self) -> float:
        return self.end - self.start


def read_wav(path: Path, max_seconds: float | None = None) -> Clip:
    """Read PCM WAV data as mono float32 samples."""
    with wave.open(str(path), "rb") as source:
        channels = source.getnchannels()
        sample_width = source.getsampwidth()
        sample_rate = source.getframerate()
        frame_count = source.getnframes()
        if sample_width != 2:
            raise ValueError(f"Only 16-bit PCM WAV is supported, got {sample_width * 8}-bit")
        if max_seconds is not None:
            frame_count = min(frame_count, round(max_seconds * sample_rate))
        raw = source.readframes(frame_count)

    samples = np.frombuffer(raw, dtype="<i2").reshape(-1, channels).astype(np.float32)
    mono = samples.mean(axis=1) / 32768.0
    return Clip(mono, sample_rate, channels, sample_width)


def frame_rms(samples: np.ndarray, sample_rate: int, frame_ms: float = 20.0) -> np.ndarray:
    frame_size = max(1, round(sample_rate * frame_ms / 1000))
    frame_count = len(samples) // frame_size
    padded_size = math.ceil(len(samples) / frame_size) * frame_size
    padded = np.pad(samples, (0, padded_size - len(samples)))
    frames = padded.reshape(-1, frame_size)
    return np.sqrt(np.mean(frames * frames, axis=1))


def active_regions(
    clip: Clip,
    threshold_ratio: float = 0.08,
    frame_ms: float = 20.0,
    padding_ms: float = 20.0,
) -> list[tuple[float, float]]:
    """Return energy-active regions, including a small natural attack/tail pad."""
    rms = frame_rms(clip.samples, clip.sample_rate, frame_ms)
    if not len(rms) or float(rms.max()) == 0:
        return []
    active = rms >= float(rms.max()) * threshold_ratio
    regions: list[tuple[int, int]] = []
    start: int | None = None
    for index, is_active in enumerate(active):
        if is_active and start is None:
            start = index
        elif not is_active and start is not None:
            regions.append((start, index))
            start = None
    if start is not None:
        regions.append((start, len(active)))

    padding = padding_ms / 1000
    frame_seconds = frame_ms / 1000
    return [
        (
            max(0.0, start * frame_seconds - padding),
            min(len(clip.samples) / clip.sample_rate, end * frame_seconds + padding),
        )
        for start, end in regions
    ]


def parse_segments(value: str, names: Iterable[str] = ("rise", "flat", "fall")) -> list[Segment]:
    labels = list(names)
    parts = [part.strip() for part in value.split(",") if part.strip()]
    if len(parts) != len(labels):
        raise ValueError(f"Expected {len(labels)} segments, got {len(parts)}")
    segments: list[Segment] = []
    for name, part in zip(labels, parts):
        try:
            start_text, end_text = part.split(":", 1)
            start, end = float(start_text), float(end_text)
        except ValueError as error:
            raise ValueError(f"Invalid segment {part!r}; use start:end seconds") from error
        if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end):
            raise ValueError(f"Invalid segment bounds: {part!r}")
        segments.append(Segment(name, start, end))
    return segments


def validate_segments(segments: list[Segment], duration: float) -> None:
    previous_end = 0.0
    for segment in segments:
        if segment.end > duration:
            raise ValueError(f"{segment.name} ends at {segment.end:.3f}s beyond source duration {duration:.3f}s")
        if segment.start < previous_end:
            raise ValueError("Segments overlap or are out of order")
        if segment.duration < 0.02:
            raise ValueError(f"{segment.name} is too short ({segment.duration:.3f}s)")
        previous_end = segment.end


def write_wav(path: Path, samples: np.ndarray, sample_rate: int) -> None:
    pcm = np.clip(np.round(samples * 32767), -32768, 32767).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as target:
        target.setnchannels(1)
        target.setsampwidth(2)
        target.setframerate(sample_rate)
        target.writeframes(pcm.tobytes())


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def cut_segments(source: Path, output_dir: Path, segments: list[Segment], analysis_seconds: float) -> dict:
    if not math.isfinite(analysis_seconds) or analysis_seconds <= 0:
        raise ValueError("analysis_seconds must be a finite positive number")
    clip = read_wav(source, analysis_seconds)
    if clip.sample_rate != 44100:
        raise ValueError(f"Expected a 44.1 kHz source, got {clip.sample_rate} Hz")
    duration = len(clip.samples) / clip.sample_rate
    validate_segments(segments, duration)
    files = []
    for segment in segments:
        start = round(segment.start * clip.sample_rate)
        end = round(segment.end * clip.sample_rate)
        filename = f"pigeon_{segment.name}.wav"
        write_wav(output_dir / filename, clip.samples[start:end], clip.sample_rate)
        files.append({
            "name": segment.name,
            "filename": filename,
            "start_seconds": segment.start,
            "end_seconds": segment.end,
            "start_frame": start,
            "end_frame": end,
            "duration_seconds": round(segment.duration, 6),
            "sample_rate": clip.sample_rate,
            "channels": 1,
            "sample_width_bytes": 2,
            "pitch_mode": "natural_contour",
        })
        files[-1]["sha256"] = sha256_file(output_dir / filename)
    manifest = {
        "tool_version": "1.0.0",
        "source": str(source),
        "source_sha256": sha256_file(source),
        "analysis_seconds": analysis_seconds,
        "analysis_frame_count": len(clip.samples),
        "source_format": {
            "sample_rate": clip.sample_rate,
            "channels": clip.channels,
            "sample_width_bytes": clip.sample_width,
        },
        "analysis": {
            "frame_ms": 20.0,
            "threshold_ratio": 0.08,
            "padding_ms": 20.0,
        },
        "method": "energy-guided explicit boundaries; no pitch shift",
        "samples": files,
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("audio/pigeon"))
    parser.add_argument("--analysis-seconds", type=float, default=1.0)
    parser.add_argument(
        "--segments",
        help="Three comma-separated start:end ranges in seconds, e.g. 0.05:0.17,0.17:0.35,0.43:1.0",
    )
    parser.add_argument("--show-candidates", action="store_true")
    args = parser.parse_args()

    if not math.isfinite(args.analysis_seconds) or args.analysis_seconds <= 0:
        raise SystemExit("--analysis-seconds must be a finite positive number")
    clip = read_wav(args.source, args.analysis_seconds)
    if clip.sample_rate != 44100:
        raise SystemExit(f"Expected a 44.1 kHz source, got {clip.sample_rate} Hz")
    candidates = active_regions(clip)
    if args.show_candidates:
        print(json.dumps({"active_regions": candidates}, ensure_ascii=False, indent=2))
    if not args.segments:
        raise SystemExit("Provide --segments after reviewing the energy candidates")
    manifest = cut_segments(args.source, args.output_dir, parse_segments(args.segments), args.analysis_seconds)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
