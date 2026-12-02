---
title: "CarSense: A Multimedia Expert System for Diagnosing Car Problems by Sound"
subtitle: "CIS 4930 Multimedia Expert Systems, Milestone 3: Implementation and Testing"
author:
  - Dipak Mehta (Team Leader)
  - Edib Music
  - Kush Patel
  - Samir Patel
  - Sheehan Rahman
date: "December 2, 2026"
---

**University of Florida**

**Domain expert:** Himal Patel (auto mechanic)

**Demo video:** [Edib: unlisted YouTube link]

**Source code:** <https://github.com/spateluf04/multimediaCIS> (project in the `carsense/` folder)

# Implementation Details

## System Overview

CarSense helps a driver work out what is wrong with a car from the noise it makes. The driver answers four guided questions (what the noise sounds like, when it happens, where it comes from, and any other symptoms), can play 27 reference clips to find the closest sound, and can record or upload the noise itself. The system returns ranked diagnoses with urgency, safe-to-drive advice, the part involved with its image, repair video and cost, and a plain-language explanation of the rules behind each result.

The system has seven modules (Figure 1, Table 1). The TypeScript User Interface talks only to the Session Controller, a Flask app. The controller converts any recording to 16 kHz mono WAV and hands it to the Audio Analyzer and Audio Matcher, which return the closest reference sound and a similarity score. It then turns the answers and that match into facts in working memory, runs the Inference Engine over the rules loaded by the Knowledge Base, and asks the Explanation Module to put each result into words. Reference clips, part images and videos are served from the `media/` folder.

![](figures/fig1_architecture.png)

*Figure 1. CarSense architecture.*

Table: Table 1. Modules and classes.

| Module | Class | Responsibility | Owner |
|---|---|---|---|
| User Interface | (TypeScript) | Question, recording and results screens; plays reference clips | Sheehan Rahman |
| Session Controller | `SessionController`, Flask `app.py` | Validates requests, converts recordings, runs the engine, joins part media and explanations | Dipak Mehta |
| Audio Analyzer | `AudioClip`, `AudioAnalyzer` | Dominant pitch, loudness and repetition rate of a recording | Kush Patel |
| Audio Matcher | `AudioMatcher` | Closest reference sound and its similarity | Kush Patel |
| Knowledge Base | `KnowledgeBase` | Loads and cross-checks the rule, part and question files | Samir Patel |
| Knowledge Base | `Part` | One car part with its name, cost level and media | Samir Patel, Edib Music |
| Inference Engine | `Fact` | One immutable piece of evidence from the user or the audio matcher | Samir Patel |
| Inference Engine | `WorkingMemory` | All facts for one session; several values per name | Samir Patel |
| Inference Engine | `Rule` | One diagnostic rule; reports matched and missing conditions | Samir Patel |
| Inference Engine | `InferenceEngine` | Matches rules, applies meta-rules M1 to M3, ranks results | Samir Patel |
| Inference Engine | `Diagnosis` | One ranked result with confidence and its reasoning trace | Samir Patel |
| Explanation Module | `ExplanationBuilder` | Turns each result's trace into plain-language reasons, warnings and a summary | Dipak Mehta |

## Languages, Libraries and Frameworks

The backend is Python 3.11. The reasoning core and the Explanation Module use only the standard library, Flask is the only web dependency, and recordings are converted with the ffmpeg command-line tool rather than a Python audio library, so the backend installs with one `pip install -r requirements.txt`. The interface is TypeScript built with Vite (Table 2).

Table: Table 2. Languages, libraries and tools.

| Part of the system | Language or tool | Version | Used for |
|---|---|---|---|
| Reasoning core, knowledge base loader, Explanation Module | Python, standard library only | 3.11 | Facts, rules, inference, validation, explanation text |
| Backend tests | pytest | 8.3.3 | Unit, API and integration tests |
| Session Controller | Flask (with Werkzeug) | 3.1.3 | HTTP API between the UI and the backend, serving media files |
| Audio Analyzer and Matcher | Python, standard library only (`wave`, `cmath`) | 3.11 | Pitch, loudness, repetition rate and spectral features; nearest-clip matching |
| User Interface | TypeScript with Vite, no UI framework | 5.9, 6.4 | Question, recording and results screens; `MediaRecorder` for recording |
| Reference clips and user recordings | ffmpeg | 6.1 or newer | Trimming clips and converting recordings to 16 kHz mono WAV |
| Report | pandoc, LibreOffice | 3.x, 24.x | Building this document from Markdown, exporting the PDF |

