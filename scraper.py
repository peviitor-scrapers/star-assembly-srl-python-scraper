#!/usr/bin/env python3
"""Scraper pentru STAR ASSEMBLY SRL (CIF 31875758) - peviitor.ro.

Sursa: API-ul public al portalului de cariere Mercedes-Benz
`https://jobs.api.mercedes-benz.com/search`, exact interogarea folosită de
pagina https://jobs.mercedes-benz.com/ pentru organizația Star Assembly SRL
(Sebeș). Nu folosim conturi, cookie-uri sau API-uri private.

Înainte de scraper am verificat pe peviitor:
  - `/v1/search/?company=STAR%20ASSEMBLY&page=1&rows=100` -> 404 (0 joburi);
  - `/v1/firme/company/?cif=31875758` -> fără `scraperFile`.
Deci nu dublăm niciun scraper existent.

Reguli respectate:
  - numai GET public către sursă;
  - GDPR: nu citim și nu salvăm date de contact, CV-uri sau aplicări;
  - încărcăm doar joburile publicate în ultimele 180 de zile;
  - dry-run implicit, `--upload` explicit.

Rulare:
    python scraper.py            # dry run, nimic nu se trimite
    python scraper.py --upload   # trimite joburile către peviitor
"""

import html
import json
import re
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

CIF = "31875758"
COMPANY = "STAR ASSEMBLY SRL"
SEARCH_ENDPOINT = "https://jobs.api.mercedes-benz.com/search"
UPLOAD_URL = "https://api.peviitor.ro/v1/scraper/jobs/upload/"
USER_AGENT = "star-assembly-srl-python-scraper"
FRESH_DAYS = 180

# Filtrul observat în traficul paginii de căutare Mercedes-Benz pentru Star Assembly.
ORGANIZATION_MEMBER_CODES = ["RO515800A", "RO515800B"]
PARENT_ORGANIZATION = "156"
TARGET_GROUP = "3"
LANGUAGE = "EN"

ACCEPTED_EMPLOYERS = ("STAR ASSEMBLY SRL", "Star Assembly SRL", "SC STAR ASSEMBLY SRL")
LOCALITY_FIXES = {
    "Sebes": "Sebeș",
    "SEBES": "Sebeș",
    "Sebeş": "Sebeș",
    "Sebeș": "Sebeș",
}
TAG_RE = re.compile(r"<[^>]+>")
DIACRITICS = str.maketrans({
    "Ă": "A", "ă": "A", "Â": "A", "â": "A", "Î": "I", "î": "I",
    "Ș": "S", "ș": "S", "Ş": "S", "ş": "S", "Ț": "T", "ț": "T",
    "Ţ": "T", "ţ": "T",
})


