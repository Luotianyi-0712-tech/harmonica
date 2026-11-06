"""Audio decoding for the L1 audio→score path (M8a).

Contract (``docs/v2/slices/M8.md`` §4.1, ``contracts.md`` §8):

* output is mono ``float32`` at 22.05 kHz, ready for basic-pitch / pyin;
* accepted containers: wav / flac / ogg / mp3 / m4a (whatever the decoder has);
* limits: 8–60 s and 10 MiB;
* failures raise :class:`AudioError` with the v2 error codes
  (``ERR_AUDIO_FORMAT`` 415, ``ERR_AUDIO_DECODE`` 422, ``ERR_TOO_LARGE`` 413,
  ``ERR_VALIDATION`` 400).

Decoders are tried in order — PyAV (wheels bundle FFmpeg, so no system ffmpeg),
then ``soundfile`` (wav/flac/ogg/mp3), then the stdlib ``wave`` reader for plain
PCM WAV.  Keeping the stdlib path means a bare venv can still run the WAV tests.
"""
from __future__ import annotations

import io
import math
import wave
from dataclasses import dataclass, field

import numpy as np

SAMPLE_RATE = 22050
MIN_SECONDS = 8.0
MAX_SECONDS = 60.0
MAX_BYTES = 10 * 1024 * 1024

SUPPORTED_EXTS = frozenset({
    ".wav", ".wave", ".flac", ".ogg", ".oga", ".opus",
    ".mp3", ".m4a", ".mp4", ".aac",
})

# formats that only PyAV (or another FFmpeg binding) can decode here
PYAV_ONLY_EXTS = frozenset({".m4a", ".mp4", ".aac"})


class AudioError(Exception):
    """Engine-level audio failure carrying an HTTP status for the API layer."""

    def __init__(self, code: str, message: str, *, status: int = 422,
                 detail: str = "", retryable: bool = False, stage: str = "audio"):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.detail = detail
        self.retryable = retryable
        self.stage = stage


@dataclass
class DecodedAudio:
    """Decoded mono PCM plus everything the pipeline needs to know about it."""

    samples: np.ndarray                 # float32, mono, -1..1
    sample_rate: int = SAMPLE_RATE
    duration: float = 0.0               # seconds actually decoded
    original_duration: float = 0.0      # seconds in the source (may be > duration)
    truncated: bool = False
    decoder: str = ""
    channels: int = 1
    warnings: list[str] = field(default_factory=list)

    @property
    def n_samples(self) -> int:
        return int(self.samples.shape[0])

    @property
    def rms(self) -> float:
        if self.samples.size == 0:
            return 0.0
        return float(np.sqrt(np.mean(np.square(self.samples, dtype=np.float64))))


def _ext_of(filename: str) -> str:
    name = (filename or "").strip().lower()
    if "." not in name:
        return ""
    return "." + name.rsplit(".", 1)[-1]


def _looks_like_audio(data: bytes) -> bool:
    head = data[:16]
    if not head:
        return False
    if head[:4] in (b"RIFF", b"fLaC", b"OggS", b"FORM"):
        return True
    if head[:3] == b"ID3":
        return True
    if head[:4] == b"ftyp" or head[4:8] == b"ftyp":
        return True
    if head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2", b"\xff\xf1"):
        return True
    if data[4:8] in (b"ftyp", b"moov", b"free", b"mdat"):
        return True
    return False


def _to_float(x: np.ndarray) -> np.ndarray:
    """Normalise an integer/float PCM block to float32 in -1..1."""
    if x.dtype == np.int16:
        return (x.astype(np.float32) / 32768.0)
    if x.dtype == np.int32:
        return (x.astype(np.float64) / 2147483648.0).astype(np.float32)
    if x.dtype == np.uint8:
        return (x.astype(np.float32) - 128.0) / 128.0
    return np.asarray(x, dtype=np.float32)


def _downmix(x: np.ndarray, channels: int | None = None) -> np.ndarray:
    """Downmix ``(samples, channels)`` / planar frames to mono.

    PyAV needs its own branch (:func:`_frame_to_mono`) because a *packed* stereo
    frame arrives as ``(1, samples * channels)`` — indistinguishable from mono
    by shape alone, which used to double the duration of FLAC input.
    """
    x = np.asarray(x)
    if x.ndim == 1:
        return x
    if x.ndim == 2:
        if channels and x.shape[1] == channels and x.shape[0] != channels:
            return x.mean(axis=1)          # (samples, channels)
        if x.shape[0] <= 8 and x.shape[1] > x.shape[0]:
            return x.mean(axis=0)          # planar (channels, samples)
        return x.mean(axis=1)
    return x.reshape(-1)


