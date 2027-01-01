"""STAR ASSEMBLY SRL (CIF 31875758), Sebeș: the Mercedes-Benz group careers portal.

The portal https://jobs.mercedes-benz.com/ loads its jobs from the public search API
https://jobs.api.mercedes-benz.com/search; this is the same query the portal sends for the
organisation Star Assembly SRL (member codes RO515800A/B). Only jobs whose
ParentOrganizationName is Star Assembly are kept. No account, cookie or private API is used.
robots.txt (checked 2027-01-01): the portal allows everything; the API host has none.

Contract: see scraper/sources.py.
  * answer is not the expected JSON                 -> SourceError
  * SearchResultCount 0 (the portal says: no jobs)  -> []
  * results, but none of them is Star Assembly      -> SourceError (the filter stopped matching)
"""

from __future__ import annotations

import html
import json
import re
import urllib.parse

from . import fetch
from .sources import SourceError

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 "
              "(compatible; peviitor-star-assembly-scraper)")
ORGANIZATION_MEMBER_CODES = ["RO515800A", "RO515800B"]
PARENT_ORGANIZATION = "156"
TARGET_GROUP = "3"
LANGUAGE = "EN"
ACCEPTED_EMPLOYERS = ("STAR ASSEMBLY SRL", "Star Assembly SRL", "SC STAR ASSEMBLY SRL")
LOCALITY_FIXES = {"Sebes": "Sebeș", "SEBES": "Sebeș", "Sebeş": "Sebeș"}
TAG_RE = re.compile(r"<[^>]+>")
DIACRITICS = str.maketrans({
    "Ă": "A", "ă": "A", "Â": "A", "â": "A", "Î": "I", "î": "I",
    "Ș": "S", "ș": "S", "Ş": "S", "ş": "S", "Ț": "T", "ț": "T", "Ţ": "T", "ţ": "T",
})


def clean_text(value) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(html.unescape(TAG_RE.sub(" ", value)).split())


def normalize_company(value) -> str:
    """'SC STAR ASSEMBLY SRL' -> 'STARASSEMBLY'."""
    text = clean_text(value).upper().translate(DIACRITICS)
    text = re.sub(r"[^A-Z0-9]+", " ", text).strip()
    text = re.sub(r"^(SC|S C)\s+", "", text)
    text = re.sub(r"\s+(SRL|S R L|SR L)$", "", text)
    return re.sub(r"\s+", "", text)


_ACCEPTED = {normalize_company(n) for n in ACCEPTED_EMPLOYERS}


def search_params() -> dict:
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


def search_url(endpoint: str) -> str:
    payload = json.dumps(search_params(), separators=(",", ":"), ensure_ascii=False)
    return endpoint + "?data=" + urllib.parse.quote(payload)


def normalize_locality(raw) -> str:
    locality = clean_text(raw).split(",")[0].strip()
    return LOCALITY_FIXES.get(locality, locality)


def parse_job(descriptor) -> dict:
    descriptor = descriptor or {}
    location = descriptor.get("PositionLocation") or []
    if isinstance(location, list):
        location = location[0] if location else {}
    if not isinstance(location, dict):
        location = {}
    return {
        "url": clean_text(descriptor.get("PositionURI", "")),
        "title": clean_text(descriptor.get("PositionTitle", "")),
        "employer": clean_text(descriptor.get("ParentOrganizationName", "")),
        "locality": normalize_locality(location.get("CityName") or location.get("DisplayName")),
    }


def is_target_job(job: dict) -> bool:
    return normalize_company(job.get("employer", "")) in _ACCEPTED


def find_jobs(data) -> list[dict]:
    """Jobs of Star Assembly from one API answer (see the contract above)."""
    result = data.get("SearchResult") if isinstance(data, dict) else None
    if not isinstance(result, dict) or "SearchResultItems" not in result:
        raise SourceError("site: the Mercedes-Benz API answer has no SearchResult -- the API changed")
    items = result.get("SearchResultItems") or []
    if not items:
        return []  # the portal itself says: no open job for this filter
    jobs = []
    for item in items:
        job = parse_job(item.get("MatchedObjectDescriptor") if isinstance(item, dict) else None)
        if not (job["url"] and job["title"] and is_target_job(job)):
            continue
        out = {"url": job["url"], "title": job["title"], "workmode": "on-site"}
        if job["locality"]:
            out["location"] = [job["locality"]]
        jobs.append(out)
    if not jobs:
        raise SourceError(f"site: {len(items)} result(s), none of them Star Assembly -- the filter stopped matching")
    return jobs


def fetch_jobs(spec: dict) -> list[dict]:
    url = search_url(spec["url"])
    resp = fetch.get(url, label="site", headers={"User-Agent": USER_AGENT,
                                                 "Accept": "application/json,*/*;q=0.8"})
    if resp.status_code != 200:
        raise SourceError(f"site: HTTP {resp.status_code} from the Mercedes-Benz API")
    if resp.text.lstrip()[:1] not in ("{", "["):
        raise SourceError(f"site: expected JSON from the Mercedes-Benz API, got {resp.text[:120]!r}")
    try:
        data = json.loads(resp.text)
    except ValueError as exc:
        raise SourceError(f"site: invalid JSON from the Mercedes-Benz API ({exc})") from exc
    return find_jobs(data)
