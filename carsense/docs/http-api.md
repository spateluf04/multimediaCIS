# HTTP API

The Flask app in `backend/app.py` is the only thing the UI talks to. Start it from `backend/` with the venv active:

```
python app.py
```

It listens on `http://localhost:5000`. In development, point the Vite dev proxy at it for both `/api` and `/media`:

```ts
// frontend/vite.config.ts
server: { proxy: { "/api": "http://localhost:5000", "/media": "http://localhost:5000" } }
```

Errors always come back as JSON with an `error` message, and an `errors` list when the request had several problems:

```json
{"error": "invalid request", "errors": ["sound: unknown option beeping", "colour: unknown question"]}
```

| Status | When |
|---|---|
| 400 | Bad JSON, unknown question or option, wrong type, or a file that is not audio |
| 404 | Unknown route or media file |
| 413 | Upload larger than 10 MB |
| 503 | A recording was sent but the audio matcher or ffmpeg is not available |

## GET /api/questions

Returns `kb/questions.json` as is, in the order the UI should ask the questions. See [core-api.md](core-api.md#questions-kbquestionsjson).

## GET /api/clips

The 27 reference clips, three per sound, for the "compare with reference sounds" buttons.

```json
[
  {
    "id": "squealing_1",
    "sound": "squealing",
    "label": "Squealing",
    "url": "/media/clips/squealing_1.wav",
    "description": "brake squeal",
    "owner": "WavJunction.com",
    "source_url": "https://freesound.org/people/WavJunction.com/sounds/456764/",
    "license": "CC0 1.0"
  }
]
```

`url` can go straight into an `<audio>` element.

## GET /api/health

```json
{"status": "ok", "rules": 12, "audio_matching": true}
```

`audio_matching` is false until the audio matcher is in `carsense/audio/` and ffmpeg is installed. The UI can use it to hide the record button.

## POST /api/match

Upload a recording and get back the closest reference sound, without running a diagnosis. Send `multipart/form-data` with the file in a field named `recording`. Any format ffmpeg reads works (WebM/Opus from `MediaRecorder`, MP4/AAC from Safari, MP3, M4A, WAV).

```json
{"sound": "squealing", "similarity": 0.82}
```

The server converts the upload to 16 kHz mono 16-bit WAV, keeps the first 30 seconds, and rejects anything shorter than half a second.

## POST /api/diagnose

Either JSON:

```json
{
  "answers": {"sound": "squealing", "timing": ["braking"], "location": "wheels", "symptom": []},
  "audio": {"sound": "squealing", "similarity": 0.82}
}
```

or `multipart/form-data` with an `answers` field holding the same JSON as a string and an optional `recording` file. With a recording, the server runs the matcher and uses its result as `audio`.

`answers` uses the fact names and option IDs from `core-api.md`. Single-select answers are strings, multi-select answers are lists, and missing or blank answers are fine. `audio` is optional; usually the UI either sends the result it got from `/api/match` or sends the recording itself.

### Response

The engine output from `core-api.md`, with three additions to each diagnosis (`part`, `explanation`) and four at the top level (`warning_details`, `summary`, `answers`, `audio`).

```json
{
  "diagnoses": [
    {
      "rule_id": "R1",
      "problem": "Worn brake pads",
      "part_id": "brake_pads",
      "urgency": "Medium",
      "safe": "Yes, but repair soon",
      "cost": "Low",
      "confidence": 0.9,
      "kind": "fired",
      "matched": [
        {"fact": "sound", "is": "squealing"},
        {"fact": "timing", "is": "braking"},
        {"fact": "location", "is": "wheels"}
      ],
      "missing": [],
      "notes": ["M2: audio match (squealing, 0.80) agrees, confidence +0.20"],
      "part": {
        "id": "brake_pads",
        "name": "Brake pads",
        "cost_level": "Low",
        "description": "",
        "images": ["/media/images/brake_pads.jpg"],
        "video": "https://www.youtube.com/watch?v=...",
        "cost_range": "$150-$300 per axle"
      },
      "explanation": {
        "summary": "Worn brake pads (90% confidence). All 3 conditions of rule R1 match your answers.",
        "because": ["The noise is squealing.", "You hear it when you brake.", "It comes from the wheels."],
        "missing": [],
        "notes": ["Your recording sounds most like squealing (80% similar), which supports this, so confidence went up by 20%."],
        "advice": "Urgency: Medium. Safe to drive: Yes, but repair soon. Repair cost: Low."
      }
    }
  ],
  "warnings": [],
  "warning_details": [],
  "uncertain": false,
  "summary": "Most likely cause: Worn brake pads (90% confidence).",
  "answers": {"sound": "squealing", "timing": ["braking"], "location": "wheels"},
  "audio": {"sound": "squealing", "similarity": 0.8}
}
```

- `part.images` and `part.video` are ready to use as URLs: local files become `/media/...`, web links are left alone. They stay empty until `kb/parts.json` is filled in.
- `warning_details` has a `title` and `text` for each code in `warnings`, in the same order:

```json
[{"code": "STOP_DRIVING", "title": "Stop driving",
  "text": "At least one likely cause is critical. Driving on it could badly damage the engine. Have the car towed or inspected before you drive it again."}]
```

- `answers` is the cleaned answers the engine used, so the UI can pre-fill the form when the user goes back to change an answer.

## GET /media/&lt;path&gt;

Serves files from `media/`: reference clips, part images and local videos.

## Audio matcher contract

The controller loads `AudioMatcher` from `carsense/audio/audio_matcher.py` at startup if that file exists. It needs:

```python
matcher = AudioMatcher.from_clips(Path("media/clips/clips.json"))   # or AudioMatcher(path)
matcher.match(Path("recording.wav"))  # -> {"sound": "squealing", "similarity": 0.82}
```

`match` always receives a 16 kHz mono 16-bit WAV of 0.5 to 30 seconds. `sound` must be one of the nine sound IDs and `similarity` a number from 0 to 1; anything else is treated as a server error.
