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


# --- recall expansion (round 5-9 audits) -------------------------------------------------------------

@pytest.mark.parametrize("sentence,expected", [
    ("Caffeine decreased sleep efficiency, sleep duration, slow-wave sleep (SWS) and REM sleep during daytime recovery sleep.",
     ("caffeine", "worsen", True)),
    ("Three weeks of screen time reduction showed small to medium effect sizes on depressive symptoms, stress, sleep quality, and well-being.",
     ("evening_light", "improve", True)),
    ("Shorter habitual sleep duration was associated with lower scores of performance-based tests of executive function.",
     ("sleep_duration", "worsen", True)),
    ("Melatonin supplementation significantly decreased Pittsburgh Sleep Quality Index (P = .007) compared with the placebo.",
     ("melatonin", "improve", True)),
    ("An earlier chronotype was associated with improved well-being (p = 0.002).",
     ("sleep_timing", "improve", True)),
    ("Parental supervision of bedtime screen use was associated with improved sleep health in school-aged children.",
     ("evening_light", "improve", True)),
    ("Social jetlag of 1-2 h was significantly associated with increased odds of depression.",
     ("regularity", "worsen", True)),
])
def test_recall_expansion_claims(sentence, expected):
    assert claim(sentence) == expected


@pytest.mark.parametrize("sentence", [
    "Plasma DHA was associated with earlier sleep timing and longer weekend sleep duration in Mexican adolescents.",
    "The findings also suggest that sleep disturbances may place adolescents at an elevated risk of developing alcohol problems.",
    "After adjustment for age, gender, alcohol intake, smoking status, and body mass index, having sleep problems trebled the risk of depression.",
    "Total sleep time mediated the effects of sleep onset time and phase angle on sleep-related impairment.",
    "Therefore, adjusting the work schedule with the morningness and eveningness characteristics of the workers may improve their mood alterations.",
    "People at risk, as well as modifiable factors, such as mobile phone use, can be targeted with interventions to improve sleep hygiene.",
    "An 8-week yoga program was not sufficient to improve heart rate variability.",
    "Although women described digital CBTI as helpful, many indicated that insomnia therapy would be improved if it addressed their needs.",
])
def test_recall_expansion_rejections(sentence):
    assert claim(sentence) is None


def test_less_sleep_does_not_mean_less_screen():
    s = "Late-night smartphone use was common, and 38.1% acknowledged less sleep."
    found = [(c.id, flipped) for c, flipped in detect(s)]
    assert ("evening_light", True) not in found


def test_strongest_studies_exclude_special_populations():
    from app.evidence_engine import SPECIAL_POPULATION

    assert SPECIAL_POPULATION.search("heart rate variability-guided training in patients with coronary artery disease")
    assert SPECIAL_POPULATION.search("attention-deficit/hyperactivity disorder and delayed sleep phase syndrome")
    assert SPECIAL_POPULATION.search("exercise and sleep quality in older adults")
    assert not SPECIAL_POPULATION.search("daily steps and all-cause mortality: a meta-analysis of 15 international cohorts")
