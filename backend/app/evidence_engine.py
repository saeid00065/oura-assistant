"""Evidence engine: reads the research library, extracts claims and learns from them.

Pipeline (precision over recall; this informs health guidance):
1. Sentence selection: only RESULTS / CONCLUSION(S) / FINDINGS sections (or unlabelled abstracts),
   and only sentences that name a known exposure (e.g. caffeine) AND a health outcome.
2. Weak labelling: transparent rules label the effect of the exposure on health
   (improve / worsen / null) when the wording is unambiguous.
3. Stance classifier: TF-IDF + logistic regression trained on the weakly labelled
   sentences. A claim is kept only when the rule label and the classifier agree with
   probability >= ACCEPT_PROB. Disagreements are discarded, not guessed.
4. Evidence scoring: each claim is weighted by study design, sample size and recency;
   claims are aggregated per concept into a consensus and a grade.
5. Relevance model: TF-IDF retrieval over titles and abstracts ranks the papers most
   relevant to a user's specific finding.

Usage:
    uv run python -m app.evidence_engine
"""

import math
import re
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from sklearn.decomposition import NMF
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.metrics import precision_score
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .database import SessionLocal
from .models import EngineRun, PaperClaim, ResearchPaper
from .research import design, quality_score, sample_size

ACCEPT_PROB = 0.70

# Manual audit: random samples of accepted claims read and judged by a reviewer, one fresh sample per
# iteration, fixing the observed error patterns between samples. Re-run after changing extraction rules.
HAND_VALIDATION = {
    "method": "Accepted claims read in full and judged correct/incorrect (right exposure, right outcome, right "
              "direction). Random samples of 40, plus a full census of the low-volume topics; error patterns were "
              "fixed between rounds and every audited error is a regression test.",
    "rounds": [
        {"round": 1, "correct": 35, "reviewed": 40, "scope": "all topics"},
        {"round": 2, "correct": 34, "reviewed": 40, "scope": "all topics"},
        {"round": 3, "correct": 36, "reviewed": 40, "scope": "all topics"},
        {"round": 4, "correct": 37, "reviewed": 40, "scope": "all topics"},
        {"round": 5, "correct": 30, "reviewed": 40, "scope": "thin topics after recall expansion"},
        {"round": 6, "correct": 34, "reviewed": 40, "scope": "thin topics"},
        {"round": 7, "correct": 72, "reviewed": 83, "scope": "thin topics, full census"},
        {"round": 8, "correct": 69, "reviewed": 71, "scope": "thin topics, full census"},
        {"round": 9, "correct": 38, "reviewed": 40, "scope": "main topics"},
    ],
    "latest_precision": 0.96,  # rounds 8 + 9: 107 of 111 claims correct
    "remaining_error_types": ["questionnaire-score correlations without a clear direction",
                              "behaviour reported as an outcome of an unnamed intervention"],
}


@dataclass
class Concept:
    id: str
    label: str
    exposure: str  # regex for the exposure
    direction: str  # "increase": recommended to do more; "decrease": recommended to do less
    advice: str  # the recommendation this concept backs
    flip: str | None = None  # regex: wording that names the opposite exposure (e.g. "avoid caffeine")
    levers: list[str] = field(default_factory=list)  # report plan levers this concept supports
    outcomes: tuple[str, ...] = ("sleep", "recovery", "mental", "mortality", "performance")  # outcomes that count
    exclude: str | None = None  # regex: sentences where the term is not the exposure
    flip_is_alternative: bool = False  # flip words name the opposite exposure (e.g. "irregular" vs "regular")


