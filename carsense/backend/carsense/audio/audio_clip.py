from __future__ import annotations

import array
import sys
import wave
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class AudioClip:
    """Mono audio samples in [-1, 1] with their sample rate.

    Used for both the reference clips and the user's recording, which the
    Session Controller has already converted to 16 kHz mono WAV.
    """

    samples: list[float]
    sample_rate: int
    id: str = ""
    sound_type: str | None = None
    meta: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.sample_rate <= 0:
            raise ValueError(f"bad sample rate: {self.sample_rate}")

    @property
    def duration(self) -> float:
        return len(self.samples) / self.sample_rate

    @classmethod
    def load(cls, path: str | Path, id: str = "", sound_type: str | None = None) -> AudioClip:
        """Read an 8- or 16-bit PCM WAV; stereo is mixed down to mono."""
        path = Path(path)
        try:
            with wave.open(str(path)) as w:
                rate, channels, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
                raw = w.readframes(w.getnframes())
        except (wave.Error, EOFError) as e:
            raise ValueError(f"{path.name}: not a PCM WAV file ({e})") from e
        if width == 2:
            data = array.array("h", raw)
            if sys.byteorder == "big":
                data.byteswap()
            scale = 32768.0
            values = data
        elif width == 1:
            values = [b - 128 for b in raw]
            scale = 128.0
        else:
            raise ValueError(f"{path.name}: only 8- and 16-bit WAV is supported")
        if channels > 1:
            n = len(values) // channels
            samples = [sum(values[i * channels:(i + 1) * channels]) / (channels * scale)
                       for i in range(n)]
        else:
            samples = [v / scale for v in values]
        return cls(samples, rate, id or path.stem, sound_type)
