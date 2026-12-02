import pytest
from conftest import KB_DIR

from carsense.explanation.explanation_builder import PHRASES, WARNINGS, ExplanationBuilder
from carsense.knowledge.knowledge_base import KnowledgeBase
from carsense.reasoning.diagnosis import Diagnosis
from carsense.reasoning.inference_engine import InferenceEngine
from carsense.reasoning.working_memory import WorkingMemory


@pytest.fixture(scope="module")
def kb():
    return KnowledgeBase.load(KB_DIR)


@pytest.fixture(scope="module")
def builder(kb):
    return ExplanationBuilder(kb)


@pytest.fixture(scope="module")
def engine(kb):
    return InferenceEngine(kb)


def run(engine, audio=None, **answers):
    return engine.run(WorkingMemory.from_answers(answers, audio))


def make(kind="fired", matched=None, missing=None, notes=None, confidence=0.7):
    d = Diagnosis("R1", "Worn brake pads", "brake_pads", "Medium", "Yes, but repair soon",
                  "Low", confidence, kind, matched or [], missing or [])
    d.notes = list(notes or [])
    return d


# Condition phrasing

@pytest.mark.parametrize("cond, text", [
    ({"fact": "sound", "is": "squealing"}, "the noise is squealing"),
    ({"fact": "timing", "is": "braking"}, "you hear it when you brake"),
    ({"fact": "timing", "any": ["starting", "accelerating"]},
     "you hear it when you start the car or when you accelerate"),
    ({"fact": "location", "is": "wheels"}, "it comes from the wheels"),
    ({"fact": "location", "any": ["engine_bay", "engine_top", "engine_lower"]},
     "it comes from under the hood, the top of the engine or the bottom of the engine"),
    ({"fact": "symptom", "is": "rough_idle"}, "you noticed a rough or shaky idle"),
    ({"fact": "symptom", "any": ["sweet_smell", "running_hot"]},
     "you noticed a sweet smell or the engine running hot"),
    ({"fact": "symptom", "not": "sweet_smell"}, "you did not notice a sweet smell"),
])
def test_condition_text(builder, cond, text):
    assert builder.condition_text(cond) == text


@pytest.mark.parametrize("cond, text", [
    ({"fact": "sound", "is": "grinding"}, "the noise was not described as grinding"),
    ({"fact": "timing", "is": "braking"}, "you did not say you hear it when you brake"),
    ({"fact": "location", "is": "wheels"}, "you did not say it comes from the wheels"),
    ({"fact": "symptom", "is": "rough_idle"}, "you did not report a rough or shaky idle"),
    ({"fact": "symptom", "not": "sweet_smell"},
     "you noticed a sweet smell, which points away from this"),
])
def test_missing_text(builder, cond, text):
    assert builder.missing_text(cond) == text


def test_every_option_has_a_phrase_or_label(kb, builder):
    for q in kb.questions():
        for opt in q["options"]:
            text = builder.value_text(q["id"], opt["id"])
            assert text and "_" not in text


def test_phrase_tables_only_use_real_options(kb):
    for fact, phrases in PHRASES.items():
        assert set(phrases) <= kb.options(fact)


def test_unknown_value_falls_back_to_readable_text(builder):
    assert builder.value_text("timing", "towing_a_trailer") == "towing a trailer"
    assert builder.value_text("weather", "rain") == "rain"


def test_unknown_fact_still_reads(builder):
    assert builder.condition_text({"fact": "road_type", "is": "gravel"}) == "road type is gravel"
    assert builder.missing_text({"fact": "road_type", "is": "gravel"}) == "road type is not gravel"


# Meta-rule notes

def test_m2_agree_note(builder):
    text = builder.note_text("M2: audio match (squealing, 0.80) agrees, confidence +0.20")
    assert text == ("Your recording sounds most like squealing (80% similar), which supports "
                    "this, so confidence went up by 20%.")


def test_m2_disagree_note(builder):
    text = builder.note_text(
        "M2: audio match (humming, 0.60) disagrees with the chosen sound, confidence unchanged")
    assert "humming (60% similar)" in text
    assert "not the sound you picked" in text
    assert "unchanged" in text


def test_unknown_note_passed_through(builder):
    assert builder.note_text("M9: something new") == "M9: something new"


# Whole diagnoses

