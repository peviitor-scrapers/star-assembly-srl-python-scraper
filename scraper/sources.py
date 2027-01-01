"""Job SOURCES: one scraper = a list of sources, chosen in config/scraper.json -> "pipeline".

    "pipeline": [
      {"type": "careers"},                                   # own careers page with job cards
      {"type": "persistent", "url": "...", "roles": [...]},  # own careers page that asks for CVs
      {"type": "site", "url": "...", "ownPrefix": "..."}     # own careers page read by scraper/site.py
    ]

Only the company's OWN careers pages are scraped. Platforms (ANOFM, eJobs, BestJobs...) are
the general scrapers' job.

Every source follows ONE contract:
  * returns the list of jobs it found;
  * returns [] only when the source clearly says "zero jobs";
  * RAISES SourceError when the page / API is no longer recognised. Unrecognised is never "zero".
Every source also owns a URL prefix: stale-job deletion for a source only touches URLs under its
prefix, and only when that source succeeded in this run.

No "pipeline" key = careers page.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass, field

from bs4 import BeautifulSoup

from . import fetch
from .config import scraper
from .parse import slugify

log = logging.getLogger(__name__)

DEFAULT_PIPELINE = [{"type": "careers"}]


class SourceError(RuntimeError):
    """A source could not be read as it was configured: nothing from it is uploaded or deleted."""


@dataclass
class SourceResult:
    kind: str
    prefix: str
    jobs: list = field(default_factory=list)
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error


def pipeline() -> list[dict]:
    return scraper.get("pipeline") or DEFAULT_PIPELINE


# ---------- helpers ----------

def normalize(text: str) -> str:
    """Lowercase, no diacritics, single spaces: for comparing page text with stored evidence."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", text).strip().lower()


def page_text(html: str) -> str:
    soup = BeautifulSoup(html or "", "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return normalize(soup.get_text(" "))


def _get_html(url: str, label: str) -> str:
    resp = fetch.get(url, label=label)
    if resp.status_code != 200:
        raise SourceError(f"{label}: HTTP {resp.status_code} for {url}")
    return resp.text


# ---------- persistent roles ----------

def persistent_jobs(spec: dict) -> list[dict]:
    """Roles named in the page's text (no job cards). Each role keeps its evidence: the exact
    phrase from the page. A role whose evidence is gone is dropped (it becomes stale). When NO
    evidence is left at all, the page changed: SourceError, nothing deleted."""
    url = spec["url"]
    text = page_text(_get_html(url, "persistent"))
    roles = spec.get("roles") or []
    if not roles:
        raise SourceError("persistent source has no roles configured")
    found = [r for r in roles if normalize(r.get("evidence", "")) in text]
    if not found:
        raise SourceError(f"persistent: none of the {len(roles)} role phrase(s) is on {url} any more")
    return [{"url": f"{url}#{slugify(r['title']) or 'job'}", "title": r["title"],
             **({"workmode": r["workmode"]} if r.get("workmode") else {})}
            for r in found]


# ---------- runner ----------

def _prefix(spec: dict, careers_prefix: str) -> str:
    kind = spec.get("type", "")
    if kind == "careers":
        return careers_prefix
    return spec.get("ownPrefix") or spec.get("url", "")


def run_sources(cif: str, careers_runner, careers_prefix: str) -> list[SourceResult]:
    """Run every source; a failing source is recorded, never fatal for the others."""
    results = []
    for spec in pipeline():
        kind = spec.get("type", "")
        try:
            if kind == "careers":
                jobs = careers_runner()
                if not jobs and not spec.get("allowEmpty"):
                    raise SourceError("careers: 0 jobs (a broken selector is likelier than no jobs)")
            elif kind == "persistent":
                jobs = persistent_jobs(spec)
            elif kind == "site":
                from . import site  # late import: site.py imports SourceError from here
                jobs = site.fetch_jobs(spec)
            else:
                raise SourceError(f"unknown source type {kind!r} (only careers, persistent and site)")
            results.append(SourceResult(kind, _prefix(spec, careers_prefix), jobs))
            log.info("source %-10s ok: %d job(s)", kind, len(jobs))
        except Exception as exc:  # noqa: BLE001 - one source must not stop the others
            results.append(SourceResult(kind, _prefix(spec, careers_prefix), error=str(exc)))
            log.warning("source %-10s FAILED: %s", kind, exc)
    return results
