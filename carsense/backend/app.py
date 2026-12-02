"""CarSense Flask app: the HTTP layer in front of SessionController.

Run from backend/ with the venv active:
    python app.py                  http://localhost:5000
    flask --app app run --debug    same, with auto reload

Endpoints (see docs/http-api.md):
    GET  /api/questions     questions and answer options, in order
    GET  /api/clips         the 27 reference clips with playable URLs
    POST /api/match         a recording in, {"sound", "similarity"} out
    POST /api/diagnose      answers (and optional audio or recording) in, results out
    GET  /media/<path>      reference clips, part images and videos
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from flask import Flask, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from carsense.controller.recording import RecordingError
from carsense.controller.session_controller import (
    AudioUnavailable,
    BadRequest,
    SessionController,
)

BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_DIR.parent
MAX_UPLOAD_MB = 10


def _error(status: int, message: str, errors: list[str] | None = None):
    body: dict[str, Any] = {"error": message}
    if errors:
        body["errors"] = errors
    return jsonify(body), status


def _read_request() -> tuple[Any, Any, bytes | None]:
    """Answers, audio match and recording bytes from a JSON or multipart request."""
    if request.files or request.form:
        try:
            answers = json.loads(request.form.get("answers") or "{}")
            audio = json.loads(request.form["audio"]) if request.form.get("audio") else None
        except json.JSONDecodeError as e:
            raise BadRequest([f"form fields must be JSON: {e.msg}"]) from e
        upload = request.files.get("recording")
        return answers, audio, (upload.read() if upload else None)
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise BadRequest(["send a JSON object like {\"answers\": {...}}"])
    return body.get("answers"), body.get("audio"), None


def create_app(
    controller: SessionController | None = None,
    media_dir: Path | None = None,
) -> Flask:
    media_dir = media_dir or REPO_ROOT / "media"
    controller = controller or SessionController.from_folders(REPO_ROOT / "kb", media_dir)

    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024
    app.json.sort_keys = False
    app.extensions["carsense"] = controller

    @app.get("/api/questions")
    def questions():
        return jsonify(controller.questions())

    @app.get("/api/clips")
    def clips():
        return jsonify(controller.clips())

    @app.get("/api/health")
    def health():
        return jsonify({
            "status": "ok",
            "rules": len(controller.kb.rules()),
            "audio_matching": controller.matcher is not None and controller.converter.available(),
        })

    @app.post("/api/match")
    def match():
        upload = request.files.get("recording")
        if upload is None:
            return _error(400, "attach the noise as a file field named 'recording'")
        return jsonify(controller.match_recording(upload.read()))

    @app.post("/api/diagnose")
    def diagnose():
        answers, audio, recording = _read_request()
        if recording is not None:
            audio = controller.match_recording(recording)
        return jsonify(controller.diagnose(answers, audio))

    @app.get("/media/<path:filename>")
    def media(filename: str):
        return send_from_directory(media_dir, filename)

    @app.errorhandler(BadRequest)
    def bad_request(e: BadRequest):
        return _error(400, "invalid request", e.errors)

    @app.errorhandler(RecordingError)
    def bad_recording(e: RecordingError):
        return _error(400, f"could not use the recording: {e}")

    @app.errorhandler(AudioUnavailable)
    def no_audio(e: AudioUnavailable):
        return _error(503, str(e))

    @app.errorhandler(HTTPException)
    def http_error(e: HTTPException):
        return _error(e.code or 500, e.description or e.name)

    @app.errorhandler(Exception)
    def server_error(e: Exception):
        app.logger.exception("unhandled error")
        return _error(500, "something went wrong on the server")

    return app


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    create_app().run(host="127.0.0.1", port=port, debug=os.environ.get("FLASK_DEBUG") == "1")
