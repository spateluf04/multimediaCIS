import shutil

import pytest
from audio_helpers import clicks, noise, sine, write_wav
from conftest import KB_DIR, REPO_ROOT

from carsense.audio.audio_analyzer import AudioAnalyzer
from carsense.audio.audio_clip import AudioClip
from carsense.audio.audio_matcher import FEATURE_NAMES, AudioMatcher, feature_vector
from carsense.controller.session_controller import SessionController, load_matcher
from carsense.knowledge.knowledge_base import KnowledgeBase

MEDIA = REPO_ROOT / "media"
CLIPS_JSON = MEDIA / "clips" / "clips.json"


@pytest.fixture(scope="module")
def matcher():
    return AudioMatcher.from_clips(CLIPS_JSON)


@pytest.fixture(scope="module")
def sounds():
    return KnowledgeBase.load(KB_DIR).options("sound")


def synthetic_matcher():
    a = AudioAnalyzer()
    refs = [
        ("tone_1", "whining", a.analyze(AudioClip(sine(1500), 16000))),
        ("tone_2", "whining", a.analyze(AudioClip(sine(1700), 16000))),
        ("hiss_1", "hissing", a.analyze(AudioClip(noise(seed=1), 16000))),
        ("hiss_2", "hissing", a.analyze(AudioClip(noise(seed=2), 16000))),
        ("tick_1", "ticking", a.analyze(AudioClip(clicks(8), 16000))),
        ("tick_2", "ticking", a.analyze(AudioClip(clicks(10), 16000))),
    ]
    return AudioMatcher(refs, a)


def test_loads_all_reference_clips(matcher):
    assert len(matcher.ids) == 27
    assert len(set(matcher.sounds)) == 9


def test_feature_vector_length(matcher):
    assert len(feature_vector(matcher.features[0])) == len(FEATURE_NAMES)


@pytest.mark.parametrize("clip_id", ["squealing_1", "knocking_2", "hissing_3", "whining_1"])
def test_reference_clip_matches_itself(matcher, clip_id):
    result = matcher.match(MEDIA / "clips" / f"{clip_id}.wav")
    assert result == {"sound": clip_id.split("_")[0], "similarity": 1.0}


def test_result_format(matcher, sounds, tmp_path):
    result = matcher.match(write_wav(tmp_path / "r.wav", noise(3)))
    assert set(result) == {"sound", "similarity"}
    assert result["sound"] in sounds
    assert 0.0 <= result["similarity"] <= 1.0


def test_rank_lists_every_sound_once(matcher, sounds):
    ranked = matcher.rank(matcher.features[0])
    assert {r["sound"] for r in ranked} == sounds
    distances = [r["distance"] for r in ranked]
    assert distances == sorted(distances)
    sims = [r["similarity"] for r in ranked]
    assert sims == sorted(sims, reverse=True)


def test_exclude_leaves_clip_out(matcher):
    ranked = matcher.rank(matcher.features[0], exclude=matcher.ids[0])
    assert all(r["clip"] != matcher.ids[0] for r in ranked)
    assert ranked[0]["similarity"] < 1.0


def test_leave_one_out_beats_chance(matcher):
    correct = sum(matcher.match_features(f, exclude=i)["sound"] == s
                  for i, s, f in zip(matcher.ids, matcher.sounds, matcher.features))
    assert correct / len(matcher.ids) > 1 / 9


@pytest.mark.parametrize("samples, expected", [
    (sine(1600), "whining"),
    (noise(seed=7), "hissing"),
    (clicks(9), "ticking"),
])
def test_synthetic_sounds_matched(samples, expected):
    assert synthetic_matcher().match_clip(AudioClip(samples, 16000))["sound"] == expected


def test_closer_means_more_similar():
    m = synthetic_matcher()
    near = m.match_clip(AudioClip(sine(1600), 16000))["similarity"]
    far = m.match_clip(AudioClip(sine(200), 16000))["similarity"]
    assert near > far


def test_needs_references():
    with pytest.raises(ValueError):
        AudioMatcher([])


def test_controller_loads_matcher():
    assert isinstance(load_matcher(CLIPS_JSON), AudioMatcher)
    controller = SessionController.from_folders(KB_DIR, MEDIA)
    assert isinstance(controller.matcher, AudioMatcher)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_recording_through_api_reaches_engine(matcher):
    import io
    import json

    from app import create_app
    controller = SessionController(KnowledgeBase.load(KB_DIR),
                                   json.loads(CLIPS_JSON.read_text()), matcher)
    client = create_app(controller, MEDIA).test_client()
    data = (MEDIA / "clips" / "hissing_2.wav").read_bytes()
    r = client.post("/api/diagnose", content_type="multipart/form-data", data={
        "answers": json.dumps({"sound": "hissing", "location": "engine_bay",
                               "symptom": ["running_hot"]}),
        "recording": (io.BytesIO(data), "noise.wav")})
    body = r.get_json()
    assert r.status_code == 200
    assert body["audio"]["sound"] == "hissing"
    assert body["audio"]["similarity"] > 0.9
    assert body["diagnoses"][0]["rule_id"] == "R7"
    assert body["diagnoses"][0]["confidence"] > 0.9