def _frame_to_mono(frame) -> np.ndarray:
    """One PyAV audio frame → mono float32, honouring planar/packed layouts."""
    arr = _to_float(np.asarray(frame.to_ndarray()))
    channels = int(getattr(frame.layout, "nb_channels", 1) or 1)
    if getattr(frame.format, "is_planar", False):
        if arr.ndim == 2:
            return arr.mean(axis=0)
        return arr.reshape(-1)
    if channels > 1 and arr.ndim == 2:
        return arr.reshape(-1, channels).mean(axis=1)
    return arr.reshape(-1)


def _resample(y: np.ndarray, sr_in: int, sr_out: int = SAMPLE_RATE) -> np.ndarray:
    """Band-limited resample (polyphase); falls back to linear interpolation."""
    if sr_in == sr_out or y.size == 0:
        return np.asarray(y, dtype=np.float32)
    try:
        from scipy.signal import resample_poly

        g = math.gcd(int(sr_in), int(sr_out))
        return resample_poly(y, sr_out // g, sr_in // g).astype(np.float32)
    except Exception:  # pragma: no cover - scipy is a hard dep of librosa
        n_out = int(round(y.size * sr_out / sr_in))
        if n_out <= 0:
            return np.zeros(0, dtype=np.float32)
        x_old = np.linspace(0.0, 1.0, num=y.size, endpoint=False)
        x_new = np.linspace(0.0, 1.0, num=n_out, endpoint=False)
        return np.interp(x_new, x_old, y).astype(np.float32)


# --------------------------------------------------------------------------
# decoders
# --------------------------------------------------------------------------

def _decode_pyav(data: bytes, max_seconds: float) -> tuple[np.ndarray, int, float, int]:
    import av  # noqa: F401  (import error is handled by the caller)

    container = av.open(io.BytesIO(data))
    try:
        streams = list(container.streams.audio)
        if not streams:
            raise AudioError("ERR_AUDIO_DECODE", "文件里没有音频轨",
                             detail="container has no audio stream")
        stream = streams[0]
        sr = int(stream.codec_context.sample_rate or SAMPLE_RATE)
        channels = int(getattr(stream.codec_context.layout, "nb_channels", 1) or 1)
        cap = int(max_seconds * sr) + 1
        chunks: list[np.ndarray] = []
        got = 0
        for frame in container.decode(stream):
            arr = _frame_to_mono(frame)
            chunks.append(arr)
            got += arr.shape[0]
            if got >= cap:
                break
        if not chunks:
            raise AudioError("ERR_AUDIO_DECODE", "音频解码后为空",
                             detail="no decoded frames")
        y = np.concatenate(chunks)[:cap]
        total = y.shape[0] / float(sr)
        orig = total
        try:
            if stream.duration and stream.time_base:
                orig = max(orig, float(stream.duration * stream.time_base))
        except Exception:
            pass
        return y, sr, orig, channels
    finally:
        container.close()


def _decode_soundfile(data: bytes,
                      max_seconds: float = MAX_SECONDS) -> tuple[np.ndarray, int, float, int]:
    import soundfile as sf

    with sf.SoundFile(io.BytesIO(data)) as fh:
        sr = int(fh.samplerate)
        channels = int(fh.channels)
        cap = int(max_seconds * sr) + 1
        block = fh.read(frames=cap, dtype="float32", always_2d=True)
        total = int(fh.frames or block.shape[0])
    y = _downmix(np.asarray(block, dtype=np.float32), channels)
    orig = max(total / float(sr or SAMPLE_RATE), y.shape[0] / float(sr or SAMPLE_RATE))
    return y, sr, orig, channels


def _decode_wave(data: bytes,
                 max_seconds: float = MAX_SECONDS) -> tuple[np.ndarray, int, float, int]:
    with wave.open(io.BytesIO(data), "rb") as wf:
        channels = wf.getnchannels()
        width = wf.getsampwidth()
        sr = wf.getframerate()
        total = wf.getnframes()
        cap = int(max_seconds * sr) + 1
        raw = wf.readframes(min(total, cap))
    if width == 2:
        arr = np.frombuffer(raw, dtype="<i2")
    elif width == 1:
        arr = (np.frombuffer(raw, dtype=np.uint8).astype(np.int16) - 128) << 8
    elif width == 4:
        arr = (np.frombuffer(raw, dtype="<i4") >> 16).astype(np.int16)
    else:
        raise AudioError("ERR_AUDIO_FORMAT", f"不支持的 WAV 位深：{width * 8} bit",
                         status=415, detail=f"sample width {width}")
    y = _to_float(arr.astype(np.int16))
    if channels > 1:
        y = y.reshape(-1, channels).mean(axis=1)
    orig = max(total / float(sr or SAMPLE_RATE), y.shape[0] / float(sr or SAMPLE_RATE))
    return y, int(sr), orig, channels


# --------------------------------------------------------------------------
# public API
# --------------------------------------------------------------------------

def decode_bytes(data: bytes, *, filename: str = "",
                 max_seconds: float = MAX_SECONDS,
                 max_bytes: int = MAX_BYTES,
                 min_seconds: float = MIN_SECONDS) -> DecodedAudio:
    """Decode ``data`` into 22.05 kHz mono float32, enforcing the L1 limits."""
    if not data:
        raise AudioError("ERR_AUDIO_FORMAT", "音频文件为空", status=415,
                         detail="empty payload")
    if len(data) > max_bytes:
        raise AudioError(
            "ERR_TOO_LARGE",
            f"音频文件过大（{len(data) / 1048576:.1f} MB），上限 {max_bytes // 1048576} MB",
            status=413, detail=f"bytes={len(data)} limit={max_bytes}")

    ext = _ext_of(filename)
    if ext and ext not in SUPPORTED_EXTS:
        raise AudioError("ERR_AUDIO_FORMAT", f"不支持的音频格式：{ext}",
                         status=415, detail=f"ext={ext}")
    if not _looks_like_audio(data):
        raise AudioError("ERR_AUDIO_FORMAT", "无法识别为音频文件",
                         status=415, detail="magic bytes do not match any known audio container")

    y = None
    sr = SAMPLE_RATE
    orig = 0.0
    channels = 1
    decoder = ""
    errors: list[str] = []

    for name, fn in (("pyav", lambda: _decode_pyav(data, max_seconds)),
                     ("soundfile", lambda: _decode_soundfile(data, max_seconds)),
                     ("wave", lambda: _decode_wave(data, max_seconds))):
        try:
            y, sr, orig, channels = fn()  # type: ignore[operator]
        except AudioError as exc:
            if exc.code == "ERR_AUDIO_DECODE" and name == "pyav":
                errors.append(f"{name}: {exc.detail or exc.message}")
                continue
            errors.append(f"{name}: {exc.message}")
            continue
        except ModuleNotFoundError as exc:      # decoder not installed
            errors.append(f"{name}: not installed ({exc.name})")
            continue
        except Exception as exc:                # container mismatch → next one
            errors.append(f"{name}: {type(exc).__name__}: {exc}")
            continue
        decoder = name
        break

    if y is None or y.size == 0:
        if ext in PYAV_ONLY_EXTS:
            raise AudioError(
                "ERR_AUDIO_FORMAT",
                f"{ext} 需要 PyAV 解码器（pip install av）；请换 wav/mp3 或安装 av",
                status=415, detail="; ".join(errors)[:400])
        raise AudioError("ERR_AUDIO_FORMAT", "音频解码失败，文件可能已损坏",
                         status=415, detail="; ".join(errors)[:400])

    y = _downmix(np.asarray(y, dtype=np.float32))
    # bound work before resampling: cap at native rate, then resample
    cap = int(max_seconds * sr) + 1
    if y.shape[0] > cap:
        y = y[:cap]
    y = _resample(y, int(sr), SAMPLE_RATE)
    y = np.ascontiguousarray(y, dtype=np.float32)
    np.clip(y, -1.0, 1.0, out=y)

    duration = y.shape[0] / float(SAMPLE_RATE)
    truncated = orig > max_seconds + 0.5 or (duration >= max_seconds - 1e-6)
    warnings: list[str] = []
    if truncated:
        warnings.append(
            f"音频超过 {int(max_seconds)} 秒，已截取前 {int(max_seconds)} 秒")
    if duration < min_seconds:
        raise AudioError(
            "ERR_VALIDATION",
            f"音频太短（{duration:.1f} 秒），请提供 {int(min_seconds)}–{int(max_seconds)} 秒的片段",
            status=400, detail=f"duration={duration:.2f}s min={min_seconds}s")
    if duration > max_seconds + 1e-6:
        y = y[: int(max_seconds * SAMPLE_RATE)]
        duration = y.shape[0] / float(SAMPLE_RATE)

    return DecodedAudio(samples=y, sample_rate=SAMPLE_RATE, duration=duration,
                        original_duration=max(orig, duration),
                        truncated=truncated, decoder=decoder,
                        channels=int(channels), warnings=warnings)