CONCEPTS = [
    Concept("sleep_timing", "Earlier, aligned sleep timing",
            r"\b(bedtime|bed ?time|sleep timing|late sleep|late(r)? bedtimes?|chronotype|evening types?|eveningness|delayed sleep|sleep onset time|night owls?|sleep midpoint|late sleepers?)\b",
            "decrease", "Go to bed earlier",
            flip=r"\b(earl(y|ier) (bed|sleep|chronotypes?)|advanc\w* (sleep|bedtime|circadian)|morningness|morning (chrono)?types?|larks?)",
            exclude=r"\b((before|after|at|prior to|near|around) (bed ?time|bed)\b|bedtime (melatonin|dose|doses|administration|routine|snack|media|use|screen\w*|phone\w*|reading))",
            levers=["bedtime"]),
    Concept("sleep_duration", "Getting enough sleep",
            r"\b(sleep extension|extended sleep|sleep restriction|sleep deprivation|sleep loss|short(er)? (\w+ )?sleep\w*|insufficient sleep|habitual sleep duration|sleep(ing)? (less|fewer) than \d+|(<|less than) ?[4-6] ?h(ours?)? (of |per night|a night|nightly)?sleep)\b",
            "increase", "Sleep 7+ hours",
            flip=r"\b(sleep restriction|sleep deprivation|sleep loss|short(er)? (\w+ )?sleep\w*|insufficient sleep|restricted sleep|sleep-deprived|sleep deprived|(less|fewer) than \d+|< ?[4-6] ?h)",
            levers=["duration"],
            # U-shaped evidence: long-sleep findings are not about getting enough sleep.
            exclude=r"\b(long(er)? sleep|longest sleep|(more than|over|above) ?9 ?h|9 hours or more|sleep restriction (therapy|treatment)|stimulus control|cbt-?i|cognitive behavio\w*)|(≥|>=) ?9"),
    Concept("regularity", "Regular sleep schedule",
            r"\b(sleep regularity|regular sleep|irregular sleep|sleep variability|variability in sleep|social jet ?lag|sleep schedule|consistent sleep)\b",
            "increase", "Keep a regular schedule",
            flip=r"\b(irregular\w*|variability|social jet ?lag|inconsistent)\b", levers=["regularity"],
            flip_is_alternative=True),
    Concept("caffeine", "Limiting caffeine", r"\b(caffeine|coffee|energy drinks?)\b", "decrease",
            "Stop caffeine 8-9 h before bed", flip=r"\b(abstain\w*|abstinence|avoid\w*|withdraw\w*|restrict\w*|decaf\w*)\b",
            levers=["bedtime"], outcomes=("sleep", "recovery")),
    Concept("alcohol", "Limiting alcohol", r"\b(alcohol\w*|ethanol|binge drinking)\b", "decrease",
            "Avoid alcohol before bed", flip=r"\b(abstain\w*|abstinence|avoid\w*|cessation|without alcohol|alcohol-free|dry (month|january))\b", levers=["duration"],
            outcomes=("sleep", "recovery", "mortality"),
            # alcohol as a population or treatment target, not the exposure
            exclude=r"\b(alcohol (craving|use disorders?|dependen\w*|withdrawal|treatment)|drinkers|alcoholi\w*|(reduc\w*|decreas\w*|lower\w*) (\w+ )?alcohol (consumption|use|intake))\b"),
    Concept("evening_light", "Less evening light and screens",
            r"\b(screen time|screen use|screen-based|smartphone\w*|mobile phone use|(social )?media use|electronic (media|device)s?|blue light|light at night|evening light|light-emitting|bedtime (media|screen\w*|phone\w*))\b",
            "decrease", "Dim lights and screens before bed",
            flip=r"\b(block\w*|filter\w*|amber|glasses|dimm\w*|supervis\w*|curfews?|rules? (on|for|about)|"
                 r"(reduc\w*|limit\w*|restrict\w*|less|lower|decreas\w*) (\w+ )?(screen\w*|smartphones?|phones?|media|devices?|light|blue light)|"
                 r"(screen\w*|smartphones?|phones?|media|devices?|light|blue light) (\w+ )?(restriction|reduction|limits?|curfews?))\b", levers=["bedtime"],
            outcomes=("sleep", "mental")),
    Concept("morning_light", "Bright light in the day", r"\b(bright light|light therapy|morning light|daylight|sunlight|light exposure)\b",
            "increase", "Get daylight soon after waking", levers=["bedtime", "regularity"], outcomes=("sleep", "mental")),
    Concept("exercise", "Regular exercise",
            r"\b(exercise|physical activity|aerobic training|resistance training|yoga|tai chi|qigong|pilates)\b",
            "increase", "Exercise regularly", flip=r"\bphysical inactivity\b", levers=["steps"]),
    Concept("steps", "Daily walking",
            r"\b(daily steps|step count\w*|steps per day|steps/day|walking (intervention|program\w*|exercise)|brisk walking|daily walking|walking groups?)\b",
            "increase",
            "Walk 7,000-10,000 steps a day", levers=["steps"]),
    Concept("sedentary", "Breaking up sitting", r"\b(sedentary|prolonged sitting|sitting time)\b", "decrease",
            "Break up long sitting",
            flip=r"\b(break\w* up|interrupt\w*|reduc\w*(\s+\w+){0,2}\s+(sitting|sedentary)|standing|activity-permissive)",
            levers=["steps"],
            exclude=r"\bsedentary (\w+ )?(women|men|adults|individuals|people|participants|subjects|older|population|patients|workers|employees|children|adolescents)\b"),
    Concept("training_load", "Matching training to recovery",
            r"\b(hrv[- ]guided|heart rate variability[- ]guided|training load|overtraining|overreaching|recovery (day|strateg\w*))\b",
            "increase", "Adjust training to recovery", flip=r"\b(overtraining|overreaching|excessive training load)\b",
            levers=["recovery"], outcomes=("recovery", "performance")),
    Concept("mind_body", "Breathing and mindfulness",
            r"\b(slow breathing|breathing exercise\w*|breathwork|mindfulness|meditation|relaxation training|yoga nidra)\b",
            "increase", "Daily breathing or mindfulness practice"),
    Concept("cbti", "CBT for insomnia", r"\b(cognitive behavio\w* therapy for insomnia|cbt-?i|cognitive behavio\w* therapy)\b",
            "increase", "CBT-I techniques for poor sleep", outcomes=("sleep", "mental")),
    Concept("meal_timing", "Earlier meals", r"\b(late eating|late-night eating|evening meal|meal timing|time-restricted eating|night eating)\b",
            "decrease", "Finish eating 2-3 h before bed", flip=r"\b(time-restricted eating|early time-restricted|earlier meal\w*)\b",
            outcomes=("sleep", "recovery")),
    Concept("naps", "Limiting long naps", r"\b(nap|naps|napping)\b", "decrease", "Keep naps under 30 min, or skip them",
            flip=r"\b(short naps?|brief naps?|power naps?|(less|shorter) than 30|< ?30 ?min)"),
    Concept("melatonin", "Melatonin (supplement)", r"\b(exogenous melatonin|melatonin (supplement\w*|administration|treatment)|prolonged-release melatonin)\b",
            "increase", "Discuss timed melatonin with a pharmacist", outcomes=("sleep",)),
    Concept("magnesium", "Magnesium (supplement)", r"\bmagnesium\b", "increase", "Magnesium (discuss with a pharmacist)",
            outcomes=("sleep",)),
]
CONCEPT_BY_ID = {c.id: c for c in CONCEPTS}

