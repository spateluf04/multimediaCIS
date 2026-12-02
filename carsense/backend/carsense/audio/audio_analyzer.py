from __future__ import annotations

import cmath
import math
from dataclasses import asdict, dataclass

from carsense.audio.audio_clip import AudioClip

SILENCE_DB = -60.0
# Octave bands in Hz: 31-125, 125-250, 250-500, 500-1k, 1-2k, 2-4k, 4-8k
BANDS = ((31, 125), (125, 250), (250, 500), (500, 1000), (1000, 2000), (2000, 4000),
         (4000, 8000))


@dataclass(frozen=True)
class AudioFeatures:
    """What the matcher compares. All values are plain floats."""

    dominant_pitch: float      # Hz, strongest frequency in the long-term spectrum
    loudness: float            # dBFS, average frame loudness
    loudness_range: float      # dB, spread between loud and quiet frames
    repetition_rate: float     # Hz, how often the sound repeats (knocks, ticks, clicks)
    periodicity: float         # 0-1, how regular that repetition is
    spectral_centroid: float   # Hz, the "brightness" of the sound
    spectral_flatness: float   # 0-1, near 1 for hiss-like noise, near 0 for tones
    zero_crossing_rate: float  # crossings per second
    band_energy: tuple[float, ...] = ()  # share of energy in each octave band, 0-1

    def to_dict(self) -> dict[str, float]:
        d = {k: round(v, 4) for k, v in asdict(self).items() if k != "band_energy"}
        d["band_energy"] = [round(b, 4) for b in self.band_energy]
        return d


def _fft(x: list[complex]) -> list[complex]:
    """Iterative radix-2 FFT; len(x) must be a power of two."""
    n = len(x)
    a = list(x)
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j |= bit
        if i < j:
            a[i], a[j] = a[j], a[i]
    size = 2
    while size <= n:
        half = size // 2
        step = cmath.exp(-2j * math.pi / size)
        twiddles = [step ** k for k in range(half)]
        for start in range(0, n, size):
            for k in range(half):
                u = a[start + k]
                v = a[start + k + half] * twiddles[k]
                a[start + k] = u + v
                a[start + k + half] = u - v
        size *= 2
    return a


def _db(power: float) -> float:
    return 10 * math.log10(power) if power > 1e-12 else -120.0