def fetch_text(url):
    """Download a public page/API response with a plain GET."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=90) as response:
        return response.read().decode("utf-8", "replace")


def clean_text(value):
    """Strip HTML tags, decode entities and collapse whitespace."""
    if not isinstance(value, str):
        return ""
    return " ".join(html.unescape(TAG_RE.sub(" ", value)).split())


def normalize_company(value):
    """'SC STAR ASSEMBLY SRL' -> 'STARASSEMBLYSRL'."""
    text = clean_text(value).upper().translate(DIACRITICS)
    text = re.sub(r"[^A-Z0-9]+", " ", text).strip()
    text = re.sub(r"^(SC|S C)\s+", "", text)
    text = re.sub(r"\s+(SRL|S R L|SR L)$", "", text)
    return re.sub(r"\s+", "", text)


def search_params():
    """Return the JSON payload used by the public Mercedes-Benz job search."""
    return {
        "LanguageCode": LANGUAGE,
        "SearchParameters": {
            "FirstItem": 1,
            "CountItem": 100,
            "Sort": [{"Criterion": "PublicationStartDate", "Direction": "DESC"}],
            "MatchedObjectDescriptor": [
                "ID", "PositionID", "PositionTitle", "PositionURI", "OrganizationName",
                "PositionLocation.CityName", "PositionLocation.DisplayName",
                "ParentOrganizationName", "PositionSchedule.Name",
                "PublicationStartDate", "PublicationChannel.StartDate",
            ],
        },
        "SearchCriteria": [
            {"CriterionName": "PublicationLanguage.Code", "CriterionValue": [LANGUAGE]},
            {"CriterionName": "OrganizationMemberCode", "CriterionValue": ORGANIZATION_MEMBER_CODES},
            {"CriterionName": "ParentOrganization", "CriterionValue": [PARENT_ORGANIZATION]},
            {"CriterionName": "TargetGroup.Code", "CriterionValue": [TARGET_GROUP]},
        ],
    }


def search_url():
    """Build the public GET URL for the Star Assembly job search."""
    payload = json.dumps(search_params(), separators=(",", ":"), ensure_ascii=False)
    return SEARCH_ENDPOINT + "?data=" + urllib.parse.quote(payload)


def normalize_locality(raw):
    """'Sebes' -> 'Sebeș' (forma din registrul ANAF)."""
    locality = clean_text(raw).split(",")[0].strip()
    return LOCALITY_FIXES.get(locality, locality)


def parse_job(descriptor):
    """Extract the peviitor-relevant fields from one API descriptor."""
    descriptor = descriptor or {}
    location = descriptor.get("PositionLocation") or []
    if isinstance(location, list):
        location = location[0] if location else {}
    if not isinstance(location, dict):
        location = {}
    channel = descriptor.get("PublicationChannel") or []
    if isinstance(channel, list):
        channel = channel[0] if channel else {}
    if not isinstance(channel, dict):
        channel = {}
    posted = clean_text(descriptor.get("PublicationStartDate") or channel.get("StartDate"))
    return {
        "url": clean_text(descriptor.get("PositionURI", "")),
        "title": clean_text(descriptor.get("PositionTitle", "")),
        "posted": posted[:10],
        "employer": clean_text(descriptor.get("ParentOrganizationName", "")),
        "locality": normalize_locality(location.get("CityName") or location.get("DisplayName")),
    }


def is_target_job(job):
    """Only accept jobs whose parent organization is Star Assembly SRL."""
    accepted = {normalize_company(name) for name in ACCEPTED_EMPLOYERS}
    return normalize_company(job.get("employer", "")) in accepted


def is_fresh(job, today=None):
    """Only jobs posted in the last 180 days may be uploaded."""
    today = today or date.today()
    try:
        posted = date.fromisoformat(job.get("posted", ""))
    except ValueError:
        return False
    return timedelta(days=0) <= today - posted <= timedelta(days=FRESH_DAYS)


def build_job(job):
    """Convert one API job into the peviitor JSON format (no personal data)."""
    return {
        "url": job["url"],
        "title": job["title"],
        "company": COMPANY,
        "cif": CIF,
        "location": [job["locality"]],
        "date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": "scraped",
    }


def upload(jobs):
    """Send the jobs to peviitor and return the API's answer."""
    body = json.dumps(jobs, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        UPLOAD_URL,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8")


def main():
    raw = fetch_text(search_url())
    data = json.loads(raw)
    result = data.get("SearchResult") or {}
    items = result.get("SearchResultItems") or []
    parsed = [parse_job(item.get("MatchedObjectDescriptor")) for item in items]
    target = [job for job in parsed if is_target_job(job)]

    today = date.today()
    fresh = [job for job in target if is_fresh(job, today)]
    stale = [job for job in target if not is_fresh(job, today)]
    peviitor_jobs = [build_job(job) for job in fresh]

    print(f"Sursa: {search_url()}")
    print(f"Joburi returnate de API: {len(items)}")
    print(f"Joburi ale entității {COMPANY} (CIF {CIF}): {len(target)}")
    print(f"Alți angajatori: {len(parsed) - len(target)}")
    print(f"Proaspete (<= {FRESH_DAYS} zile): {len(fresh)} | Mai vechi: {len(stale)}")

    if stale:
        print("\nJoburi mai vechi de 180 de zile (nu se încarcă):")
        for job in stale:
            print(f"  - {job['title']} | {job['locality']} | publicat {job['posted']}")

    print("\nJSON pentru peviitor:")
    print(json.dumps(peviitor_jobs, indent=2, ensure_ascii=False))

    if "--upload" in sys.argv:
        if peviitor_jobs:
            print("Uploading...")
            print(upload(peviitor_jobs))
        else:
            print("No valid jobs - nothing to upload.")
    else:
        print("DRY RUN - nothing was sent. Run with --upload to send the jobs.")


if __name__ == "__main__":
    main()
