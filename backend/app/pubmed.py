"""Import a large research library from PubMed (NCBI E-utilities).

Only high-evidence publication types are imported (meta-analyses, systematic
reviews, randomized controlled trials, practice guidelines), for humans, in
English, from the last 20 years. Metadata comes straight from PubMed, so no
citation is hand-typed. Imported papers are searchable in the Research Library;
suggestions keep citing the hand-verified curated set.

Usage:
    uv run python -m app.pubmed --per-topic 120
"""

import argparse
import re
import time
import xml.etree.ElementTree as ET
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import SessionLocal
from .models import ResearchPaper
from .oura_client import USER_AGENT

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
FILTERS = ('(meta-analysis[pt] OR systematic review[pt] OR randomized controlled trial[pt] OR practice guideline[pt]) '
           'AND humans[mh] AND english[la] AND ("2006"[dp] : "3000"[dp])')

# topic slug -> PubMed query (combined with FILTERS)
TOPICS: dict[str, str] = {
    "sleep-duration": '"sleep duration"[tiab] AND (health OR mortality OR cognition OR performance)',
    "sleep-regularity": '("sleep regularity" OR "irregular sleep" OR "social jetlag" OR "sleep timing")',
    "sleep-quality": '"sleep quality"[tiab] AND (intervention OR adults)',
    "insomnia": 'insomnia[tiab] AND ("cognitive behavioral therapy" OR CBT-I OR "sleep hygiene")',
    "circadian": '(circadian[tiab] OR chronotype[tiab]) AND (light OR sleep OR health)',
    "light": '("light exposure" OR "bright light" OR "blue light" OR "screen time") AND sleep',
    "caffeine": 'caffeine[tiab] AND (sleep OR performance)',
    "alcohol": 'alcohol[tiab] AND (sleep OR "heart rate variability")',
    "exercise": '(exercise[tiab] OR "physical activity"[tiab]) AND (sleep OR recovery)',
    "training": '("heart rate variability" OR overtraining OR "training load") AND (athletes OR recovery)',
    "hrv": '"heart rate variability"[tiab] AND (stress OR health OR intervention)',
    "resting-heart-rate": '"resting heart rate"[tiab] AND (mortality OR fitness OR cardiovascular)',
    "steps": '("daily steps" OR "step count" OR walking[ti]) AND (mortality OR health OR cardiovascular)',
    "sedentary": '("sedentary behavior" OR "prolonged sitting" OR "breaking up sitting")',
    "stress": '(mindfulness OR "slow breathing" OR breathwork OR meditation) AND (stress OR anxiety)',
    "naps": '(napping[tiab] OR "daytime nap"[tiab])',
    "nutrition-timing": '("meal timing" OR "late eating" OR "time-restricted eating" OR "evening meal") AND (sleep OR metabolic)',
    "environment": '("ambient temperature" OR "bedroom temperature" OR noise OR "thermal environment") AND sleep',
    "cardio-fitness": '("cardiorespiratory fitness" OR "VO2max" OR "VO2 max") AND (mortality OR health)',
    "illness": '(wearable OR "skin temperature" OR "resting heart rate") AND (infection OR illness OR fever) AND detection',
    "oura-validation": '("consumer sleep" OR wearable OR "sleep tracker" OR Oura) AND (polysomnography OR validation OR accuracy)',
    "immunity": 'sleep[tiab] AND (immune OR immunity OR vaccination OR infection)',
    "mental-health": 'sleep[tiab] AND (depression OR anxiety OR mood) AND intervention',
}

# Thin topics in the evidence engine: also accept observational and clinical-trial designs, because much of
# the sleep-timing, sleep-duration, caffeine and screen evidence comes from cohorts. Design weight still ranks
# them below meta-analyses and RCTs.
BROAD_FILTERS = ('(meta-analysis[pt] OR systematic review[pt] OR randomized controlled trial[pt] OR '
                 'practice guideline[pt] OR observational study[pt] OR clinical trial[pt] OR cohort studies[mh]) '
                 'AND humans[mh] AND english[la] AND ("2006"[dp] : "3000"[dp])')
TARGETED: list[tuple[str, str]] = [
    ("caffeine", 'caffeine[tiab] AND (sleep[tiab] OR insomnia[tiab] OR "sleep quality")'),
    ("alcohol", 'alcohol[tiab] AND (sleep[tiab] OR "heart rate variability"[tiab])'),
    ("light", '("screen time" OR "screen use" OR smartphone OR "mobile phone" OR "blue light" OR "evening light" '
              'OR "light at night" OR "electronic media" OR "media use") AND sleep[tiab]'),
    ("circadian", '(bedtime[tiab] OR chronotype[tiab] OR "sleep timing" OR "night owl" OR eveningness OR "late sleep" '
                  'OR "sleep midpoint") AND (health OR mood OR depression OR performance OR "sleep quality")'),
    ("sleep-regularity", '("sleep regularity" OR "irregular sleep" OR "social jetlag" OR "sleep variability" '
                         'OR "sleep schedule")'),
    ("sleep-duration", '("short sleep" OR "sleep restriction" OR "sleep extension" OR "insufficient sleep" '
                       'OR "sleep deprivation") AND (health OR mortality OR performance OR cognition OR mood)'),
    ("steps", '("step count" OR "daily steps" OR "steps per day") AND (mortality OR health OR sleep)'),
]

