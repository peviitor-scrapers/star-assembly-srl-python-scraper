"""This repository's own config/scraper.json -> pipeline is well formed (no network)."""

import json
from pathlib import Path

import pytest

CONFIG = json.loads((Path(__file__).resolve().parent.parent / "config" / "scraper.json").read_text(encoding="utf-8"))
PIPELINE = CONFIG.get("pipeline") or [{"type": "careers"}]
TEMPLATE = "{{" in CONFIG.get("ownJobUrlPrefix", "")


def test_known_source_types_only():
    assert {s.get("type") for s in PIPELINE} <= {"careers", "persistent", "site"}


def test_every_source_type_at_most_once():
    kinds = [s["type"] for s in PIPELINE]
    assert len(kinds) == len(set(kinds))


@pytest.mark.parametrize("spec", [s for s in PIPELINE if s.get("type") == "persistent"])
def test_persistent_roles_have_a_title_and_an_exact_phrase(spec):
    assert spec.get("url", "").startswith("https://")
    assert spec.get("roles"), "a persistent source needs roles"
    for role in spec["roles"]:
        assert role.get("title", "").strip() and role.get("evidence", "").strip()


def test_careers_source_has_its_settings():
    if TEMPLATE or not any(s["type"] == "careers" for s in PIPELINE):
        pytest.skip("no careers source here (or the template itself)")
    assert CONFIG["sources"].get("listing") or CONFIG["sources"].get("sitemap")


@pytest.mark.parametrize("spec", [s for s in PIPELINE if s.get("type") == "site"])
def test_site_source_has_its_page_and_prefix(spec):
    assert spec.get("url", "").startswith("https://") and spec.get("ownPrefix", "").startswith("https://")
