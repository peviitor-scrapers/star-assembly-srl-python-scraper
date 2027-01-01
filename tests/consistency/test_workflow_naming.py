"""Consistency tests for .github/workflows/ naming, plus a check that company.json's
scraperFile is the URL of this scraper's GitHub repository."""

from __future__ import annotations

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORKFLOWS_DIR = ROOT / ".github" / "workflows"

_WORKFLOW_LINK_RX = re.compile(r"actions/workflows/([a-zA-Z0-9_.-]+\.yml)")


def _workflow_files() -> list[str]:
    return sorted(f.name for f in WORKFLOWS_DIR.glob("*.yml"))


def test_workflow_files_follow_naming_convention():
    files = _workflow_files()
    assert files, "no workflow files found"
    for f in files:
        assert re.match(r"^[a-z0-9]+(-[a-z0-9]+)*\.yml$", f), \
            f"{f} should be lowercase, hyphen-separated, and end in .yml"


def test_no_generic_test_yml():
    assert "test.yml" not in _workflow_files(), \
        "workflow files should be named for what they do, not a generic 'test.yml'"


def test_company_scraper_file_is_this_repository():
    """scraperFile = https://github.com/<owner>/<repo> (decision 2027-01-01), never a workflow link."""
    import json
    company = json.loads((ROOT / "config" / "company.json").read_text(encoding="utf-8"))
    value = company.get("scraperFile", "")
    if "{{" in value:
        return  # the template itself, not yet derived
    assert re.fullmatch(r"https://github\.com/[A-Za-z0-9-]+/[A-Za-z0-9._-]+", value), \
        f"config/company.json scraperFile must be the repository URL, got {value!r}"
    assert "/actions/" not in value and "raw" not in value