LEVEL_BY_TYPE = [
    ({"Meta-Analysis", "Systematic Review", "Practice Guideline", "Guideline"}, "high"),
    ({"Randomized Controlled Trial"}, "moderate"),
]
TYPE_LABEL = ["Meta-Analysis", "Systematic Review", "Practice Guideline", "Randomized Controlled Trial", "Clinical Trial",
              "Observational Study", "Review"]


# Every imported paper must be about the behaviours and outcomes this app works with.
RELEVANT = re.compile(r"\b(sleep\w*|insomnia|circadian|chronotype|nap\w*|heart rate|hrv|exercise|physical activity|fitness|"
                      r"walking|steps|sedentary|sitting|training|caffeine|coffee|alcohol|light|screen|stress|anxiety|mindfulness|"
                      r"meditation|breathing|wearable|temperature|melatonin|magnesium|meal|eating|vo2)\b", re.I)


# Abstract-level check for papers whose title is less explicit (e.g. "night owls", "actigraphy").
CORE = re.compile(r"(sleep|circadian|chronotype|night owls?|actigraph\w*|heart rate variability|physical activity|"
                  r"exercise training|caffeine|energy drinks?|alcohol consumption|wearable)", re.I)


class PubMed:
    def __init__(self, api_key: str | None = None):
        self.client = httpx.Client(timeout=60, headers={"User-Agent": USER_AGENT})
        self.base = {"tool": "oura-assistant", **({"api_key": api_key} if api_key else {})}
        self.delay = 0.12 if api_key else 0.4  # NCBI: 3 req/s without a key, 10 with one

    def _get(self, endpoint: str, params: dict[str, Any]) -> httpx.Response:
        for attempt in range(4):
            time.sleep(self.delay)
            resp = self.client.get(f"{EUTILS}/{endpoint}", params={**self.base, **params})
            if resp.status_code in (429, 500, 502, 503):
                time.sleep(2 ** attempt)
                continue
            resp.raise_for_status()
            return resp
        resp.raise_for_status()
        return resp

    def search(self, query: str, n: int, filters: str = FILTERS) -> list[str]:
        data = self._get("esearch.fcgi", {"db": "pubmed", "term": f"({query}) AND {filters}", "retmax": n,
                                          "sort": "relevance", "retmode": "json"}).json()
        return data["esearchresult"]["idlist"]

    def fetch(self, pmids: list[str]) -> list[dict[str, Any]]:
        out = []
        for i in range(0, len(pmids), 200):
            xml = self._get("efetch.fcgi", {"db": "pubmed", "id": ",".join(pmids[i:i + 200]), "retmode": "xml"}).text
            out.extend(parse_articles(xml))
        return out


def _text(el: ET.Element | None) -> str:
    return "".join(el.itertext()).strip() if el is not None else ""


def parse_articles(xml: str) -> list[dict[str, Any]]:
    papers = []
    for art in ET.fromstring(xml).iter("PubmedArticle"):
        cit = art.find("MedlineCitation")
        a = cit.find("Article")
        pmid = _text(cit.find("PMID"))
        title = _text(a.find("ArticleTitle")).rstrip(".")
        if not (pmid and title):
            continue
        authors = []
        for au in a.findall("AuthorList/Author"):
            last, ini = _text(au.find("LastName")), _text(au.find("Initials"))
            if last:
                authors.append(f"{last} {ini}".strip())
            elif au.find("CollectiveName") is not None:
                authors.append(_text(au.find("CollectiveName")))
        author_str = ", ".join(authors[:3]) + (", et al." if len(authors) > 3 else "")
        journal = _text(a.find("Journal/Title")) or _text(a.find("Journal/ISOAbbreviation"))
        ji = a.find("Journal/JournalIssue")
        year = _text(ji.find("PubDate/Year")) or _text(ji.find("PubDate/MedlineDate"))[:4]
        vol, issue, pages = _text(ji.find("Volume")), _text(ji.find("Issue")), _text(a.find("Pagination/MedlinePgn"))
        citation = vol + (f"({issue})" if issue else "") + (f", {pages}" if pages else "")
        doi = next((_text(e) for e in art.findall("PubmedData/ArticleIdList/ArticleId") if e.get("IdType") == "doi"), None)
        abstract = "\n".join(
            (f"{p.get('Label')}: " if p.get("Label") else "") + _text(p) for p in a.findall("Abstract/AbstractText"))
        types = [_text(t) for t in a.findall("PublicationTypeList/PublicationType")]
        level = next((lvl for names, lvl in LEVEL_BY_TYPE if names & set(types)), "low")
        study_type = next((t for t in TYPE_LABEL if t in types), types[0] if types else "Article")
        if not year.isdigit():
            continue
        papers.append({
            "pmid": pmid, "title": title, "authors": author_str or "Unknown", "year": int(year),
            "journal": journal[:255], "citation": citation[:255] or "-", "doi": doi,
            "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/", "abstract": abstract or None,
            "publication_types": types, "study_type": study_type.replace("-", " ").capitalize()
            if study_type != "Randomized Controlled Trial" else "Randomized controlled trial",
            "evidence_level": level,
        })
    return papers