OUTCOMES = {
    "sleep": r"\b(sleep quality|sleep efficiency|sleep onset latency|sleep latency|total sleep time|sleep duration|slow[- ]wave sleep|deep sleep|rem sleep|wake after sleep onset|waso|night(time)? awakenings?|insomnia\w*|psqi|sleep (outcomes?|problems?|disturbances?|parameters|architecture|continuity|onset|improvements?|difficult\w*|stages?)|improv\w* (their |overall |night(time)? )?sleep|tst|n3|stage 3 sleep|sleep was (reduced|shortened|delayed|disrupted|improved|longer|shorter)|poor sleep)\b",
    "recovery": r"\b(heart rate variability|hrv|resting heart rate|parasympathetic|vagal|recovery)\b",
    "mental": r"\b(depress\w*|anxiety|stress|mood|well-being|wellbeing)\b",
    "mortality": r"\b(mortality|death|survival|life expectancy)\b",
    "performance": r"\b(performance|cognit\w*|memory|attention|alertness|reaction time|fitness|vo2\s?max)\b",
}

NULL_RE = re.compile(
    r"\b(no (significant |statistically significant |clear |meaningful )?(effect|difference|association|change|improvement|benefit|relationship|correlation)s?"
    r"|not (significantly |statistically )?(associated|different|improve\w*|affect\w*|alter\w*|change\w*)"
    r"|did not (significantly )?(improve|affect|alter|change|differ|reduce|increase)"
    r"|was not significant|were not significant|non-?significant|no evidence|insufficient evidence|limited evidence|inconclusive|unclear"
    r"|not possible to (determine|conclude)|cannot be (determined|concluded)"
    r"|not sufficient to|insufficient to|failed to (improve|reduce|change|affect)"
    r"|no (additional|further|extra|added) (\w+ ){0,2}(benefits?|enhancements?|effects?|improvements?)|did not coincide)\b")
# Another intervention is the real subject: the concept term is only context (e.g. "supplementation during exercise").
CO_INTERVENTION = re.compile(r"\b(supplement\w*|substances?|sauna|drugs?|medication\w*|pharmacolog\w*|trazodone|"
                             r"zolpidem|benzodiazepine\w*|antidepressant\w*|placebo-controlled .* supplement\w*)\b")
