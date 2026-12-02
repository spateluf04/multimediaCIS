import math

import pytest
from audio_helpers import RATE, clicks, noise, sine, write_wav
from conftest import REPO_ROOT

from carsense.audio.audio_analyzer import BANDS, AudioAnalyzer, AudioFeatures
from carsense.audio.audio_clip import AudioClip

CLIPS = REPO_ROOT / "media" / "clips"


@pytest.fixture(scope="module")
def analyzer():
    return AudioAnalyzer()


def analyze(analyzer, samples, rate=RATE):
    return analyzer.analyze(AudioClip(samples, rate))


# AudioClip

def test_load_reference_clip():
    clip = AudioClip.load(CLIPS / "squealing_1.wav", sound_type="squealing")
    assert clip.id == "squealing_1"
    assert clip.sound_type == "squealing"
    assert clip.sample_rate == 16000
    assert 3.0 <= clip.duration <= 5.0
    assert max(abs(s) for s in clip.samples) <= 1.0


def test_load_round_trip(tmp_path):
    clip = AudioClip.load(write_wav(tmp_path / "a.wav", [0.0, 0.5, -0.5, 0.25]))
    assert clip.samples == pytest.approx([0.0, 0.5, -0.5, 0.25], abs=1e-3)


def test_load_stereo_mixed_to_mono(tmp_path):
    clip = AudioClip.load(write_wav(tmp_path / "s.wav", sine(440, 0.5), channels=2))
    assert len(clip.samples) == int(0.5 * RATE)


def test_load_8_bit(tmp_path):
    clip = AudioClip.load(write_wav(tmp_path / "b.wav", [0.0, 0.5, -0.5], width=1))
    assert clip.samples == pytest.approx([0.0, 0.5, -0.5], abs=0.02)


def test_load_not_a_wav(tmp_path):
    bad = tmp_path / "bad.wav"
    bad.write_bytes(b"not audio at all")
    with pytest.raises(ValueError, match="not a PCM WAV"):
        AudioClip.load(bad)


def test_bad_sample_rate():
    with pytest.raises(ValueError):
        AudioClip([0.0], 0)


# AudioAnalyzer

@pytest.mark.parametrize("freq", [110, 440, 1000, 3000])
def test_dominant_pitch_of_sine(analyzer, freq):
    assert analyze(analyzer, sine(freq)).dominant_pitch == pytest.approx(freq, rel=0.02)


def test_dominant_pitch_picks_strongest(analyzer):
    mix = [a + b for a, b in zip(sine(300, amp=0.2), sine(1200, amp=0.6))]
    assert analyze(analyzer, mix).dominant_pitch == pytest.approx(1200, rel=0.02)


def test_loudness_of_sine(analyzer):
    # A sine with amplitude A has RMS A / sqrt(2).
    f = analyze(analyzer, sine(440, amp=0.5))
    assert f.loudness == pytest.approx(20 * math.log10(0.5 / math.sqrt(2)), abs=0.3)


def test_quieter_is_lower(analyzer):
    loud = analyze(analyzer, sine(440, amp=0.8)).loudness
    quiet = analyze(analyzer, sine(440, amp=0.08)).loudness
    assert loud - quiet == pytest.approx(20, abs=0.5)


def test_steady_sound_has_small_loudness_range(analyzer):
    assert analyze(analyzer, sine(440)).loudness_range < 1.0
    assert analyze(analyzer, clicks(4)).loudness_range > 10.0


@pytest.mark.parametrize("rate", [2, 4, 8])
def test_repetition_rate_of_clicks(analyzer, rate):
    f = analyze(analyzer, clicks(rate))
    assert f.repetition_rate == pytest.approx(rate, rel=0.1)
    assert f.periodicity > 0.5


def test_steady_tone_is_not_periodic(analyzer):
    assert analyze(analyzer, sine(440)).periodicity < 0.2


def test_noise_is_flat_tone_is_not(analyzer):
    assert analyze(analyzer, noise()).spectral_flatness > 0.3
    assert analyze(analyzer, sine(440)).spectral_flatness < 0.05


def test_centroid_follows_brightness(analyzer):
    assert analyze(analyzer, sine(200)).spectral_centroid < analyze(
        analyzer, sine(3000)).spectral_centroid


def test_zero_crossings_of_sine(analyzer):
    assert analyze(analyzer, sine(500)).zero_crossing_rate == pytest.approx(1000, rel=0.01)


def test_band_energy(analyzer):
    f = analyze(analyzer, sine(700))
    assert len(f.band_energy) == len(BANDS)
    assert sum(f.band_energy) == pytest.approx(1.0)
    assert max(range(len(BANDS)), key=lambda i: f.band_energy[i]) == 3  # 500-1000 Hz


def test_silence(analyzer):
    f = analyze(analyzer, [0.0] * RATE)
    assert f.loudness == -60.0
    assert f.repetition_rate == 0.0


def test_too_short(analyzer):
    with pytest.raises(ValueError, match="too short"):
        analyze(analyzer, [0.1] * 500)


def test_long_recording_cut(analyzer):
    long = sine(440, seconds=12)
    assert analyze(analyzer, long) == analyze(analyzer, long[: 10 * RATE])


def test_to_dict(analyzer):
    d = analyze(analyzer, sine(440)).to_dict()
    assert set(d) == {"dominant_pitch", "loudness", "loudness_range", "repetition_rate",
                      "periodicity", "spectral_centroid", "spectral_flatness",
                      "zero_crossing_rate", "band_energy"}
    assert isinstance(analyze(analyzer, sine(440)), AudioFeatures)


@pytest.mark.parametrize("clip", sorted(p.name for p in CLIPS.glob("*.wav")))
def test_every_reference_clip_analyzes(analyzer, clip):
    f = analyzer.analyze(AudioClip.load(CLIPS / clip))
    assert 40 <= f.dominant_pitch <= 5000
    assert -60 <= f.loudness <= 0
    assert 0 <= f.periodicity <= 1
    assert 0 <= f.spectral_flatness <= 1
