from __future__ import annotations

import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

SAMPLE_RATE = 16000
MAX_SECONDS = 30
MIN_SECONDS = 0.5
FFMPEG_TIMEOUT = 30


class RecordingError(ValueError):
    """The upload could not be turned into a usable recording."""


class FFmpegMissing(RuntimeError):
    """ffmpeg is not installed, so recordings cannot be converted."""


def find_ffmpeg(name: str = "ffmpeg") -> str:
    path = shutil.which(name)
    if not path:
        raise FFmpegMissing("ffmpeg was not found on PATH")
    return path


def convert_to_wav(data: bytes, out_dir: Path, ffmpeg: str = "ffmpeg") -> Path:
    """Convert any audio ffmpeg can read to 16 kHz mono 16-bit WAV.

    Browsers record WebM/Opus or MP4/AAC, and uploads can be MP3, M4A or WAV, so
    everything goes through ffmpeg. Only the first MAX_SECONDS are kept.
    """
    if not data:
        raise RecordingError("the recording is empty")
    exe = find_ffmpeg(ffmpeg)
    src = out_dir / "upload.bin"
    dst = out_dir / "recording.wav"
    src.write_bytes(data)
    cmd = [exe, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
           "-vn", "-ac", "1", "-ar", str(SAMPLE_RATE), "-sample_fmt", "s16",
           "-t", str(MAX_SECONDS), str(dst)]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=FFMPEG_TIMEOUT)
    except subprocess.TimeoutExpired as e:
        raise RecordingError("converting the recording took too long") from e
    if result.returncode != 0 or not dst.exists():
        raise RecordingError("the file is not a recording ffmpeg can read")
    with wave.open(str(dst)) as w:
        seconds = w.getnframes() / w.getframerate()
    if seconds < MIN_SECONDS:
        raise RecordingError(f"the recording is too short ({seconds:.1f} s)")
    return dst


class RecordingConverter:
    """Owns a temp folder per upload and hands the WAV to a callback."""

    def __init__(self, ffmpeg: str = "ffmpeg") -> None:
        self.ffmpeg = ffmpeg

    def available(self) -> bool:
        return shutil.which(self.ffmpeg) is not None

    def with_wav(self, data: bytes, use):
        with tempfile.TemporaryDirectory(prefix="carsense_") as tmp:
            return use(convert_to_wav(data, Path(tmp), self.ffmpeg))