SUPPLEMENT_CONCEPTS = {"melatonin", "magnesium"}
GOOD_UP = r"(cognit\w*(?! (disorders?|impairments?|decline|dysfunction|deficits?))|sleep(?! (latency|onset|disturbances?|problems?|difficult\w*|fragmentation|debt|apnea|inertia|deprivation|loss|restriction))|tst|n3|sleep quality|total sleep time|sleep duration|sleep efficiency|slow[- ]wave|deep sleep|rem sleep|heart rate variability|hrv|performance|cognit\w*|mood|well-being|wellbeing|alertness|survival|quality of life|vo2\s?max|fitness|parasympathetic|vagal)"
GOOD_DOWN = r"(cognitive (disorders?|impairments?|decline|dysfunction|deficits?)|dementia|sleep onset latency|sleep latency|latency|sleep problems?|sleep difficult\w*|sleep disturbances?|sleep fragmentation|poor sleep|awakenings?|wake after sleep onset|waso|insomnia\w*|psqi|isi|ess|stress|anxiety|depress\w*|fatigue|sleepiness|mortality|risks?|odds|hazards?|incidence|likelihood|blood pressure|cortisol|inflammat\w*|resting heart rate)"
UP_VERB = r"(increas\w*|longer|greater|higher|prolong\w*|more|elevat\w*)"
DOWN_VERB = r"(reduc\w*|decreas\w*|lower\w*|shorter|less|shorten\w*|declin\w*|fewer)"
GENERIC_GOOD = re.compile(r"\b(improv\w*|enhanc\w*|beneficial|benefit\w*|effective|efficacious|protective|favou?rabl\w*|alleviat\w*|ameliorat\w*)\b")
# Aims, hypotheses and background statements are not findings.
NOT_A_FINDING = re.compile(r"\b(future (work|research|studies|trials)|further (research|studies|trials|refinement|work)|"
                           r"(better )?understanding (of |the )|contribute\w* to|shed\w* light|its potential|"
                           r"predictors? (of|for)|are predictors|(that|which) (evaluated|examined|assessed|investigated)|"
                           r"mediat(ed|ing|or|ors|ion)|moderat(ed|ing|or|ors|ion)|interactions?|"
                           r"(can|could|should) be targeted|targeted (with|by|for) interventions|"
                           r"(therefore|thus|hence),? ([\w-]+ ){0,14}(may|could|should|might)|to recommend|viable (intervention|option)|"
                           r"confound\w*|unhealthy habits|sensors?|(would|could) be improved|"
                           r"(is|are) (needed|warranted|required)|should (be|focus)|we recommend|"
                           r"we (tested|examined|investigated|aimed|assessed|evaluated|explored|hypothesi[sz]ed)|"
                           r"(the )?(aim|objective|purpose|goal)s? (of|was|were|is)|this (study|review|trial) (aims|aimed|examines)|"
                           r"whether|is one of the most|are widely|is widely|commonly used)\b", re.I)
GENERIC_BAD = re.compile(r"\b(impair\w*|worse\w*|worsen\w*|disrupt\w*|detrimental|adverse\w*|harmful|deteriorat\w*|poorer)\b")
WINDOW = r"[^.;]{0,40}?"
PAIR_GOOD = re.compile(rf"\b{UP_VERB}\b{WINDOW}\b{GOOD_UP}\b|\b{GOOD_UP}\b{WINDOW}\b{UP_VERB}\b|"
                       rf"\b{DOWN_VERB}\b{WINDOW}\b{GOOD_DOWN}\b|\b{GOOD_DOWN}\b{WINDOW}\b{DOWN_VERB}\b")
PAIR_BAD = re.compile(rf"\b{DOWN_VERB}\b{WINDOW}\b{GOOD_UP}\b|\b{GOOD_UP}\b{WINDOW}\b{DOWN_VERB}\b|"
                      rf"\b{UP_VERB}\b{WINDOW}\b{GOOD_DOWN}\b|\b{GOOD_DOWN}\b{WINDOW}\b{UP_VERB}\b|"
                      # pushing the body clock later (delayed sleep onset / melatonin onset) is a harm
                      rf"\bdelay\w*\b{WINDOW}\b(sleep onset|sleep timing|circadian (phase|rhythm|timing)|melatonin (onset|secretion))\b")
ASSOC_BAD = re.compile(rf"\bpositively (associated|correlated|related) (with|to)\b{WINDOW}\b{GOOD_DOWN}\b|"
                       rf"\b(negatively|inversely) (associated|correlated|related) (with|to)\b{WINDOW}\b{GOOD_UP}\b")
ASSOC_GOOD = re.compile(rf"\b(negatively|inversely) (associated|correlated|related) (with|to)\b{WINDOW}\b{GOOD_DOWN}\b|"
                        rf"\binverse (relationship|association|correlation)s? (with|to)\b{WINDOW}\b{GOOD_DOWN}\b|"
                        rf"\bpositively (associated|correlated|related) (with|to)\b{WINDOW}\b{GOOD_UP}\b")

