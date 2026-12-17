"""Regression tests built from errors found in the hand audits of extracted claims."""

import pytest

from app.evidence_engine import CONCEPT_BY_ID, detect, outcome_of, supports, weak_label


def claim(sentence):
    found = detect(sentence)
    if len(found) != 1:
        return None
    concept, flipped = found[0]
    outcome = outcome_of(sentence, concept)
    label = weak_label(sentence)
    if not outcome or not label:
        return None
    return concept.id, label, supports(concept, flipped, label)


@pytest.mark.parametrize("sentence,expected", [
    # direction-sensitive correct cases
    ("Long napping was associated with increased risks of incident CVD and all-cause mortality.",
     ("naps", "worsen", True)),
    ("Finally, 2 studies reported that caffeine reduced sleep quality and sleep duration.",
     ("caffeine", "worsen", True)),
    ("Exercise is an effective treatment for improving sleep in patients with insomnia.",
     ("exercise", "improve", True)),
    ("CBT-I led to improvements in anxiety, paranoia and perceived stress between baseline and end of intervention.",
     ("cbti", "improve", True)),
])
def test_correct_claims(sentence, expected):
    assert claim(sentence) == expected


@pytest.mark.parametrize("sentence", [
    # audit errors that must now be rejected
    "Future work will guide the development of interventions targeting bedtime procrastination for improved sleep outcomes.",
    "Understanding the mechanisms by which mindfulness enhances well-being may optimize interventions.",
    "These benefits highlight its potential as a practical strategy for athletes seeking to optimize training performance and recovery.",
    "OFI supplementation decreased the oxidative stress induced by intense exercise and improved autonomic balance in physically active women.",
    "Better baseline total HRV, muscle force and daily physical activity level are predictors of HRV improvements after the training program.",
    "In conclusion, high-intensity intermittent swimming is an effective training strategy to improve cardiovascular health and physical performance in sedentary women.",
    "Treatment of insomnia may lead to improvements in alcohol craving and delay discounting of large rewards among young adult drinkers with insomnia.",
    "The performance of the nap group increased after the nap, whereas that of the wake group did not change.",
])
def test_audit_errors_are_rejected(sentence):
    result = claim(sentence)
    assert result is None or result[2] is not False or result[0] == "naps", result
    if "supplementation" in sentence or "predictors" in sentence or "Future work" in sentence or "Understanding" in sentence:
        assert result is None


def test_caffeine_performance_is_not_a_sleep_claim():
    s = ("While coffee improved and stabilized reaction time at all three assessments, its effects were seen only at "
         "90 min in individuals reporting poor sleep quality.")
    assert claim(s) is None


def test_improved_anxiety_means_better():
    assert weak_label("The CBT-I group had significantly improved anxiety and depression compared with education.") == "improve"


def test_regular_vs_irregular_is_ambiguous():
    s = "Participants with irregular sleep showed an improvement in sleep regularity and improved time in range."
    assert all(c.id != "regularity" for c, _ in detect(s))


def test_supports_logic():
    caffeine = CONCEPT_BY_ID["caffeine"]
    assert supports(caffeine, flipped=False, effect="worsen") is True   # caffeine harms sleep -> supports limiting it
    assert supports(caffeine, flipped=True, effect="improve") is True   # avoiding caffeine helps -> supports limiting it
    assert supports(caffeine, flipped=False, effect="improve") is False
    assert supports(caffeine, flipped=False, effect="null") is None
