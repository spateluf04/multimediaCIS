from __future__ import annotations

import re
from typing import Any

from carsense.knowledge.knowledge_base import KnowledgeBase
from carsense.reasoning.diagnosis import Diagnosis

# How each answer reads inside a sentence. Values not listed here fall back to
# the option label from questions.json, so new options still get some text.
PHRASES: dict[str, dict[str, str]] = {
    "timing": {
        "braking": "when you brake",
        "turning": "when the car is turning",
        "steering": "when you turn the steering wheel",
        "starting": "when you start the car",
        "accelerating": "when you accelerate",
        "idling": "while the engine idles",
        "over_bumps": "when you go over bumps",
        "with_engine_speed": "in time with the engine speed",
        "with_vehicle_speed": "more loudly the faster you drive",
    },
    "location": {
        "wheels": "the wheels",
        "engine_bay": "under the hood",
        "engine_top": "the top of the engine",
        "engine_lower": "the bottom of the engine",
        "underneath": "underneath the car",
    },
    "symptom": {
        "sweet_smell": "a sweet smell",
        "running_hot": "the engine running hot",
        "rough_idle": "a rough or shaky idle",
        "wont_start": "the engine not turning over",
        "warning_light": "a dashboard warning light",
        "vibration": "vibration",
    },
}

WARNINGS: dict[str, tuple[str, str]] = {
    "STOP_DRIVING": (
        "Stop driving",
        "At least one likely cause is critical. Driving on it could badly damage the "
        "engine. Have the car towed or inspected before you drive it again.",
    ),
    "SEE_MECHANIC": (
        "See a mechanic",
        "CarSense could not find a confident match for your answers. A mechanic should "
        "listen to the car in person.",
    ),
}

_M2_BOOST = re.compile(r"confidence \+([0-9.]+)")


def _pct(confidence: float) -> str:
    # Round like Diagnosis.to_dict so the text matches the number the UI shows.
    return f"{round(confidence, 3):.0%}"


def _join(items: list[str], word: str = "or") -> str:
    if len(items) <= 1:
        return "".join(items)
    return f"{', '.join(items[:-1])} {word} {items[-1]}"


class ExplanationBuilder:
    """Turns the engine's trace into plain-language text for the results screen.

    Everything comes from the Diagnosis itself: the conditions it matched, the
    ones it is missing, and the notes the meta-rules left on it.
    """

    def __init__(self, kb: KnowledgeBase) -> None:
        self._labels = {
            q["id"]: {o["id"]: o["label"] for o in q.get("options", [])}
            for q in kb.questions()
        }

    def value_text(self, fact: str, value: str) -> str:
        phrase = PHRASES.get(fact, {}).get(value)
        if phrase:
            return phrase
        label = self._labels.get(fact, {}).get(value, value.replace("_", " "))
        return label[0].lower() + label[1:] if label else value

    def condition_text(self, cond: dict[str, Any]) -> str:
        """One condition as it reads when it holds, e.g. 'you hear it when you brake'."""
        fact = cond["fact"]
        if "not" in cond:
            return f"you did not notice {self.value_text(fact, cond['not'])}"
        values = cond["any"] if "any" in cond else [cond["is"]]
        text = _join([self.value_text(fact, v) for v in values])
        if fact == "sound":
            return f"the noise is {text}"
        if fact == "timing":
            return f"you hear it {text}"
        if fact == "location":
            return f"it comes from {text}"
        if fact == "symptom":
            return f"you noticed {text}"
        return f"{fact.replace('_', ' ')} is {text}"

    def missing_text(self, cond: dict[str, Any]) -> str:
        """A condition that did not hold, phrased as what was not reported."""
        fact = cond["fact"]
        if "not" in cond:
            return f"you noticed {self.value_text(fact, cond['not'])}, which points away from this"
        values = cond["any"] if "any" in cond else [cond["is"]]
        text = _join([self.value_text(fact, v) for v in values])
        if fact == "sound":
            return f"the noise was not described as {text}"
        if fact == "timing":
            return f"you did not say you hear it {text}"
        if fact == "location":
            return f"you did not say it comes from {text}"
        if fact == "symptom":
            return f"you did not report {text}"
        return f"{fact.replace('_', ' ')} is not {text}"

    def note_text(self, note: str) -> str:
        """Rewrite an engine meta-rule note for a driver."""
        m = re.match(r"M2: audio match \((\w+), ([0-9.]+)\) (agrees|disagrees)", note)
        if not m:
            return note
        sound, similarity, verdict = m.group(1), float(m.group(2)), m.group(3)
        heard = f"Your recording sounds most like {sound} ({similarity:.0%} similar)"
        if verdict == "agrees":
            boost = _M2_BOOST.search(note)
            added = f" by {float(boost.group(1)):.0%}" if boost else ""
            return f"{heard}, which supports this, so confidence went up{added}."
        return (f"{heard}, which is not the sound you picked. Your answer was kept and "
                f"confidence is unchanged.")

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

    def warnings(self, codes: list[str]) -> list[dict[str, str]]:
        out = []
        for code in codes:
            title, text = WARNINGS.get(code, (code.replace("_", " ").title(), ""))
            out.append({"code": code, "title": title, "text": text})
        return out

    def summary(self, result: dict[str, Any]) -> str:
        """One or two sentences for the top of the results screen."""
        diagnoses: list[Diagnosis] = result["diagnoses"]
        if not diagnoses:
            return ("None of CarSense's rules match your answers closely enough to suggest a "
                    "cause. Try changing an answer, or have a mechanic take a look.")
        top = diagnoses[0]
        if result.get("uncertain"):
            text = (f"Closest match: {top.problem} ({_pct(top.confidence)} confidence). "
                    f"CarSense is not confident about this.")
        else:
            text = f"Most likely cause: {top.problem} ({_pct(top.confidence)} confidence)."
        others = len(diagnoses) - 1
        if others:
            text += (f" {others} other possible cause{'s are' if others > 1 else ' is'} "
                     f"listed below.")
        return text