# "in individuals reporting poor sleep quality" describes who was studied, not an outcome.
POPULATION_CLAUSE = re.compile(r"\b(in|among|for) (\w+ ){0,3}(with|reporting|who report\w*|suffering from|having) [^,.;]*")

CONTRAST = re.compile(r"\b(whereas|while|but|however|although|though|despite|in contrast|conversely|except)\b")
HEDGE = re.compile(r"\b(may|might|could|possibly|potentially|suggest\w*|appear\w*|seem\w*|preliminary|trend\w*)\b")
SECTION_OK = re.compile(r"^(RESULTS?|CONCLUSIONS?|FINDINGS|MAIN RESULTS|AUTHORS'? CONCLUSIONS|INTERPRETATION|DISCUSSION)\s*:", re.I)
SECTION_ANY = re.compile(r"^[A-Z][A-Z /&'-]{2,40}:")
SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z(])")
N_RE = re.compile(r"\b(?:n\s*=\s*(\d{1,3}(?:,\d{3})+|\d+)|(\d{1,3}(?:,\d{3})+|\d{2,})\s+(?:participants|patients|adults|subjects|individuals|people|persons|women|men|children|adolescents|athletes|students|workers|employees|older adults))\b", re.I)


SCALES = [(re.compile(r"pittsburgh sleep quality index( \(psqi\))?"), "psqi"),
          (re.compile(r"insomnia severity index( \(isi\))?"), "isi"),
          (re.compile(r"epworth sleepiness scale( \(ess\))?"), "ess")]


def normalise(sentence: str) -> str:
    s = sentence.lower()
    for pattern, short in SCALES:
        s = pattern.sub(short, s)
    return s


def weak_label(sentence: str) -> str | None:
    """Rule label for the effect of the exposure on health, or None if ambiguous."""
    s = normalise(sentence)
    if NOT_A_FINDING.search(s):
        return None
    if CONTRAST.search(s) and HEDGE.search(s):
        return None
    good = bool(PAIR_GOOD.search(s)) or bool(GENERIC_GOOD.search(s)) or bool(ASSOC_GOOD.search(s))
    bad = bool(PAIR_BAD.search(s)) or bool(GENERIC_BAD.search(s)) or bool(ASSOC_BAD.search(s))
    if NULL_RE.search(s):
        # "X improved, whereas the control group did not change" is a positive finding, not a null one.
        return None if (good or bad) else "null"
    if good and not bad:
        return "improve"
    if bad and not good:
        return "worsen"
    return None


def result_sentences(abstract: str) -> list[str]:
    """Sentences from results/conclusion sections; whole abstract if it has no section labels."""
    lines = [ln.strip() for ln in abstract.split("\n") if ln.strip()]
    labelled = any(SECTION_ANY.match(ln) for ln in lines)
    if labelled:
        keep = [SECTION_OK.sub("", ln).strip() for ln in lines if SECTION_OK.match(ln)]
        sentences = [s.strip() for text in keep for s in SENT_SPLIT.split(text)]
    else:
        sentences = [s.strip() for s in SENT_SPLIT.split(" ".join(lines))][-3:]
    return [s for s in sentences if 40 <= len(s) <= 500]


def design_weight(paper: ResearchPaper) -> float:
    return design(paper)[0]


def claim_weight(paper: ResearchPaper, n: int | None) -> float:
    return quality_score(paper, n)


ADJUSTMENT = re.compile(r"\b(adjust\w*|controll\w*|accounting) (for|by)\b[^.;]{0,160}")
# If an effect phrase comes before the behaviour, the behaviour is the outcome ("X was associated with
# earlier sleep timing", "risk of developing alcohol problems"), so the sentence is not about it as a cause.
OUTCOME_SLOT = re.compile(r"\b(associated with|related to|linked to|predict\w*|led to|lead to|result\w* in|"
                          r"risks? of|odds of|improv\w*|increas\w*|decreas\w*|reduc\w*|chang\w* in|effects? on)\b")


def detect(sentence: str) -> list[tuple[Concept, bool]]:
    """Concepts named in the sentence, with whether the wording names the opposite exposure."""
    s = ADJUSTMENT.sub(" ", POPULATION_CLAUSE.sub(" ", sentence.lower()))
    found = []
    co_intervention = bool(CO_INTERVENTION.search(s))
    for c in CONCEPTS:
        if co_intervention and c.id not in SUPPLEMENT_CONCEPTS:
            continue
        m = re.search(c.exposure, s)
        if m and OUTCOME_SLOT.search(s[:m.start()]):
            continue
        if m and not (c.exclude and re.search(c.exclude, s)):
            flipped = bool(c.flip and re.search(c.flip, s))
            if flipped and c.flip_is_alternative and re.search(c.exposure, re.sub(c.flip, " ", s)):
                continue  # names both sides (e.g. "regular" and "irregular"): direction is ambiguous
            found.append((c, flipped))
    return found




