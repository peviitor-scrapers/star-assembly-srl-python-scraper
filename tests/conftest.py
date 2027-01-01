from pathlib import Path

import pytest

_FIXTURES = Path(__file__).parent / "fixtures"

# A generic example selector cascade. The template's config/scraper.json ships
# {{PLACEHOLDER}} selectors, so tests pass their own explicitly.
EXAMPLE_SELECTORS = {
    "jobArticle": [".job", "[class*='job']", ".vacancy, .position, .listing-item"],
    "jobTitle": [".job__title", "h1, h2, h3, h4", "[itemprop='title'], [aria-label]", "a"],
    "jobMeta": [".job__meta", "p, .meta, [class*='deadline']"],
}


@pytest.fixture
def selectors():
    return EXAMPLE_SELECTORS


@pytest.fixture
def fixture_html():
    """Return the text of a fixture file under tests/fixtures/."""
    def _load(name: str) -> str:
        return (_FIXTURES / name).read_text(encoding="utf-8")
    return _load


@pytest.fixture(autouse=True)
def no_post_scrape_check_in_generic_tests(monkeypatch):
    """The template's generic run() tests fake an index that stays empty after upload.
    tests/test_sources.py turns the post-scrape check back on with a fake index that remembers."""
    from scraper import main
    monkeypatch.setitem(main.scraper, "postScrapeCheck", False)


@pytest.fixture(autouse=True)
def generic_tests_use_the_default_pipeline(monkeypatch):
    """The generic run() tests exercise the careers page, whatever this company's own
    config/scraper.json pipeline is (a derived repo may read a persistent page).
    tests/test_sources.py and tests/test_config_pipeline.py set or read the real pipeline."""
    from scraper import main, sources
    monkeypatch.setitem(main.scraper, "pipeline", list(sources.DEFAULT_PIPELINE))
