import io
import json
import shutil
import subprocess
import wave
from pathlib import Path

import pytest
from app import create_app
from conftest import KB_DIR, REPO_ROOT

from carsense.controller.recording import RecordingConverter, RecordingError, convert_to_wav
from carsense.controller.session_controller import SessionController, media_url

MEDIA = REPO_ROOT / "media"
CLIP = MEDIA / "clips" / "squealing_1.wav"
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")

BRAKES = {"sound": "squealing", "timing": ["braking"], "location": "wheels"}


class FakeMatcher:
    """Stands in for the audio matcher and records what it was given."""

    def __init__(self, result=None):
        self.result = result or {"sound": "squealing", "similarity": 0.8}
        self.seen = []

    def match(self, wav_path: Path):
        with wave.open(str(wav_path)) as w:
            self.seen.append((w.getframerate(), w.getnchannels(), w.getsampwidth(),
                              w.getnframes() / w.getframerate()))
        return self.result


def make_client(matcher=None):
    controller = SessionController.from_folders(KB_DIR, MEDIA, matcher=matcher)
    app = create_app(controller, MEDIA)
    app.config["TESTING"] = True
    return app.test_client()


@pytest.fixture
def client():
    return make_client()


@pytest.fixture
def matcher():
    return FakeMatcher()


@pytest.fixture
def audio_client(matcher):
    return make_client(matcher)


def diagnose(client, answers=None, audio=None):
    body = {"answers": answers if answers is not None else {}}
    if audio is not None:
        body["audio"] = audio
    return client.post("/api/diagnose", json=body)


def upload(client, path, data=None, answers=None, url="/api/diagnose", name="noise.wav"):
    form = {"recording": (io.BytesIO(data if data is not None else path.read_bytes()), name)}
    if answers is not None:
        form["answers"] = json.dumps(answers)
    return client.post(url, data=form, content_type="multipart/form-data")


# GET /api/questions and /api/clips

def test_questions_match_kb(client):
    r = client.get("/api/questions")
    assert r.status_code == 200
    expected = json.loads((KB_DIR / "questions.json").read_text(encoding="utf-8"))
    assert r.get_json() == expected
    assert [q["id"] for q in r.get_json()] == ["sound", "timing", "location", "symptom"]


def test_clips_list(client):
    clips = client.get("/api/clips").get_json()
    assert len(clips) == 27
    first = clips[0]
    assert set(first) == {"id", "sound", "label", "url", "description", "owner", "source_url",
                          "license"}
    assert first["url"] == "/media/clips/squealing_1.wav"
    assert first["label"] == "Squealing"
    assert {c["sound"] for c in clips} == {
        "squealing", "grinding", "clicking", "knocking", "ticking", "hissing", "humming",
        "clunking", "whining"}


def test_every_clip_url_plays(client):
    for clip in client.get("/api/clips").get_json():
        r = client.get(clip["url"])
        assert r.status_code == 200, clip["url"]
        assert r.data[:4] == b"RIFF"


def test_media_missing_file_is_404_json(client):
    r = client.get("/media/clips/nope.wav")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_media_cannot_escape_folder(client):
    assert client.get("/media/../kb/rules.json").status_code == 404


def test_unknown_route_is_json(client):
    r = client.get("/api/nothing")
    assert r.status_code == 404
    assert r.is_json


def test_wrong_method(client):
    assert client.get("/api/diagnose").status_code == 405


def test_health(client, audio_client):
    assert client.get("/api/health").get_json()["rules"] == 12
    assert client.get("/api/health").get_json()["audio_matching"] is False
    if shutil.which("ffmpeg"):
        assert audio_client.get("/api/health").get_json()["audio_matching"] is True


# POST /api/diagnose with answers

def test_core_api_example_1(client):
    r = diagnose(client, BRAKES, {"sound": "squealing", "similarity": 0.8})
    assert r.status_code == 200
    body = r.get_json()
    top = body["diagnoses"][0]
    assert top["rule_id"] == "R1"
    assert top["confidence"] == 0.9
    assert top["kind"] == "fired"
    assert top["notes"] == ["M2: audio match (squealing, 0.80) agrees, confidence +0.20"]
    assert body["warnings"] == []
    assert body["uncertain"] is False
    assert body["audio"] == {"sound": "squealing", "similarity": 0.8}


def test_core_api_example_2(client):
    body = diagnose(client, {"sound": "hissing", "location": "engine_bay", "symptom": []}).get_json()
    assert [d["rule_id"] for d in body["diagnoses"]] == ["R8"]
    assert body["diagnoses"][0]["confidence"] == 0.315
    assert body["diagnoses"][0]["kind"] == "partial"
    assert body["diagnoses"][0]["missing"] == [{"fact": "symptom", "is": "rough_idle"}]
    assert body["warnings"] == ["SEE_MECHANIC"]
    assert body["uncertain"] is True