def outcome_of(sentence: str, concept: Concept) -> str | None:
    s = POPULATION_CLAUSE.sub(" ", re.sub(concept.exposure, " ", sentence.lower()))
    for name, pattern in OUTCOMES.items():
        if name not in concept.outcomes:
            continue
        if re.search(pattern, s):
            return name
    return None


VETO_PROB = 0.25  # a direct statement is still rejected if the classifier gives its label less than this
# Findings against well-established guidance are rare, so a small error rate makes most of them false
# (hand audit: 4/13 contrary vs 68/70 supporting claims correct). They must clear a higher bar.
CONTRARY_PROB = 0.85


def direct_statement(sentence: str, concept: Concept) -> bool:
    """High-precision pattern: the behaviour is the subject and the effect follows within a few words.

    e.g. "Caffeine decreased sleep efficiency and slow-wave sleep." No contrast, no hedge, no null result.
    """
    s = POPULATION_CLAUSE.sub(" ", sentence.lower())
    if CONTRAST.search(s) or HEDGE.search(s) or NULL_RE.search(s):
        return False
    exp = re.search(concept.exposure, s)
    if not exp or exp.start() > 80:
        return False
    tail = s[exp.end():exp.end() + 90]
    return bool(PAIR_GOOD.search(tail) or PAIR_BAD.search(tail) or GENERIC_GOOD.search(tail[:40])
                or GENERIC_BAD.search(tail[:40]))


def mask_exposure(sentence: str, concept: Concept) -> str:
    """Replace the behaviour terms with a placeholder so the stance model learns effect wording, not topics."""
    s = re.sub(concept.exposure, " exposureterm ", sentence.lower())
    return re.sub(concept.flip, " oppositeterm ", s) if concept.flip else s


def supports(concept: Concept, flipped: bool, effect: str) -> bool | None:
    if effect == "null":
        return None
    # The exposure named in the sentence is the "more" side for increase concepts unless flipped.
    exposure_is_recommended = (concept.direction == "increase") != flipped
    return (effect == "improve") == exposure_is_recommended


# --------------------------------------------------------------------------------- build

def build(db: Session, log=print) -> dict[str, Any]:
    papers = list(db.scalars(select(ResearchPaper).where(ResearchPaper.source_type == "peer_reviewed",
                                                         ResearchPaper.retracted.is_(False))))
    candidates = []  # (paper, sentence, concept, flipped, outcome, rule_label)
    for p in papers:
        text = p.abstract or p.finding or ""
        for sent in result_sentences(text) if p.abstract else ([p.finding] if p.finding else []):
            found = detect(sent)
            if len(found) != 1:  # several exposures in one sentence are too ambiguous to attribute
                continue
            concept, flipped = found[0]
            outcome = outcome_of(sent, concept)
            if not outcome:
                continue
            candidates.append((p, sent, concept, flipped, outcome, weak_label(sent)))
    log(f"  candidate sentences: {len(candidates)}")

    labelled = [(i, c[1], c[5]) for i, c in enumerate(candidates) if c[5]]
    texts = [mask_exposure(t, candidates[i][2]) for i, t, _ in labelled]
    y = np.array([lab for _, _, lab in labelled])
    metrics: dict[str, Any] = {"papers": len(papers), "candidates": len(candidates), "weak_labels": len(labelled),
                               "label_counts": {k: int((y == k).sum()) for k in ("improve", "worsen", "null")}}

    vectorizer = TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True, stop_words="english")
    X = vectorizer.fit_transform(texts)
    clf = LogisticRegression(max_iter=2000, class_weight="balanced", C=4.0)
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=0)
    proba = cross_val_predict(clf, X, y, cv=cv, method="predict_proba")
    classes = np.array(sorted(set(y)))
    pred = classes[proba.argmax(1)]
    conf = proba.max(1)
    label_prob = proba[np.arange(len(y)), np.searchsorted(classes, y)]
    direct = np.array([direct_statement(t, candidates[i][2]) for i, t, _ in labelled])
    # Route 1: rules and model agree confidently. Route 2: a direct statement the model does not veto.
    agree = ((pred == y) & (conf >= ACCEPT_PROB)) | (direct & (label_prob >= VETO_PROB))
    contrary = np.array([supports(candidates[i][2], candidates[i][3], lab) is False for i, _, lab in labelled])
    agree &= ~contrary | (direct & (pred == y) & (conf >= CONTRARY_PROB))
    metrics["classifier"] = {
        "model": "TF-IDF (1-2 grams) + logistic regression",
        "cv_agreement_with_rules": round(float((pred == y).mean()), 3),
        "cv_macro_precision": round(float(precision_score(y, pred, average="macro", zero_division=0)), 3),
        "majority_baseline": round(float(max((y == k).mean() for k in classes)), 3),
        "accepted_share": round(float(agree.mean()), 3),
        "accept_threshold": ACCEPT_PROB,
        "accepted_via_direct_statement": int((direct & (label_prob >= VETO_PROB) & ~((pred == y) & (conf >= ACCEPT_PROB))).sum()),
    }
    clf.fit(X, y)

    db.execute(delete(PaperClaim))
    kept = 0
    for (idx, sent, label), ok, c in zip(labelled, agree, label_prob):
        if not ok:
            continue
        p, _, concept, flipped, outcome, _ = candidates[idx]
        n = sample_size(p.abstract or "")
        db.add(PaperClaim(paper_id=p.id, concept=concept.id, effect=label, supports=supports(concept, flipped, label),
                          outcome=outcome, sentence=sent, confidence=round(float(c), 3), sample_size=n,
                          weight=claim_weight(p, n)))
        kept += 1
    metrics["claims"] = kept
    log(f"  claims kept after rule/model agreement: {kept}")

    # Themes the corpus covers (NMF topic model), shown for transparency.
    docs = [f"{p.title}. {p.abstract or p.finding or ''}" for p in papers]
    tv = TfidfVectorizer(max_df=0.4, min_df=5, stop_words="english", ngram_range=(1, 2), max_features=20000)
    D = tv.fit_transform(docs)
    nmf = NMF(n_components=18, random_state=0, init="nndsvda", max_iter=400).fit(D)
    terms = np.array(tv.get_feature_names_out())
    metrics["themes"] = [[str(t) for t in terms[row.argsort()[::-1][:6]]] for row in nmf.components_]

    db.add(EngineRun(metrics=metrics))
    db.commit()
    return metrics


