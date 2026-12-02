from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Protocol

from carsense.controller.recording import RecordingConverter
from carsense.explanation.explanation_builder import ExplanationBuilder
from carsense.knowledge.knowledge_base import KnowledgeBase
from carsense.reasoning.inference_engine import InferenceEngine
from carsense.reasoning.working_memory import WorkingMemory

MEDIA_URL = "/media"


class Matcher(Protocol):
    """What the controller needs from the audio matcher."""

    def match(self, wav_path: Path) -> dict[str, Any]: ...


class BadRequest(ValueError):
    """The request is wrong; `errors` lists every problem found."""

    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors


class AudioUnavailable(RuntimeError):
    """A recording was sent but cannot be analyzed on this server."""


def load_matcher(clips_json: Path) -> Matcher | None:
    """Load the AudioMatcher from carsense.audio if it is there yet."""
    try:
        from carsense.audio.audio_matcher import AudioMatcher  # type: ignore
    except ImportError:
        return None
    if hasattr(AudioMatcher, "from_clips"):
        return AudioMatcher.from_clips(clips_json)
    return AudioMatcher(clips_json)


def media_url(path: str | None) -> str | None:
    """Local media paths become /media/... URLs; web links are left alone."""
    if not path:
        return None
    if path.startswith(("http://", "https://", "/")):
        return path
    return f"{MEDIA_URL}/{path.removeprefix('./')}"


class SessionController:
    """Takes a request from the UI and returns everything the results screen shows.

    answers (+ audio match) -> WorkingMemory -> InferenceEngine -> ExplanationBuilder,
    with each diagnosis joined to its part's images, video and cost range.
    """

    def __init__(
        self,
        kb: KnowledgeBase,
        clips: list[dict[str, Any]],
        matcher: Matcher | None = None,
        converter: RecordingConverter | None = None,
    ) -> None:
        self.kb = kb
        self.engine = InferenceEngine(kb)
        self.explainer = ExplanationBuilder(kb)
        self.matcher = matcher
        self.converter = converter or RecordingConverter()
        self._clips = clips
        self._questions = {q["id"]: q for q in kb.questions()}

    @classmethod
    def from_folders(
        cls, kb_dir: Path, media_dir: Path, matcher: Matcher | None | str = "auto"
    ) -> SessionController:
        kb = KnowledgeBase.load(kb_dir)
        clips_json = media_dir / "clips" / "clips.json"
        clips = json.loads(clips_json.read_text(encoding="utf-8"))
        if matcher == "auto":
            matcher = load_matcher(clips_json)
        return cls(kb, clips, matcher)

    # GET /api/questions
    def questions(self) -> list[dict[str, Any]]:
        return self.kb.questions()

    # GET /api/clips
    def clips(self) -> list[dict[str, Any]]:
        labels = {o["id"]: o["label"] for o in self._questions["sound"]["options"]}
        return [
            {
                "id": c["id"],
                "sound": c["sound_type"],
                "label": labels.get(c["sound_type"], c["sound_type"]),
                "url": media_url(c["file"]),
                "description": c.get("notes", ""),
                "owner": c.get("owner", ""),
                "source_url": c.get("source_url", ""),
                "license": c.get("license", ""),
            }
            for c in self._clips
        ]

    def validate_answers(self, answers: Any) -> dict[str, Any]:
        if answers is None:
            return {}
        if not isinstance(answers, dict):
            raise BadRequest(["answers must be an object"])
        errors = []
        clean: dict[str, Any] = {}
        for fact, value in answers.items():
            q = self._questions.get(fact)
            if q is None:
                errors.append(f"unknown question: {fact}")
                continue
            options = {o["id"] for o in q["options"]}
            if q["select"] == "single":
                if value in (None, ""):
                    continue
                if not isinstance(value, str):
                    errors.append(f"{fact}: expected one value")
                elif value not in options:
                    errors.append(f"{fact}: unknown option {value}")
                else:
                    clean[fact] = value
            else:
                if value is None:
                    continue
                if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                    errors.append(f"{fact}: expected a list of values")
                    continue
                unknown = [v for v in value if v not in options]
                if unknown:
                    errors.append(f"{fact}: unknown options {unknown}")
                else:
                    clean[fact] = list(dict.fromkeys(value))
        if errors:
            raise BadRequest(errors)
        return clean

    def validate_audio(self, audio: Any) -> dict[str, Any] | None:
        if audio is None:
            return None
        sounds = {o["id"] for o in self._questions["sound"]["options"]}
        if not isinstance(audio, dict):
            raise BadRequest(["audio must be an object with sound and similarity"])
        sound, similarity = audio.get("sound"), audio.get("similarity")
        errors = []
        if sound not in sounds:
            errors.append(f"audio: unknown sound {sound}")
        if isinstance(similarity, bool) or not isinstance(similarity, (int, float)) \
                or not 0.0 <= similarity <= 1.0:
            errors.append("audio: similarity must be a number from 0 to 1")
        if errors:
            raise BadRequest(errors)
        return {"sound": sound, "similarity": round(float(similarity), 3)}

    # POST /api/match, and the recording part of POST /api/diagnose
    def match_recording(self, data: bytes) -> dict[str, Any]:
        if self.matcher is None:
            raise AudioUnavailable("audio matching is not available on this server yet")
        if not self.converter.available():
            raise AudioUnavailable("ffmpeg is not installed on this server")
        result = self.converter.with_wav(data, self.matcher.match)
        try:
            return self.validate_audio(result)  # type: ignore[return-value]
        except BadRequest as e:
            raise RuntimeError(f"audio matcher returned {result!r}") from e

    def part_details(self, part_id: str) -> dict[str, Any]:
        part = self.kb.part(part_id).to_dict()
        part["images"] = [media_url(p) for p in part["images"]]
        part["video"] = media_url(part["video"])
        return part

    # POST /api/diagnose
    def diagnose(self, answers: Any, audio: Any = None) -> dict[str, Any]:
        answers = self.validate_answers(answers)
        audio = self.validate_audio(audio)
        wm = WorkingMemory.from_answers(answers, audio)
        result = self.engine.run(wm)
        diagnoses = []
        for d in result["diagnoses"]:
            item = d.to_dict()
            item["part"] = self.part_details(d.part_id)
            item["explanation"] = self.explainer.explain(d)
            diagnoses.append(item)
        return {
            "diagnoses": diagnoses,
            "warnings": list(result["warnings"]),
            "warning_details": self.explainer.warnings(result["warnings"]),
            "uncertain": result["uncertain"],
            "summary": self.explainer.summary(result),
            "answers": answers,
            "audio": audio,
        }
