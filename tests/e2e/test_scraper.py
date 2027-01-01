"""End-to-end test: run every source configured in config/scraper.json -> pipeline against the
real site (careers page with cards, persistent careers page, or both).

The pipeline is read from the file, not from the in-memory config, because the generic tests'
fixtures replace the in-memory pipeline with the default one.

Self-skips (rather than fails) while this is still the template itself (placeholders) or when
the site isn't reachable, so CI for the template stays green.
"""

from __future__ import annotations

import json
import socket
from pathlib import Path
from urllib.parse import urlparse

import pytest

from scraper import sources
from scraper.main import scrape_careers

CONFIG = json.loads((Path(__file__).resolve().parents[2] / "config" / "scraper.json").read_text(encoding="utf-8"))
PIPELINE = CONFIG.get("pipeline") or [{"type": "careers"}]


def _is_placeholder(value: str) -> bool:
    return isinstance(value, str) and value.startswith("{{")


def _reachable(host: str, port: int = 443, timeout: float = 5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _page_url(spec: dict) -> str:
    return CONFIG["sources"]["listing"] if spec["type"] == "careers" else spec.get("url", "")


@pytest.mark.parametrize("spec", PIPELINE, ids=[s["type"] for s in PIPELINE])
def test_each_configured_source_finds_jobs_on_the_real_site(spec):
    url = _page_url(spec)
    if _is_placeholder(url):
        pytest.skip("template not yet derived -- config/scraper.json still has placeholders")
    host = urlparse(url).netloc
    if not host or not _reachable(host):
        pytest.skip(f"{host or url} not reachable")

    if spec["type"] == "careers":
        jobs = scrape_careers()
    elif spec["type"] == "site":
        from scraper import site
        jobs = site.fetch_jobs(spec)
    else:
        jobs = sources.persistent_jobs(spec)
    assert jobs, f"expected at least one job from the {spec['type']} source ({url})"

    urls = {j["url"] for j in jobs}
    assert len(urls) == len(jobs), "duplicate job URLs found"
    for job in jobs:
        assert job["title"]
        assert job["url"].startswith("http")