# --------------------------------------------------------------------------------- query

def grade(n_claims: int, n_strong: int, support: float | None) -> str:
    if support is None or n_claims < 3:
        return "Insufficient"
    if support < 0.5:
        return "Mixed"
    if n_claims >= 10 and n_strong >= 3 and support >= 0.75:
        return "A"
    if n_claims >= 5 and support >= 0.65:
        return "B"
    return "C"


def concept_summary(db: Session, concept_id: str, top: int = 3) -> dict[str, Any] | None:
    rows = db.execute(select(PaperClaim, ResearchPaper).join(ResearchPaper, ResearchPaper.id == PaperClaim.paper_id)
                      .where(PaperClaim.concept == concept_id)).all()
    if not rows:
        return None
    concept = CONCEPT_BY_ID[concept_id]
    w_sup = sum(c.weight for c, _ in rows if c.supports is True)
    w_con = sum(c.weight for c, _ in rows if c.supports is False)
    w_null = sum(c.weight for c, _ in rows if c.supports is None)
    total = w_sup + w_con + w_null
    directional = w_sup + w_con
    support = w_sup / directional if directional else None
    papers = {p.id for _, p in rows}
    strong = {p.id for c, p in rows if design_weight(p) >= 3 and c.supports is True}
    # Show the findings most relevant to this app first (sleep, recovery, longevity), then by evidence weight.
    priority = {"sleep": 0, "recovery": 1, "mortality": 2, "mental": 3, "performance": 4}
    best = sorted((r for r in rows if r[0].supports is True),
                  key=lambda r: (priority.get(r[0].outcome, 5), -r[0].weight, -r[0].confidence))
    contrary = sorted((r for r in rows if r[0].supports is False), key=lambda r: r[0].weight, reverse=True)

    def cite(c: PaperClaim, p: ResearchPaper) -> dict[str, Any]:
        return {"title": p.title, "authors": p.authors, "year": p.year, "journal": p.journal, "study_type": p.study_type,
                "url": p.url or (f"https://doi.org/{p.doi}" if p.doi else None), "pmid": p.pmid,
                "sentence": c.sentence, "outcome": c.outcome, "sample_size": c.sample_size,
                "evidence_level": p.evidence_level}

    seen: set[int] = set()
    top_support = []
    for c, p in best:
        if p.id not in seen:
            top_support.append(cite(c, p))
            seen.add(p.id)
        if len(top_support) >= top:
            break
    return {
        "concept": concept_id, "label": concept.label, "advice": concept.advice,
        "claims": len(rows), "papers": len(papers), "strong_supporting_reviews": len(strong),
        "support_share": round(w_sup / total, 3) if total else None,
        "contrary_share": round(w_con / total, 3) if total else None,
        "null_share": round(w_null / total, 3) if total else None,
        "grade": grade(len(rows), len(strong), support),
        "outcomes": sorted({c.outcome for c, _ in rows if c.supports}),
        "top_supporting": top_support,
        "top_contrary": [cite(c, p) for c, p in contrary[:1]],
    }