def test_response_shape(client):
    body = diagnose(client, BRAKES).get_json()
    assert set(body) == {"diagnoses", "warnings", "warning_details", "uncertain", "summary",
                         "answers", "audio"}
    d = body["diagnoses"][0]
    assert set(d) == {"rule_id", "problem", "part_id", "urgency", "safe", "cost", "confidence",
                      "kind", "matched", "missing", "notes", "part", "explanation"}


def test_part_details_attached(client):
    d = diagnose(client, BRAKES).get_json()["diagnoses"][0]
    assert d["part"]["id"] == d["part_id"] == "brake_pads"
    assert d["part"]["name"] == "Brake pads"
    assert set(d["part"]) == {"id", "name", "cost_level", "description", "images", "video",
                              "cost_range"}


def test_explanation_attached(client):
    d = diagnose(client, BRAKES).get_json()["diagnoses"][0]
    assert d["explanation"]["because"] == ["The noise is squealing.",
                                           "You hear it when you brake.",
                                           "It comes from the wheels."]
    assert d["explanation"]["summary"].startswith("Worn brake pads (70% confidence)")


def test_stop_driving_for_rod_knock(client):
    body = diagnose(client, {"sound": "knocking", "timing": ["with_engine_speed"],
                             "location": "engine_lower"}).get_json()
    assert body["diagnoses"][0]["rule_id"] == "R5"
    assert body["warnings"] == ["STOP_DRIVING"]
    assert body["warning_details"][0]["title"] == "Stop driving"


def test_fired_and_partial(client):
    body = diagnose(client, {"sound": "hissing", "location": "engine_bay",
                             "symptom": ["running_hot"]}).get_json()
    assert [(d["rule_id"], d["kind"]) for d in body["diagnoses"]] == [("R7", "fired"),
                                                                       ("R8", "partial")]
    assert body["summary"].endswith("1 other possible cause is listed below.")


def test_audio_disagreement_keeps_user_answer(client):
    body = diagnose(client, {"sound": "whining", "timing": ["steering"], "location": "engine_bay"},
                    {"sound": "humming", "similarity": 0.6}).get_json()
    top = body["diagnoses"][0]
    assert top["rule_id"] == "R12"
    assert top["confidence"] == 0.7
    assert "not the sound you picked" in top["explanation"]["notes"][0]


def test_audio_alone_never_diagnoses(client):
    body = diagnose(client, {}, {"sound": "knocking", "similarity": 1.0}).get_json()
    assert body["diagnoses"] == []
    assert body["uncertain"] is True


def test_empty_answers(client):
    body = diagnose(client, {}).get_json()
    assert body["diagnoses"] == []
    assert body["warnings"] == ["SEE_MECHANIC"]
    assert body["summary"].startswith("None of CarSense's rules match")


def test_missing_answers_key_is_empty(client):
    assert client.post("/api/diagnose", json={}).status_code == 200


def test_blank_values_are_skipped(client):
    body = diagnose(client, {"sound": "", "timing": None, "location": None}).get_json()
    assert body["answers"] == {}


def test_duplicate_multi_values_collapsed(client):
    body = diagnose(client, {**BRAKES, "timing": ["braking", "braking"]}).get_json()
    assert body["answers"]["timing"] == ["braking"]


def test_answers_echoed(client):
    assert diagnose(client, BRAKES).get_json()["answers"] == BRAKES


# Bad input

@pytest.mark.parametrize("answers, error", [
    ({"colour": "red"}, "unknown question: colour"),
    ({"sound": "beeping"}, "sound: unknown option beeping"),
    ({"sound": ["squealing"]}, "sound: expected one value"),
    ({"timing": "braking"}, "timing: expected a list of values"),
    ({"timing": ["braking", 3]}, "timing: expected a list of values"),
    ({"symptom": ["smoke"]}, "symptom: unknown options ['smoke']"),
])
def test_bad_answers(client, answers, error):
    r = diagnose(client, answers)
    assert r.status_code == 400
    assert r.get_json()["errors"] == [error]


def test_all_errors_reported_together(client):
    r = diagnose(client, {"sound": "beeping", "location": "roof", "colour": "red"})
    assert len(r.get_json()["errors"]) == 3


def test_answers_not_an_object(client):
    r = client.post("/api/diagnose", json={"answers": ["squealing"]})
    assert r.status_code == 400
    assert r.get_json()["errors"] == ["answers must be an object"]


@pytest.mark.parametrize("payload", ["not json", "[1, 2]", "null"])
def test_body_not_a_json_object(client, payload):
    r = client.post("/api/diagnose", data=payload, content_type="application/json")
    assert r.status_code == 400


@pytest.mark.parametrize("audio", [
    {"sound": "beeping", "similarity": 0.5},
    {"sound": "squealing", "similarity": 1.5},
    {"sound": "squealing", "similarity": -0.1},
    {"sound": "squealing", "similarity": "high"},
    {"sound": "squealing", "similarity": True},
    {"sound": "squealing"},
    "squealing",
])
def test_bad_audio(client, audio):
    assert diagnose(client, BRAKES, audio).status_code == 400


# Recordings