## User Interface

*Author: Sheehan Rahman*

The user interface is a single-page TypeScript web app built with Vite (`frontend/src/`). This page asks the user questions about the noise they are hearing from their vehicle, with descriptions and example audio clips to reference. They then select other identifying information, like when the sound occurs and where it seems to come from. Figure 4 shows these four guided questions from `kb/questions.json` with radio buttons or checkboxes for selection, as well as the three play buttons for listening to the example audio. These are played through one shared audio element, so starting a clip stops the previous one.

An optional fifth step is recording a 5-30 second audio clip through the browser or uploading an audio file. The recording is played back and sent to `/api/match`, and the closest reference sound and its similarity are shown before diagnosing. A recording supports the user's answers without overriding them. If audio matching is not available on the server, this step is replaced by a short message and diagnosis continues with the user's answers. 

Diagnosis requires at least the first question to be answered: a sound must be chosen before clicking Diagnose. After selecting symptoms and clicking Diagnose, the results screen (Figure 5) is shown. In case of a critical diagnosis, this screen prioritizes safety by showing a clear warning above the results suggesting the user stops driving their car. There is also a similar warning message for other scenarios like when CarSense is unable to give a confident diagnosis. Below the warning messages, if one is required, are the results in detail. This shows the likely cause, confidence level, and urgency of the issue. Then, this is followed by cards showing key information: safety to continue driving, repair cost, and part to repair. Below this is a summary of the part and what happens when it is worn down or damaged. At the bottom of the component comes the system's reasoning for its diagnosis and score. After reading results, the user can change answers, with previous choices kept, or start over.

![](screenshots/fig4_questions.png)

*Figure 4. Question screen.*

## Session Controller

*Author: Dipak Mehta*

The Session Controller is a thin Flask app (`backend/app.py`) in front of a `SessionController` class, so the logic can be tested without HTTP. It loads and validates the knowledge base once at startup and exposes four endpoints: `GET /api/questions` returns the questions in the order the UI asks them, `GET /api/clips` returns the 27 reference clips with playable `/media/...` URLs, `POST /api/match` turns a recording into an audio match, and `POST /api/diagnose` returns the full result. The full contract is in `docs/http-api.md`.

`POST /api/diagnose` takes the answers as JSON, or as a form with an optional `recording` file. Every answer is checked against `questions.json` first: an unknown question or option, or a list where one value is expected, returns HTTP 400 with every problem listed, so a bad request never reaches the engine. A recording is written to a temporary folder and converted by ffmpeg to 16 kHz mono 16-bit WAV, cut to 30 seconds, and passed to Kush Patel's `AudioMatcher`, whose `{"sound", "similarity"}` result becomes the audio fact. The response is the engine's output with two additions to each diagnosis: the `part` record (name, description, image and video URLs, cost range) and the `explanation` (Figure 8).

```python
def diagnose(self, answers, audio=None):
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
    return {"diagnoses": diagnoses, "warnings": result["warnings"],
            "warning_details": self.explainer.warnings(result["warnings"]),
            "uncertain": result["uncertain"], "summary": self.explainer.summary(result),
            "answers": answers, "audio": audio}
```

*Figure 8. `SessionController.diagnose`, called by `POST /api/diagnose`.*

Errors are always JSON with an `error` message: 400 for bad input or a file that is not audio, 413 for uploads over 10 MB, and 503 when a recording arrives but the matcher or ffmpeg is not installed. `GET /api/health` reports whether audio matching is available, so the UI can hide the record button instead of failing.

## Audio Analyzer and Matcher

*Author: Kush Patel*

The audio part takes a recording and figures out which car sound it is closest to. It is built only with Python's standard library, so it doesn't need any extra installs (Table 2). `AudioClip` opens the recording, which the Session Controller has already turned into a standard WAV file. `AudioAnalyzer` then looks at the first 10 seconds and measures three main things. The dominant pitch is how high or low the sound mostly is. The loudness is how loud the sound is on average and how much it goes up and down. The repetition rate is how often the sound repeats, like a knock or a tick happening a few times a second, along with how steady that repeating is. It also measures a few extra things about the sound, such as how bright or noisy it is, which helps tell apart sounds like hissing and whining.

`AudioMatcher` measures all 27 reference clips once when the server starts. When a recording comes in, it measures the recording the same way and puts the numbers on the same scale so no single measurement counts more than the others. It then finds the reference clip that is closest to the recording, and that clip's sound type is the answer (Figure 10). It also gives a similarity score from 0 to 1, where 1 means a perfect match.