def import_library(db: Session, per_topic: int = 100, api_key: str | None = None, log=print) -> dict[str, int]:
    pm = PubMed(api_key)
    topic_ids: dict[str, list[str]] = {}
    for topic, query in TOPICS.items():
        topic_ids[topic] = pm.search(query, per_topic)
        log(f"  {topic}: {len(topic_ids[topic])} results")
    for topic, query in TARGETED:
        ids = pm.search(query, per_topic * 2, BROAD_FILTERS)
        topic_ids[topic] = list(dict.fromkeys(topic_ids.get(topic, []) + ids))
        log(f"  {topic} (targeted, incl. observational): {len(ids)} results")
    pmid_topics: dict[str, set[str]] = {}
    for topic, ids in topic_ids.items():
        for pmid in ids:
            pmid_topics.setdefault(pmid, set()).add(topic)

    existing = {p.pmid: p for p in db.scalars(select(ResearchPaper).where(ResearchPaper.pmid.is_not(None)))}
    curated_dois = {d.lower() for d in db.scalars(select(ResearchPaper.doi).where(ResearchPaper.curated.is_(True))) if d}
    papers = pm.fetch(list(pmid_topics))
    added = updated = skipped = off_topic = 0
    for data in papers:
        if not (RELEVANT.search(data["title"]) or CORE.search(data["abstract"] or "")):
            off_topic += 1  # off-topic hit from a broad query
            continue
        if data["doi"] and data["doi"].lower() in curated_dois:
            skipped += 1  # already in the curated set
            continue
        paper = existing.get(data["pmid"])
        if paper is None:
            paper = ResearchPaper(slug=f"pmid{data['pmid']}", curated=False, source_type="peer_reviewed",
                                  finding=None, topics=[])
            db.add(paper)
            added += 1
        else:
            updated += 1
        for key, value in data.items():
            setattr(paper, key, value)
        paper.topics = sorted(set(paper.topics or []) | pmid_topics[data["pmid"]])
    db.commit()
    return {"fetched": len(papers), "added": added, "updated": updated, "skipped_curated": skipped,
            "skipped_off_topic": off_topic}


ICITE = "https://icite.od.nih.gov/api/pubs"
RETRACTION_TYPES = {"Retracted Publication", "Retraction of Publication"}


def resolve_curated_pmids(db: Session, pm: PubMed, log=print) -> int:
    """Look up PMIDs for curated papers by DOI so they get impact data too."""
    found = 0
    for paper in db.scalars(select(ResearchPaper).where(ResearchPaper.pmid.is_(None), ResearchPaper.doi.is_not(None))):
        ids = pm.search(f'"{paper.doi}"[doi]', 1) if paper.doi else []
        if ids and not db.scalar(select(ResearchPaper).where(ResearchPaper.pmid == ids[0])):
            paper.pmid = ids[0]
            found += 1
    db.commit()
    log(f"  curated papers matched to PMIDs: {found}")
    return found


def update_impact(db: Session, log=print) -> dict[str, int]:
    """Fetch citation counts and Relative Citation Ratios from NIH iCite; flag retractions."""
    papers = {p.pmid: p for p in db.scalars(select(ResearchPaper).where(ResearchPaper.pmid.is_not(None)))}
    client = httpx.Client(timeout=60, headers={"User-Agent": USER_AGENT})
    pmids, updated = list(papers), 0
    for i in range(0, len(pmids), 150):
        resp = client.get(ICITE, params={"pmids": ",".join(pmids[i:i + 150]),
                                         "fl": "pmid,citation_count,relative_citation_ratio,nih_percentile"})
        resp.raise_for_status()
        for row in resp.json().get("data", []):
            paper = papers.get(str(row["pmid"]))
            if paper:
                paper.citation_count = row.get("citation_count")
                paper.rcr = row.get("relative_citation_ratio")
                paper.nih_percentile = row.get("nih_percentile")
                updated += 1
        time.sleep(0.3)
    retracted = 0
    for paper in db.scalars(select(ResearchPaper)):
        paper.retracted = bool(RETRACTION_TYPES & set(paper.publication_types or []))
        retracted += paper.retracted
    db.commit()
    log(f"  impact data: {updated} papers; retracted/retraction notices excluded: {retracted}")
    return {"impact_updated": updated, "retracted": retracted}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--per-topic", type=int, default=100)
    parser.add_argument("--api-key", default=None, help="optional NCBI API key (raises the rate limit)")
    parser.add_argument("--impact-only", action="store_true", help="only refresh citation impact and retractions")
    args = parser.parse_args()
    with SessionLocal() as db:
        if not args.impact_only:
            print(import_library(db, args.per_topic, args.api_key))
        resolve_curated_pmids(db, PubMed(args.api_key))
        print(update_impact(db))


if __name__ == "__main__":
    main()