def test_recording_without_matcher_is_503(client):
    r = upload(client, CLIP, answers=BRAKES)
    assert r.status_code == 503
    assert "not available" in r.get_json()["error"]


def test_match_needs_a_file(audio_client):
    r = audio_client.post("/api/match", data={}, content_type="multipart/form-data")
    assert r.status_code == 400


@needs_ffmpeg
def test_match_endpoint(audio_client, matcher):
    r = upload(audio_client, CLIP, url="/api/match")
    assert r.status_code == 200
    assert r.get_json() == {"sound": "squealing", "similarity": 0.8}
    assert len(matcher.seen) == 1


@needs_ffmpeg
def test_recording_feeds_engine(audio_client, matcher):
    r = upload(audio_client, CLIP, answers=BRAKES)
    assert r.status_code == 200
    body = r.get_json()
    assert body["audio"] == {"sound": "squealing", "similarity": 0.8}
    assert body["diagnoses"][0]["confidence"] == 0.9


@needs_ffmpeg
def test_recording_converted_to_16k_mono(audio_client, matcher, tmp_path):
    src = tmp_path / "stereo.mp3"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                    "sine=frequency=880:sample_rate=44100:duration=2", "-ac", "2", str(src)],
                   check=True)
    assert upload(audio_client, src, name="noise.mp3", url="/api/match").status_code == 200
    rate, channels, width, seconds = matcher.seen[0]
    assert (rate, channels, width) == (16000, 1, 2)
    assert seconds == pytest.approx(2.0, abs=0.1)


@needs_ffmpeg
def test_long_recording_cut_to_30_seconds(tmp_path):
    src = tmp_path / "long.wav"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                    "anoisesrc=d=40:r=8000", str(src)], check=True)
    out = convert_to_wav(src.read_bytes(), tmp_path)
    with wave.open(str(out)) as w:
        assert w.getnframes() / w.getframerate() == pytest.approx(30.0, abs=0.05)


@needs_ffmpeg
def test_garbage_upload_is_400(audio_client):
    r = upload(audio_client, CLIP, data=b"this is not audio" * 100, answers=BRAKES)
    assert r.status_code == 400
    assert "could not use the recording" in r.get_json()["error"]


@needs_ffmpeg
def test_empty_upload_is_400(audio_client):
    assert upload(audio_client, CLIP, data=b"", answers=BRAKES).status_code == 400


@needs_ffmpeg
def test_too_short_recording(tmp_path):
    src = tmp_path / "blip.wav"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                    "sine=d=0.2", str(src)], check=True)
    with pytest.raises(RecordingError, match="too short"):
        convert_to_wav(src.read_bytes(), tmp_path)


def test_upload_too_large_is_413(audio_client):
    r = upload(audio_client, CLIP, data=b"0" * (11 * 1024 * 1024))
    assert r.status_code == 413


def test_bad_answers_form_field(audio_client):
    r = audio_client.post("/api/diagnose", data={"answers": "{not json"},
                          content_type="multipart/form-data")
    assert r.status_code == 400


def test_form_without_recording_uses_answers(client):
    r = client.post("/api/diagnose", data={"answers": json.dumps(BRAKES)},
                    content_type="multipart/form-data")
    assert r.status_code == 200
    assert r.get_json()["diagnoses"][0]["rule_id"] == "R1"


def test_ffmpeg_missing_is_503(matcher):
    controller = SessionController.from_folders(KB_DIR, MEDIA, matcher=matcher)
    controller.converter = RecordingConverter(ffmpeg="no-such-ffmpeg")
    client = create_app(controller, MEDIA).test_client()
    r = upload(client, CLIP, url="/api/match")
    assert r.status_code == 503
    assert "ffmpeg" in r.get_json()["error"]


@needs_ffmpeg
def test_matcher_bad_output_is_500(tmp_path):
    client = make_client(FakeMatcher({"sound": "meowing", "similarity": 2}))
    assert upload(client, CLIP, url="/api/match").status_code == 500


# Helpers

@pytest.mark.parametrize("path, url", [
    ("images/brake_pads.jpg", "/media/images/brake_pads.jpg"),
    ("./videos/belt.mp4", "/media/videos/belt.mp4"),
    ("https://www.youtube.com/watch?v=abc", "https://www.youtube.com/watch?v=abc"),
    ("/media/x.png", "/media/x.png"),
    (None, None),
    ("", None),
])
def test_media_url(path, url):
    assert media_url(path) == url


def test_part_media_turned_into_urls():
    controller = SessionController.from_folders(KB_DIR, MEDIA, matcher=None)
    part = controller.kb.part("brake_pads")
    part.images = ["images/brake_pads.jpg"]
    part.video = "https://example.com/v"
    details = controller.part_details("brake_pads")
    assert details["images"] == ["/media/images/brake_pads.jpg"]
    assert details["video"] == "https://example.com/v"


def test_every_part_has_description_and_cost_range(client):
    controller = SessionController.from_folders(KB_DIR, MEDIA, matcher=None)
    for part in controller.kb.parts():
        assert part.description, part.id
        assert part.cost_range and "$" in part.cost_range, part.id