```python
def rank(self, features: AudioFeatures, exclude: str | None = None):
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

def match(self, wav_path: str | Path) -> dict[str, Any]:
    top = self.rank(self.analyzer.analyze(AudioClip.load(wav_path)))[0]
    return {"sound": top["sound"], "similarity": top["similarity"]}
```

*Figure 10. `AudioMatcher.rank` and `match`, called by the Session Controller for every recording.*

The Session Controller calls `match()` and gets back the closest sound and its similarity score. This becomes the audio fact that meta-rule M2 uses to raise confidence when the recording agrees with the driver's answers. The `exclude` option lets us leave one clip out, which is how we tested each clip against the other 26 in Section 3.4.

## Knowledge Base

[KB owner: what is in `rules.json`, `parts.json` and `questions.json`, how the part images, videos and cost ranges were chosen, and how Himal Patel reviewed the rules. The loader class is described in Section 1.7.]

## Inference Engine and Core Classes

*Author: Samir Patel*

The reasoning core is written in Python 3.11 using only the standard library, so every other module can import it without extra setup. It has seven classes (Table 1). A `Fact` is a small immutable record of a name, a value and a source, where the source is either the user or the audio matcher; audio facts also carry a similarity score between 0 and 1. `WorkingMemory` holds the facts for one session and allows several values under one name, which the multi-select questions (timing and symptoms) need. The Session Controller builds it with one call, `WorkingMemory.from_answers(answers, audio)`. `KnowledgeBase` loads the three JSON files at startup and cross-checks them: every rule's part must exist, every condition value must be a real answer option in `questions.json`, and no IDs may repeat. A typo in the knowledge base stops the server with a message naming the rule, instead of producing a rule that silently never fires.

Each rule is one JSON object (Figure 2). Conditions come in three types: `is` (the fact has this value), `any` (it has at least one of these values) and `not` (it does not have this value). R8 uses all three, and its `not` condition on a sweet smell is what separates a vacuum leak (R8) from a coolant leak (R7). `Rule` also reports which conditions matched and which are missing, which the Explanation Module uses to say why a rule fired or almost fired.

```json
{
  "id": "R8",
  "sound_type": "hissing",
  "certainty": 0.70,
  "conditions": [
    {"fact": "sound", "is": "hissing"},
    {"fact": "location", "any": ["engine_bay", "engine_top", "engine_lower"]},
    {"fact": "symptom", "is": "rough_idle"},
    {"fact": "symptom", "not": "sweet_smell"}
  ],
  "conclusion": {"problem": "Vacuum leak", "part_id": "vacuum_hose",
                 "urgency": "Medium", "safe": "Yes", "cost": "Low"}
}
```

*Figure 2. Rule R8 in `kb/rules.json`.*

The `InferenceEngine` performs single-pass, data-driven (forward) rule matching with conflict resolution by confidence (Figure 3). It checks every rule against working memory once. A rule whose conditions all hold fires with its certainty, which is 0.70 for all twelve rules. A rule that matches only partly scores match ratio × certainty × 0.6 and is kept as an alternative only if that reaches 0.30. The meta-rules then run in order. M2 compares the audio match with each result's sound type: when they agree, confidence rises by 0.25 × similarity, capped at 0.95; when the recording disagrees with the sound the user chose, the result gets a note and its confidence is unchanged, so the audio never overrides the user. The results are ranked by confidence, with ties broken by urgency. M1 puts a `STOP_DRIVING` warning first if any result is Critical, and M3 marks the outcome uncertain and adds `SEE_MECHANIC` when nothing fired or the top confidence is below 0.50. The thresholds are named constants on the class, so they can be tuned with the domain expert without touching the logic.

```python
def condition_holds(cond: dict[str, Any], wm: WorkingMemory) -> bool:
    name = cond["fact"]
    if "is" in cond:
        return wm.has(name, cond["is"])
    if "any" in cond:
        return not wm.values(name).isdisjoint(cond["any"])
    return not wm.has(name, cond["not"])

def run(self, wm: WorkingMemory) -> dict[str, Any]:
    diagnoses = self._evaluate(wm)
    self._apply_m2(diagnoses, wm)
    diagnoses = self._rank(diagnoses)
    warnings: list[str] = []
    self._apply_m1(diagnoses, warnings)
    uncertain = self._apply_m3(diagnoses, warnings)
    return {"diagnoses": diagnoses, "warnings": warnings, "uncertain": uncertain}
```