def _percentile(values: list[float], q: float) -> float:
    s = sorted(values)
    if not s:
        return 0.0
    pos = (len(s) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


class AudioAnalyzer:
    """Extracts dominant pitch, loudness and repetition rate (plus a few spectral
    shape features) from an AudioClip, using only the standard library."""

    FRAME = 1024          # 64 ms at 16 kHz
    HOP = 512
    ENV_HOP = 160         # 10 ms envelope steps for the repetition rate
    MIN_PITCH = 40.0
    MAX_PITCH = 5000.0
    MIN_RATE = 0.5        # repetitions per second
    MAX_RATE = 20.0
    MAX_SECONDS = 10.0
    ONSET_DB = 1.0        # smallest loudness rise counted as an onset
    PEAK_SHARE = 0.8    # longer recordings are analyzed on their first 10 s

    def __init__(self) -> None:
        self._window = [0.5 - 0.5 * math.cos(2 * math.pi * i / (self.FRAME - 1))
                        for i in range(self.FRAME)]

    def analyze(self, clip: AudioClip) -> AudioFeatures:
        rate = clip.sample_rate
        x = clip.samples[: int(self.MAX_SECONDS * rate)]
        if len(x) < self.FRAME:
            raise ValueError(f"{clip.id or 'clip'}: too short to analyze "
                             f"({len(x) / rate:.2f} s)")

        spectrum, centroids, flatness, frame_db = self._spectral(x, rate)
        bin_hz = rate / self.FRAME
        lo = max(1, int(self.MIN_PITCH / bin_hz))
        hi = min(len(spectrum) - 2, int(self.MAX_PITCH / bin_hz))
        peak = max(range(lo, hi + 1), key=lambda k: spectrum[k])
        pitch = min(max(self._interpolate(spectrum, peak) * bin_hz, self.MIN_PITCH), self.MAX_PITCH)

        loud = [d for d in frame_db if d > SILENCE_DB] or [SILENCE_DB]
        repetition_rate, periodicity = self._repetition(x, rate)
        crossings = sum(1 for a, b in zip(x, x[1:]) if (a < 0) != (b < 0))

        return AudioFeatures(
            dominant_pitch=pitch,
            loudness=sum(loud) / len(loud),
            loudness_range=_percentile(loud, 0.9) - _percentile(loud, 0.1),
            repetition_rate=repetition_rate,
            periodicity=periodicity,
            spectral_centroid=sum(centroids) / len(centroids) if centroids else 0.0,
            spectral_flatness=sum(flatness) / len(flatness) if flatness else 0.0,
            zero_crossing_rate=crossings / (len(x) / rate),
            band_energy=self._bands(spectrum, bin_hz),
        )

    @staticmethod
    def _bands(spectrum: list[float], bin_hz: float) -> tuple[float, ...]:
        energy = [sum(p for k, p in enumerate(spectrum) if lo <= k * bin_hz < hi)
                  for lo, hi in BANDS]
        total = sum(energy) or 1.0
        return tuple(e / total for e in energy)

    def _spectral(self, x: list[float], rate: int):
        n_bins = self.FRAME // 2 + 1
        total = [0.0] * n_bins
        centroids, flatness, frame_db = [], [], []
        freqs = [k * rate / self.FRAME for k in range(n_bins)]
        for start in range(0, len(x) - self.FRAME + 1, self.HOP):
            frame = x[start:start + self.FRAME]
            frame_db.append(_db(sum(v * v for v in frame) / self.FRAME))
            spec = _fft([complex(v * w) for v, w in zip(frame, self._window)])
            power = [abs(c) ** 2 for c in spec[:n_bins]]
            energy = sum(power)
            if energy <= 1e-9:
                continue
            for k in range(n_bins):
                total[k] += power[k]
            centroids.append(sum(f * p for f, p in zip(freqs, power)) / energy)
            usable = power[1:]
            log_mean = sum(math.log(p + 1e-12) for p in usable) / len(usable)
            flatness.append(math.exp(log_mean) / (sum(usable) / len(usable) + 1e-12))
        return total, centroids, flatness, frame_db

    @staticmethod
    def _interpolate(spectrum: list[float], k: int) -> float:
        """Parabolic interpolation of a spectral peak, in bins."""
        a, b, c = (math.log(spectrum[i] + 1e-12) for i in (k - 1, k, k + 1))
        denom = a - 2 * b + c
        return k + (0.5 * (a - c) / denom if denom else 0.0)

    def _repetition(self, x: list[float], rate: int) -> tuple[float, float]:
        """Dominant repetition rate from the autocorrelation of the onset envelope."""
        hop = self.ENV_HOP
        env = []
        for start in range(0, len(x) - 2 * hop + 1, hop):
            seg = x[start:start + 2 * hop]
            env.append(_db(sum(v * v for v in seg) / len(seg)))
        # Rises of less than ONSET_DB are ripple, not a new knock or tick.
        if not env:
            return 0.0, 0.0
        floor = max(env) - 60.0
        env = [max(v, floor) for v in env]
        raw = [max(0.0, b - a - self.ONSET_DB) for a, b in zip(env, env[1:])]
        # Light smoothing so a period that falls between two envelope steps
        # still lines up with itself.
        onset = [(raw[max(i - 1, 0)] + 2 * raw[i] + raw[min(i + 1, len(raw) - 1)]) / 4
                 for i in range(len(raw))]
        if len(onset) < 4 or max(onset) <= 0.0:
            return 0.0, 0.0
        mean = sum(onset) / len(onset)
        o = [v - mean for v in onset]
        r0 = sum(v * v for v in o)
        if r0 <= 1e-9:
            return 0.0, 0.0
        env_rate = rate / hop
        min_lag = max(1, int(env_rate / self.MAX_RATE))
        max_lag = min(len(o) // 2, int(env_rate / self.MIN_RATE))
        if max_lag <= min_lag:
            return 0.0, 0.0
        r = {lag: sum(o[i] * o[i + lag] for i in range(len(o) - lag)) / r0
             for lag in range(min_lag - 1, max_lag + 2) if 0 < lag < len(o)}
        peaks = [lag for lag in range(min_lag, max_lag + 1)
                 if r[lag] > 0 and r[lag] >= r.get(lag - 1, 0) and r[lag] >= r.get(lag + 1, 0)]
        if not peaks:
            return 0.0, 0.0
        best = max(r[lag] for lag in peaks)
        # A sound that repeats every T also lines up at 2T, 3T...; take the
        # shortest lag that is nearly as strong as the best one.
        lag = next(lag for lag in peaks if r[lag] >= self.PEAK_SHARE * best)
        return env_rate / lag, min(r[lag], 1.0)
