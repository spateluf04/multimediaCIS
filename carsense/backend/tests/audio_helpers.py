"""Synthetic signals for the audio tests."""

import array
import math
import random
import wave

RATE = 16000


def sine(freq, seconds=2.0, amp=0.5, rate=RATE):
    return [amp * math.sin(2 * math.pi * freq * i / rate) for i in range(int(seconds * rate))]


def noise(seconds=2.0, amp=0.3, seed=1):
    rng = random.Random(seed)
    return [amp * rng.uniform(-1, 1) for _ in range(int(seconds * RATE))]


def clicks(per_second, seconds=3.0, freq=1500.0):
    """Short decaying bursts at a fixed rate, like a tick or knock."""
    out = [0.0] * int(seconds * RATE)
    period = int(RATE / per_second)
    burst = int(0.015 * RATE)
    for start in range(0, len(out) - burst, period):
        for i in range(burst):
            out[start + i] = 0.8 * math.exp(-i / (burst / 4)) * math.sin(
                2 * math.pi * freq * i / RATE)
    return out


def write_wav(path, samples, rate=RATE, channels=1, width=2):
    if width == 2:
        data = array.array("h", (int(max(-1, min(1, s)) * 32767) for s in samples
                                 for _ in range(channels)))
        frames = data.tobytes()
    else:
        frames = bytes(int(max(-1, min(1, s)) * 127) + 128 for s in samples
                       for _ in range(channels))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(frames)
    return path