*Figure 3. Condition matching in `rule.py` and the main loop of `InferenceEngine.run`.*

**How facts, rules and meta-rules interact.** Every answer on the question screen, and the audio match if there is a recording, becomes a fact. Rules read only facts; they never read each other's conclusions, so there is no chaining, and with twelve independent rules one pass is enough. Meta-rules read only the rule results and the audio fact: M2 adjusts confidence, ranking orders the results, and M1 and M3 add warnings. Each `Diagnosis` keeps the conditions it matched, the ones it is missing, and a note from every meta-rule that changed it. The explanation on the results screen therefore comes straight from the engine's own trace rather than being reconstructed afterwards.

## Explanation Module

*Author: Dipak Mehta*

`ExplanationBuilder` writes the text on the results screen from the trace each `Diagnosis` already carries, so the explanation always matches what the engine actually did. For every result it produces a one-line summary (fired or partial, confidence, how many of the rule's conditions matched), one sentence per matched condition under "because", one per missing condition, a rewrite of each meta-rule note, and the urgency, safety and cost advice. Each condition type has its own wording: `is` and `any` read as what the driver said ("You hear it when you brake"), and a `not` condition reads as what the driver did not report ("You did not notice a sweet smell"). When a `not` condition fails, the text says the answer points away from that cause. Answer values are phrased from a small table, with the option label from `questions.json` as a fallback, so a new answer option still gets readable text. The builder also gives the `STOP_DRIVING` and `SEE_MECHANIC` codes a title and advice, and writes one summary line for the whole result. Below is its output for an unclear hissing noise, where R8 is only a partial match:

```
Closest match: Vacuum leak (32% confidence). CarSense is not confident about this.
Vacuum leak is possible (32% confidence). Rule R8 matches 3 of 4 conditions.
  Because: The noise is hissing. It comes from under the hood, the top of the
           engine or the bottom of the engine. You did not notice a sweet smell.
  Missing: You did not report a rough or shaky idle.
  Advice:  Urgency: Medium. Safe to drive: Yes. Repair cost: Low.
See a mechanic: CarSense could not find a confident match for your answers.
```

*Figure 9. Explanation for hissing under the hood with no other symptoms.*

When a recording agrees with the rule's sound, the M2 note becomes "Your recording sounds most like squealing (80% similar), which supports this, so confidence went up by 20%." When it disagrees, the text says the driver's own answer was kept.

## Multimedia Integration

[Team: how text (questions, explanations), images (part photos), video (repair videos), audio (reference clips and the user's recording) and rules come together on the results screen. Each `Diagnosis` carries a `part_id`, and the controller looks up that part's images, video and cost range in the knowledge base.]

# System Integration and Functionality

## Execution Flow

*Author: Dipak Mehta*

Figure 6 shows one session. (1) The UI loads the questions and reference clips from `/api/questions` and `/api/clips`, and the driver answers while playing clips to compare. (2) The driver can record the noise in the browser or upload a file; the controller converts it to 16 kHz mono WAV. (3) The Audio Analyzer extracts pitch, loudness and repetition rate and the Audio Matcher returns the closest of the 27 reference sounds with a similarity score. Without a recording, steps 2 and 3 are skipped. (4) The controller validates the answers and builds a `WorkingMemory` with one fact per answer, plus the audio fact. (5) The engine checks all twelve rules once, keeping fired rules and partial matches of at least 0.30. (6) M2 adjusts confidence using the audio match, the results are ranked, M1 adds Stop driving for any Critical result, and M3 adds See a mechanic when the result is weak. (7) The controller adds each result's part media and explanation, and the UI shows them with the warnings. (8) The response echoes the answers that were used, so the driver can go back, change one and run again.

![](figures/fig6_flow.png)

*Figure 6. Execution flow from user input to results.*

## Data, Rules and Multimedia Interaction

The modules share data only through small, fixed formats documented in `docs/core-api.md` and `docs/http-api.md`. The UI sends answers as option IDs, never display text. The audio modules hand back one dictionary, `{"sound", "similarity"}`, which becomes a single audio fact. The engine reads only facts and returns `Diagnosis` objects that carry their own matched and missing conditions and meta-rule notes (Section 1.7), and the Explanation Module reads only those. Multimedia joins in at the end: each diagnosis names a `part_id`, and the controller looks up that part's image, video and cost range and turns local file paths into `/media/...` URLs. Because the audio match is just another fact that M2 can weigh, the system works without a recording, and a recording can support the driver's answer but never override it.

## Example Runs

Table 7 shows three complete runs through `POST /api/diagnose`, taken from `test_app.py`.

Table: Table 7. Example runs.

| Input | Top result | Confidence | Warnings | What the explanation says |
|---|---|---|---|---|
| Squealing, when braking, wheels; recording matched squealing at 0.80 | R1 Worn brake pads (fired) | 0.90 | none | All 3 conditions match; the recording supports it, +20% |
| Knocking, with engine speed, bottom of the engine | R5 Rod knock (fired) | 0.70 | Stop driving | Critical: have the car towed or inspected before driving |
| Hissing, under the hood, no symptoms | R8 Vacuum leak (partial) | 0.32 | See a mechanic | 3 of 4 conditions; no rough idle reported (Figure 9) |

In the first run the recording raises R1 from 0.70 to 0.90 through M2. In the second, M1 puts Stop driving first because R5 is Critical. In the third, nothing fires, so M3 flags the result as uncertain and the driver is told to see a mechanic. Changing the third run's symptoms to "running hot" makes R7, a coolant leak, fire at 0.70, with R8 kept as a partial alternative.

![](screenshots/fig5_results.png)

*Figure 5. Results screen.*

## Known Limitations

- With every rule at certainty 0.70 and a partial factor of 0.6, a partial match needs at least 72% of its conditions to reach the 0.30 threshold. In practice only R8, which has four conditions, can appear as an alternative; a three-condition rule matching two of three scores 0.28 and is dropped.
- The engine does not chain rules, and all twelve rules share the same certainty instead of values tuned per rule by the expert.
- Only CC0 reference clips were used. Knocking and squealing are real recordings of those faults, but some clicking, ticking and grinding clips are stand-ins (for example a 12 V solenoid for a starter click, and engine idle for lifter tick) because no CC0 recording of the exact fault was available.
- Most of the measurements are averaged over the whole recording, so steady background noise from the engine or road can drown out short sounds like knocks, ticks and clunks.
- There are only three reference clips for each sound, so a recording made in a noisy place or on a different phone may not be close to any of them. The similarity score shows how close the closest clip is, not how likely the answer is to be right.
- The controller keeps no session state between requests: each diagnosis is computed from scratch, which is fast (Table 5) but means there is no history of earlier attempts.
- A recording is limited to 30 seconds and 10 MB and needs ffmpeg on the server. Without the audio matcher or ffmpeg the API still diagnoses from answers but refuses recordings with HTTP 503.
- The interface depends on the backend being running and has no offline mode; if the server cannot be reached it shows an error with a retry button.
- The results screen could give more information about the part, including pictures and videos or references to external articles.

# Testing and Evaluation

## Test Cases

Each module is tested on its own with pytest, and the Session Controller tests then run the real knowledge base, engine and Explanation Module together through Flask's test client, so the API is tested end to end without a browser. The backend has 354 tests, all passing on Python 3.11 (Table 3). The reasoning core accounts for 188 of them. `test_engine.py` has one case per rule that checks the problem, urgency, safe-to-drive advice and cost, plus cases for each meta-rule, partial matches, ties, empty input and unknown answer values. It also compares the two sample responses in the team's API contract field by field, so the controller and UI are built against output the engine really produces.

Table: Table 3. Test cases.

| Test file | What it covers | Tests | Result |
|---|---|---|---|
| `test_fact.py` | Fact creation, immutability, source and similarity checks | 14 | Pass |
| `test_working_memory.py` | Multi-value facts, building from answers, audio match input | 17 | Pass |
| `test_rule.py` | `is`, `any` and `not` conditions, match ratio, malformed rules | 36 | Pass |
| `test_diagnosis.py`, `test_part.py` | Result and part objects, output format | 17 | Pass |
| `test_knowledge_base.py` | Real `kb/` files, every rule can fire, 18 kinds of bad data | 36 | Pass |
| `test_engine.py` | All 12 rules, M1 to M3, partials, ties, edge cases | 38 | Pass |
| `test_clips.py` | 27 reference clips: count, format, credits, license | 30 | Pass |
| `test_audio_analyzer.py`, `test_audio_matcher.py` | Features of synthetic tones, noise and clicks; all 27 clips; matching, ranking, leave-one-out above chance; a recording through the API | 70 | Pass |
| `test_explanation.py` | Wording of every condition type and answer, meta-rule notes, warnings, summaries, every rule's explanation | 34 | Pass |
| `test_app.py` | All endpoints, the two API examples, part and explanation in each result, 22 kinds of bad input, recording conversion, upload limits, missing matcher or ffmpeg, part details | 62 | Pass |
| Manual UI checklist | All questions load, single and multi selections work, example clips play, Diagnose button blocked without an answer to Q1, recording and upload work, critical warnings shown above results, results render with likely causes and confidence scores, Change answers button keeps selections, Start over button removes selections | 9 | Pass |

## Inference Output

Figure 7 is an excerpt of the engine test log; the full log is in `report/logs/engine_tests.txt`.

```
tests/test_engine.py::test_each_rule[R1] PASSED                [  2%]
tests/test_engine.py::test_each_rule[R5] PASSED                [ 13%]
tests/test_engine.py::test_each_rule[R12] PASSED               [ 31%]
tests/test_engine.py::test_m1_stop_driving_first PASSED        [ 36%]
tests/test_engine.py::test_m1_comes_before_m3 PASSED           [ 42%]
tests/test_engine.py::test_m2_boost PASSED                     [ 44%]
tests/test_engine.py::test_m2_cap PASSED                       [ 50%]
tests/test_engine.py::test_m2_disagreement PASSED              [ 55%]
tests/test_engine.py::test_m3_no_match PASSED                  [ 63%]
tests/test_engine.py::test_partial_listed_as_alternative PASSED [ 71%]
tests/test_engine.py::test_r7_vs_r8_by_symptoms PASSED         [ 76%]
tests/test_engine.py::test_core_api_example_2 PASSED           [100%]
============================= 38 passed in 0.11s ==============
```

*Figure 7. Excerpt of the inference engine test log.*

[Testing owner: add screenshots or logs from the other modules showing correct output.]

## Performance

[Testing owner: one sentence introducing Table 5, plus the rows for the other modules.]

The inference engine averages about 0.1 ms per diagnosis on a laptop (100 runs per scenario, each building working memory and calling `run()`), so reasoning adds no noticeable delay to a request. Loading and validating the knowledge base takes about 1 ms and happens once at startup. The full timing output is in `report/logs/engine_timing.txt`.

Table: Table 5. Performance timings.

| Operation | Average time | Notes |
|---|---|---|
| `InferenceEngine.run`, rule fires with audio match | 0.09 ms | R1 boosted by M2 |
| `InferenceEngine.run`, Critical result | 0.09 ms | R5 with Stop driving warning |
| `InferenceEngine.run`, fired plus partial | 0.09 ms | R7 fired, R8 partial |
| `InferenceEngine.run`, no match | 0.09 ms | Uncertain, see a mechanic |
| Knowledge base load and validate | 1.3 ms | Once at startup |
| Audio feature extraction, one 4-5 s clip | 160 ms | Pure Python FFT; recordings are analyzed on their first 10 s |
| Matching features against 26 clips | 0.05 ms | From the leave-one-out run |
| `POST /api/diagnose`, answers to full response | 0.35 ms | Average of 4 scenarios, Flask test client |
| `POST /api/diagnose` with a 4 s recording | 56 ms | Upload and ffmpeg conversion; matcher time not included |

## Audio Matching Accuracy

To test the matcher, we took each of the 27 reference clips out one at a time and checked whether the other 26 matched it to the right sound (Table 4). It got the right sound for 9 of 27 clips, which is 33% compared with 11% from random guessing, and the right sound was in its top three picks almost half the time. The full results are in `report/logs/audio_eval.txt`.

Hissing was matched correctly every time because it sounds like steady noise, which is very different from the other sounds. Squealing, clicking and humming were right 2/3 times. Knocking, ticking, clunking and whining were the hardest and often got mixed up with each other. These clips all have a steady engine sound in the background, and since most of our measurements are averaged over the whole clip, that background sound covers up the short knocks and ticks that make them different. Some of the clips are also stand-ins rather than real recordings of that problem, and with only 2 other clips of each sound to compare against, 1 unusual clip can throw off the match.

Because of this, the audio match only supports the driver's answers and never replaces them. If it agrees, confidence goes up, and if it disagrees, the system just adds a note (Section 3.5).

Table: Table 4. Audio matching accuracy (leave-one-out).

| Sound type | Correct | Total | Accuracy |
|---|---|---|---|
| Squealing | 2 | 3 | 67% |
| Grinding | 0 | 3 | 0% |
| Clicking | 2 | 3 | 67% |
| Knocking | 0 | 3 | 0% |
| Ticking | 0 | 3 | 0% |
| Hissing | 3 | 3 | 100% |
| Humming | 2 | 3 | 67% |
| Clunking | 0 | 3 | 0% |
| Whining | 0 | 3 | 0% |
| **All** | **9** | **27** | **33%** (chance 11%; correct sound in the top 3: 48%) |

## Robustness and User Interaction

Bad input is rejected at the controller before it reaches the engine. Unknown questions or options, a list where one answer is expected, a similarity outside 0 to 1, and malformed JSON all return HTTP 400 with every problem listed in one response, so the UI can show them together. Missing and blank answers are allowed: with no answers at all the engine returns no diagnosis, M3 marks the result uncertain and the driver is told to see a mechanic. Diagnosis never depends on a recording. A file that is not audio, an empty file or one shorter than half a second returns 400 with a plain message; a file over 10 MB returns 413; a long recording is cut to 30 seconds. A recording that disagrees with the driver's chosen sound only adds a note, and an audio match with no answers produces no diagnosis, so a noisy recording cannot cause a wrong result on its own. All of these cases are in `test_app.py`.

User trials were conducted with each run testing a different scenario pointing to a different diagnosis, with varying urgencies and confidence levels. These trials showed that the app's flow works as intended, and has an intuitive UI/UX to make it simple for user's to navigate and receive a diagnosis given their car's symptoms.

[Samir: Himal Patel's review of the reference clips.]

# Results

All 354 backend tests pass (Table 6). Each of the twelve rules fires on its own scenario, each meta-rule behaves as designed, and the API returns the documented format with part details and an explanation for every result. A full diagnosis takes about 0.35 ms through the API, and a 4-second recording adds about 56 ms for upload and conversion plus about 160 ms to analyze it, so the system responds instantly from the driver's point of view.

Table: Table 6. Summary of test results.

| Area | Tests or trials | Passed | Key number |
|---|---|---|---|
| Backend core (reasoning and knowledge base) | 188 | 188 | 0.1 ms per diagnosis |
| Session Controller and Explanation Module | 96 | 96 | 0.35 ms per request |
| Audio Analyzer and Matcher | 70 tests; 27 clips left out in turn | 70 tests; 9 of 27 clips | 33% leave-one-out accuracy (chance 11%) |
| User interface | 9-item manual test checklist | 9 | |

# Discussion and Improvements

## Strengths

- Every diagnosis is explained from the engine's own trace, so the text on screen always matches the reasoning, including why a likely cause was only a partial match.
- The knowledge base is cross-checked at startup and every request is validated against it, so typos and bad input fail with a clear message instead of a silently wrong answer.
- Audio supports the driver's answers but never overrides them, and the system still works fully without a recording.
- Each module has a small, documented interface and its own tests, which let five people build in parallel and made the API easy to test end to end.

## Weaknesses

- The rules use one shared certainty and no chaining, so confidence numbers are coarse and few near matches appear as alternatives (Section 2.4).
- Several reference clips are stand-ins rather than recordings of the actual fault, which limits how much the audio match can be trusted.
- The system only knows twelve problems; anything outside them ends with "see a mechanic".

## Next Steps

- Tune the certainty of each rule and the partial-match threshold with Himal Patel, so that more near matches appear as alternatives.
- Replace stand-in reference clips with real recordings of each fault, ideally recorded with Himal Patel on cars in his shop.
- Let the driver answer follow-up questions when only a partial match is found, for example asking about a rough idle when R8 is missing that condition.
- Save past sessions so a driver or mechanic can compare results over time.
- Deploy the backend and UI together so the system can be used from a phone in the car.

# Appendix A: Code Listings {-}

[Team: key code listings. Samir: full `inference_engine.py` and `rule.py`. Other owners: their main classes.]

**Session Controller and Explanation Module (Dipak Mehta).** Full source: `backend/app.py`, `backend/carsense/controller/session_controller.py`, `backend/carsense/controller/recording.py` and `backend/carsense/explanation/explanation_builder.py`.

```python
def convert_to_wav(data: bytes, out_dir: Path, ffmpeg: str = "ffmpeg") -> Path:
    if not data:
        raise RecordingError("the recording is empty")
    exe = find_ffmpeg(ffmpeg)
    src, dst = out_dir / "upload.bin", out_dir / "recording.wav"
    src.write_bytes(data)
    cmd = [exe, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
           "-vn", "-ac", "1", "-ar", "16000", "-sample_fmt", "s16", "-t", "30", str(dst)]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if result.returncode != 0 or not dst.exists():
        raise RecordingError("the file is not a recording ffmpeg can read")
    ...

def explain(self, d: Diagnosis) -> dict[str, Any]:
    total = len(d.matched) + len(d.missing)
    pct = _pct(d.confidence)
    if d.kind == "fired":
        summary = (f"{d.problem} ({pct} confidence). All {total} conditions of rule "
                   f"{d.rule_id} match your answers.")
    else:
        summary = (f"{d.problem} is possible ({pct} confidence). Rule {d.rule_id} matches "
                   f"{len(d.matched)} of {total} conditions.")
    return {
        "summary": summary,
        "because": [f"{t[0].upper()}{t[1:]}." for t in map(self.condition_text, d.matched)],
        "missing": [f"{t[0].upper()}{t[1:]}." for t in map(self.missing_text, d.missing)],
        "notes": [self.note_text(n) for n in d.notes],
        "advice": f"Urgency: {d.urgency}. Safe to drive: {d.safe}. Repair cost: {d.cost}.",
    }
```

**Audio Analyzer and Matcher (Kush Patel).** Full source: `backend/carsense/audio/audio_clip.py`, `backend/carsense/audio/audio_analyzer.py`, and `backend/carsense/audio/audio_matcher.py`.

```python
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
    ...

def feature_vector(f: AudioFeatures) -> list[float]:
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
```

# Appendix B: Full Test Table {-}

[Testing owner: the full list of test cases for every module. The backend list can be copied from `report/logs/test_results.txt`.]

# Appendix C: Media Credits {-}

All reference clips come from Freesound and are released under CC0 1.0. Each is a 4 to 5 second excerpt of the owner's preview, converted to 16 kHz mono WAV and peak normalized.

| Clip | Owner | Original title | Freesound ID |
|---|---|---|---|
| squealing_1 | WavJunction.com | Car Brakes sqeak screech squeal stop.wav | 456764 |
| squealing_2 | timpet55 | Bus Stopping with squeaky brakes.wav | 706273 |
| squealing_3 | Star142857 | Car with Belt Squeeling.mp3 | 608747 |
| grinding_1 | stib | disc brake.wav | 494321 |
| grinding_2 | nissse | 1983 Volvo 245 starter engagement failure + successful start | 322974 |
| grinding_3 | Ev-Dawg | Metal Grinding Very Slow | 336001 |
| clicking_1 | shdwtek | 12 Volt Solenoid Clicks | 679204 |
| clicking_2 | tt_runscript | Contactor/motor overload relay noises | 807384 |
| clicking_3 | greatsoundstube | ignition turn car start.wav | 629313 |
| knocking_1 | jlstaples | engine-knock.aif | 535073 |
| knocking_2 | craigsmith | S41-23 Car bearing knocking; bad auto engine; loop.wav | 675725 |
| knocking_3 | craigsmith | S41-27 Bad car engine bearings clunking.wav | 675724 |
| ticking_1 | greatsoundstube | car engine under bonnet.wav | 628539 |
| ticking_2 | C-V | Diesel idle 2.wav | 565597 |
| ticking_3 | RichieMcMullen | engine_idle_loop_2.wav | 386792 |
| hissing_1 | henrikcederblad | FOL-gas-leak-01.wav | 615668 |
| hissing_2 | JohanHauskater | gas_leak_3_samples | 855703 |
| hissing_3 | brunoboselli | Air (or steam) pressure release | 457294 |
| humming_1 | ViveleVent | Tire noise on the highway | 817389 |
| humming_2 | gecop | Highway drive interior | 521766 |
| humming_3 | jc144940 | Car Interior Driving Down Road.aiff | 179121 |
| clunking_1 | Breviceps | Passing car + road bump | 508170 |
| clunking_2 | menfa | car_speedbump_tacoya_bar_y_taqueria | 837875 |
| clunking_3 | buddhafish | Interior Prius driving rough road w rattles.wav | 327718 |
| whining_1 | mickyman5000 | JCB_Hydraulic_Power_Steering.wav | 340686 |
| whining_2 | SoundsofTheMachine | Motors_Hydraulic_Handycap_Ramp | 784981 |
| whining_3 | buddhafish | Interior Prius drive w accelerate.wav | 327721 |

Each clip's page is at `https://freesound.org/s/<Freesound ID>/`.

[KB owner: credits for part images and videos.]