def test_explain_fired(builder):
    d = make(matched=[{"fact": "sound", "is": "squealing"}, {"fact": "timing", "is": "braking"},
                      {"fact": "location", "is": "wheels"}])
    e = builder.explain(d)
    assert e["summary"] == ("Worn brake pads (70% confidence). All 3 conditions of rule R1 "
                            "match your answers.")
    assert e["because"] == ["The noise is squealing.", "You hear it when you brake.",
                            "It comes from the wheels."]
    assert e["missing"] == []
    assert e["advice"] == "Urgency: Medium. Safe to drive: Yes, but repair soon. Repair cost: Low."


def test_explain_partial(builder):
    d = make(kind="partial", confidence=0.315,
             matched=[{"fact": "sound", "is": "squealing"}, {"fact": "location", "is": "wheels"}],
             missing=[{"fact": "timing", "is": "braking"}])
    e = builder.explain(d)
    assert e["summary"].startswith("Worn brake pads is possible (32% confidence).")
    assert "matches 2 of 3 conditions" in e["summary"]
    assert e["missing"] == ["You did not say you hear it when you brake."]


def test_explain_keys_are_stable(builder):
    assert set(builder.explain(make())) == {"summary", "because", "missing", "notes", "advice"}


def test_every_rule_explains_when_fired(kb, builder, engine):
    from test_engine import CASES
    for rule_id, answers, *_ in CASES:
        top = engine.run(WorkingMemory.from_answers(answers))["diagnoses"][0]
        e = builder.explain(top)
        assert top.rule_id == rule_id
        assert len(e["because"]) == len(kb_rule(kb, rule_id).conditions)
        assert all(s[0].isupper() and s.endswith(".") for s in e["because"])


def kb_rule(kb, rule_id):
    return next(r for r in kb.rules() if r.id == rule_id)


def test_engine_trace_r8_partial(builder, engine):
    result = run(engine, sound="hissing", location="engine_bay")
    e = builder.explain(result["diagnoses"][0])
    assert "You did not notice a sweet smell." in e["because"]
    assert e["missing"] == ["You did not report a rough or shaky idle."]


def test_engine_trace_sweet_smell_points_away_from_r8(builder, engine):
    result = run(engine, sound="hissing", location="engine_bay",
                 symptom=["sweet_smell", "rough_idle"])
    r8 = next(d for d in result["diagnoses"] if d.rule_id == "R8")
    assert builder.explain(r8)["missing"] == [
        "You noticed a sweet smell, which points away from this."]


def test_engine_trace_audio_boost(builder, engine):
    result = run(engine, {"sound": "squealing", "similarity": 0.8},
                 sound="squealing", timing=["braking"], location="wheels")
    e = builder.explain(result["diagnoses"][0])
    assert e["summary"].startswith("Worn brake pads (90% confidence)")
    assert e["notes"] == ["Your recording sounds most like squealing (80% similar), which "
                          "supports this, so confidence went up by 20%."]


# Warnings and summary

def test_warnings_in_order(builder):
    out = builder.warnings(["STOP_DRIVING", "SEE_MECHANIC"])
    assert [w["code"] for w in out] == ["STOP_DRIVING", "SEE_MECHANIC"]
    assert out[0]["title"] == "Stop driving"
    assert out[1]["title"] == "See a mechanic"
    assert all(w["text"] for w in out)


def test_every_engine_warning_has_text():
    from carsense.reasoning.inference_engine import SEE_MECHANIC, STOP_DRIVING
    assert {STOP_DRIVING, SEE_MECHANIC} <= set(WARNINGS)


def test_unknown_warning_code(builder):
    assert builder.warnings(["CHECK_OIL"]) == [{"code": "CHECK_OIL", "title": "Check Oil",
                                                "text": ""}]


def test_summary_confident(builder, engine):
    result = run(engine, sound="knocking", timing=["with_engine_speed"], location="engine_lower")
    assert builder.summary(result) == (
        "Most likely cause: Rod knock (serious internal engine wear) (70% confidence).")


def test_summary_with_alternative(builder, engine):
    result = run(engine, sound="hissing", location="engine_bay", symptom=["running_hot"])
    assert builder.summary(result) == ("Most likely cause: Coolant leak (70% confidence). "
                                       "1 other possible cause is listed below.")


def test_summary_uncertain(builder, engine):
    result = run(engine, sound="hissing", location="engine_bay")
    assert builder.summary(result).startswith("Closest match: Vacuum leak (32% confidence).")
    assert "not confident" in builder.summary(result)


def test_summary_nothing_matched(builder, engine):
    assert builder.summary(run(engine)).startswith("None of CarSense's rules match")