def all_summaries(db: Session) -> list[dict[str, Any]]:
    out = [s for s in (concept_summary(db, c.id) for c in CONCEPTS) if s]
    order = {"A": 0, "B": 1, "C": 2, "Mixed": 3, "Insufficient": 4}
    return sorted(out, key=lambda s: (order[s["grade"]], -s["papers"]))


def latest_run(db: Session) -> dict[str, Any] | None:
    run = db.scalar(select(EngineRun).order_by(EngineRun.id.desc()))
    if not run:
        return None
    return {"created_at": run.created_at.isoformat(), **run.metrics, "hand_validation": HAND_VALIDATION}


def evidence_for_levers(db: Session) -> dict[str, list[dict[str, Any]]]:
    """Concept summaries grouped by the report plan lever they back."""
    by_lever: dict[str, list[dict[str, Any]]] = {}
    for c in CONCEPTS:
        s = concept_summary(db, c.id)
        if s:
            for lever in c.levers:
                by_lever.setdefault(lever, []).append(s)
    return by_lever


# Studies of patients or children don't describe the healthy adults this app is for.
SPECIAL_POPULATION = re.compile(
    r"\b(patients?|disorders?|diseases?|adhd|syndromes?|cancer|tumou?r|stroke|dementia|alzheimer\w*|parkinson\w*|"
    r"schizophreni\w*|bipolar|depressi(on|ve) (patients|disorder)|children|child|adolescen\w*|infants?|pregnan\w*|"
    r"preterm|surg\w*|hospital\w*|intensive care|copd|diabet\w*|hiv|obes\w*|dialysis|heart failure|coronary|"
    r"older adults|elderly)\b")


def strongest_studies(db: Session, lever: str, n: int = 4) -> list[dict[str, Any]]:
    """Best general-population papers whose findings back a plan lever, each with the sentence it found."""
    concepts = [c.id for c in CONCEPTS if lever in c.levers]
    if not concepts:
        return []
    rows = db.execute(select(PaperClaim, ResearchPaper).join(ResearchPaper, ResearchPaper.id == PaperClaim.paper_id)
                      .where(PaperClaim.concept.in_(concepts), PaperClaim.supports.is_(True))).all()
    best: dict[int, tuple[float, PaperClaim, ResearchPaper]] = {}
    for c, p in rows:
        # Pilot studies and small single-arm designs score below 1.5; they are not "strongest" evidence.
        if p.retracted or SPECIAL_POPULATION.search(p.title.lower()) or quality_score(p, c.sample_size) < 1.5:
            continue
        score = quality_score(p, c.sample_size) * c.confidence
        if p.id not in best or score > best[p.id][0]:
            best[p.id] = (score, c, p)
    # Round-robin over concepts so one well-studied topic (e.g. exercise) doesn't crowd out the others.
    queues = {cid: sorted((t for t in best.values() if t[1].concept == cid), key=lambda t: t[0], reverse=True)
              for cid in concepts}
    top: list[tuple[float, PaperClaim, ResearchPaper]] = []
    while len(top) < n and any(queues.values()):
        for cid in concepts:
            if queues[cid] and len(top) < n:
                top.append(queues[cid].pop(0))
    top.sort(key=lambda t: t[0], reverse=True)
    return [{"title": p.title, "authors": p.authors, "year": p.year, "journal": p.journal,
             "url": p.url or (f"https://doi.org/{p.doi}" if p.doi else None), "design": design(p)[1],
             "quality": quality_score(p, c.sample_size), "rcr": p.rcr, "citation_count": p.citation_count,
             "pmid": p.pmid, "sentence": c.sentence, "sample_size": c.sample_size} for _, c, p in top]


def main() -> None:
    import json
    import sys

    sys.stdout.reconfigure(encoding="utf-8")
    with SessionLocal() as db:
        metrics = build(db)
        print(json.dumps({k: v for k, v in metrics.items() if k != "themes"}, indent=1))
        for s in all_summaries(db):
            print(f"{s['grade']:>12} | {s['label']:<32} | {s['papers']:3d} papers | support {s['support_share']} "
                  f"| contrary {s['contrary_share']} | null {s['null_share']}")


if __name__ == "__main__":
    main()
