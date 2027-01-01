"""peviitor API client — all Solr access goes through api.peviitor.ro.

Mirrors the JS template's ``scraper/api.js``. Every call uses ``fetch.request``
so transient API failures retry with backoff.
"""

from __future__ import annotations

import json
import logging

from . import fetch

log = logging.getLogger("scraper.api")

API_BASE = "https://api.peviitor.ro/v1"


def api_cif(cif: str | int) -> str:
    """The CIF exactly as peviitor stores it: digits only, no leading zeros, 2-13 digits.

    Never zero-padded: the index keeps RURIS IMPEX as "5045437", and "05045437" matches
    nothing (a 7-digit company would look empty and get a duplicate company record)."""
    text = str(cif).strip()
    if not text.isdigit():
        raise ValueError(f"CIF must be digits only, got {cif!r}")
    text = str(int(text))
    if not 2 <= len(text) <= 13:
        raise ValueError(f"CIF must have 2-13 digits, got {cif!r}")
    return text


def query_solr(cif: str | int) -> dict:
    """Return ``{"numFound": int, "docs": [...]}`` for a company CIF."""
    url = f"{API_BASE}/scraper/jobs/?cif={api_cif(cif)}&rows=500"
    resp = fetch.get(url, label="jobs query")
    if resp.status_code == 404 and "no jobs" in resp.text.lower():
        # the API answers 404 {"error": "No jobs for CIF ..."} for a company that has no jobs yet
        return {"numFound": 0, "docs": []}
    if not resp.ok:
        raise RuntimeError(f"API jobs query error: {resp.status_code} - {resp.text}")
    data = resp.json()
    return {"numFound": data.get("total", 0), "docs": data.get("data", [])}


def upsert_jobs(jobs: list[dict]) -> None:
    payload = [{**job, "cif": api_cif(job["cif"])} for job in jobs]
    resp = fetch.post(
        f"{API_BASE}/scraper/jobs/upload/",
        label="jobs upload",
        headers={"Content-Type": "application/json"},
        data=json.dumps(payload),
    )
    if not resp.ok:
        raise RuntimeError(f"API jobs upload error: {resp.status_code} - {resp.text}")
    count = resp.json().get("count", len(jobs))
    log.info("upserted %d jobs via API", count)


def delete_job_by_url(url: str) -> None:
    resp = fetch.request(
        "DELETE",
        f"{API_BASE}/scraper/jobs/delete/",
        label="job delete",
        headers={"Content-Type": "application/json"},
        data=json.dumps({"url": url}),
    )
    if resp.status_code == 404:
        return
    if not resp.ok:
        raise RuntimeError(f"API jobs delete error: {resp.status_code} - {resp.text}")


def delete_jobs_by_cif(cif: str | int) -> None:
    """Delete every job under a CIF (used only when ANAF reports the company inactive)."""
    resp = fetch.request(
        "DELETE",
        f"{API_BASE}/cleanjobs/",
        label="jobs delete by cif",
        headers={"Content-Type": "application/json"},
        data=json.dumps({"cif": api_cif(cif)}),
    )
    if resp.status_code == 404:
        return
    if not resp.ok:
        raise RuntimeError(f"API jobs delete-by-cif error: {resp.status_code} - {resp.text}")


def upsert_company(company_doc: dict) -> None:
    """PUT a company record to peviitor's index (``firme/company/add``)."""
    payload = {**company_doc, "id": api_cif(company_doc["id"])}
    resp = fetch.request(
        "PUT",
        f"{API_BASE}/firme/company/add/",
        label="company upsert",
        headers={"Content-Type": "application/json"},
        data=json.dumps(payload),
    )
    if not resp.ok:
        raise RuntimeError(f"API company upsert error: {resp.status_code} - {resp.text}")
    data = resp.json()
    if not data.get("success"):
        raise RuntimeError(f"API company upsert failed: {data}")
    log.info('company "%s" upserted via API', company_doc.get("company"))
