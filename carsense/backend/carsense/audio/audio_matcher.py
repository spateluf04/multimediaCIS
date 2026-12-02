from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from carsense.audio.audio_analyzer import BANDS, AudioAnalyzer, AudioFeatures
from carsense.audio.audio_clip import AudioClip


def feature_vector(f: AudioFeatures) -> list[float]:
    """Put each feature on a scale where equal steps mean roughly equal change.

    Frequencies and rates are compared on a log scale, so 100 Hz vs 200 Hz
    counts the same as 1000 Hz vs 2000 Hz.
    """
    return [
        math.log2(max(f.dominant_pitch, 20.0)),
        f.loudness / 10.0,
        f.loudness_range / 5.0,
        math.log2(1.0 + f.repetition_rate) * f.periodicity,
        f.periodicity,
        math.log2(max(f.spectral_centroid, 20.0)),
        math.log10(max(f.spectral_flatness, 1e-4)),
        math.log2(max(f.zero_crossing_rate, 20.0)),
    ] + [math.log10(max(b, 1e-4)) for b in f.band_energy]


FEATURE_NAMES = ["pitch", "loudness", "loudness range", "repetition", "periodicity",
                 "centroid", "flatness", "zero crossings"] + [
                     f"band {lo}-{hi} Hz" for lo, hi in BANDS]


class AudioMatcher:
    """Compares a recording with the reference clips and returns the closest sound.

    Each feature is standardized with the mean and spread of the reference clips,
    the recording is compared with every clip by Euclidean distance, and the
    sound type of the nearest clip wins. Similarity is exp(-d / scale), where
    scale is the typical distance between a reference clip and its nearest
    neighbour, so a typical match scores about 0.37 and an exact one 1.0.
    """

    def __init__(self, references: list[tuple[str, str, AudioFeatures]],
                 analyzer: AudioAnalyzer | None = None) -> None:
        if not references:
            raise ValueError("the matcher needs at least one reference clip")
        self.analyzer = analyzer or AudioAnalyzer()
        self.ids = [r[0] for r in references]
        self.sounds = [r[1] for r in references]
        self.features = [r[2] for r in references]
        vectors = [feature_vector(f) for f in self.features]
        dims = len(vectors[0])
        self._mean = [sum(v[i] for v in vectors) / len(vectors) for i in range(dims)]
        self._std = []
        for i in range(dims):
            var = sum((v[i] - self._mean[i]) ** 2 for v in vectors) / len(vectors)
            self._std.append(math.sqrt(var) or 1.0)
        self._vectors = [self._standardize(v) for v in vectors]
        self.scale = self._typical_distance()

    @classmethod
    def from_clips(cls, clips_json: str | Path, analyzer: AudioAnalyzer | None = None
                   ) -> AudioMatcher:
        """Load and analyze every clip listed in media/clips/clips.json."""
        clips_json = Path(clips_json)
        analyzer = analyzer or AudioAnalyzer()
        media = clips_json.parent.parent
        entries = json.loads(clips_json.read_text(encoding="utf-8"))
        refs = []
        for c in entries:
            clip = AudioClip.load(media / c["file"], c["id"], c["sound_type"])
            refs.append((c["id"], c["sound_type"], analyzer.analyze(clip)))
        return cls(refs, analyzer)

    def _standardize(self, v: list[float]) -> list[float]:
        return [(x - m) / s for x, m, s in zip(v, self._mean, self._std)]

    @staticmethod
    def _distance(a: list[float], b: list[float]) -> float:
        return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)) / len(a))

    def _typical_distance(self) -> float:
        if len(self._vectors) < 2:
            return 1.0
        nearest = []
        for i, v in enumerate(self._vectors):
            nearest.append(min(self._distance(v, w)
                               for j, w in enumerate(self._vectors) if j != i))
        nearest.sort()
        return nearest[len(nearest) // 2] or 1.0

    def rank(self, features: AudioFeatures, exclude: str | None = None
             ) -> list[dict[str, Any]]:
        """Every sound type with its nearest clip, closest first."""
        v = self._standardize(feature_vector(features))
        best: dict[str, tuple[float, str]] = {}
        for clip_id, sound, ref in zip(self.ids, self.sounds, self._vectors):
            if clip_id == exclude:
                continue
            d = self._distance(v, ref)
            if sound not in best or d < best[sound][0]:
                best[sound] = (d, clip_id)
        ranked = sorted(best.items(), key=lambda kv: kv[1][0])
        return [{"sound": s, "clip": c, "distance": round(d, 4),
                 "similarity": round(math.exp(-d / self.scale), 3)}
                for s, (d, c) in ranked]

    def match_features(self, features: AudioFeatures, exclude: str | None = None
                       ) -> dict[str, Any]:
        top = self.rank(features, exclude)[0]
        return {"sound": top["sound"], "similarity": top["similarity"]}

    def match_clip(self, clip: AudioClip) -> dict[str, Any]:
        return self.match_features(self.analyzer.analyze(clip))

    def match(self, wav_path: str | Path) -> dict[str, Any]:
        """What the Session Controller calls: {"sound": ..., "similarity": 0-1}."""
        return self.match_clip(AudioClip.load(wav_path))
