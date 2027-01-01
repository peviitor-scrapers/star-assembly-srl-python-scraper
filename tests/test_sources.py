"""The unified model: sources, their contract, how run() combines them, location and salary."""

from datetime import date

import pytest

from scraper import api, company as company_validation, job_validator, main, sources
from scraper.validate import CanaryError

CAREERS = "https://firma.example.ro/cariere/"
PERSISTENT = "https://firma.example.ro/alatura-te"


class FakeResp:
    def __init__(self, text="", status=200, data=None):
        self.text, self.status_code, self._data = text, status, data

    def json(self):
        if self._data is None:
            raise ValueError("not json")
        return self._data


# ---------- persistent ----------

ROLES = [{"title": "Inginer geotehnist", "evidence": "ingineriei civile și geotehnice"},
         {"title": "Operator", "evidence": "operatorii"}]


def page(monkeypatch, html, status=200):
    monkeypatch.setattr(sources.fetch, "get", lambda url, label="": FakeResp(html, status))


def test_persistent_roles_found_get_fragment_urls(monkeypatch):
    page(monkeypatch, "<p>Încurajăm profesioniștii în domeniul ingineriei civile si geotehnice "
                      "cât și pe operatorii să depună CV-uri</p>")
    jobs = sources.persistent_jobs({"url": "https://x.ro/echipa", "roles": ROLES})
    assert [j["url"] for j in jobs] == ["https://x.ro/echipa#inginer-geotehnist", "https://x.ro/echipa#operator"]


def test_persistent_role_whose_phrase_is_gone_is_dropped(monkeypatch):
    page(monkeypatch, "<p>Căutăm operatorii harnici.</p>")
    assert [j["title"] for j in sources.persistent_jobs({"url": "https://x.ro/e", "roles": ROLES})] == ["Operator"]


def test_persistent_page_without_any_phrase_is_an_error_not_zero(monkeypatch):
    page(monkeypatch, "<p>Pagina a fost refăcută.</p>")
    with pytest.raises(sources.SourceError):
        sources.persistent_jobs({"url": "https://x.ro/e", "roles": ROLES})


def test_persistent_http_error_is_an_error(monkeypatch):
    page(monkeypatch, "", status=503)
    with pytest.raises(sources.SourceError):
        sources.persistent_jobs({"url": "https://x.ro/e", "roles": ROLES})


# ---------- location and salary ----------

def test_location_rule(monkeypatch):
    monkeypatch.setitem(main.scraper, "defaultLocation", ["Oradea"])
    assert main._location({"location": [], "workmode": "remote"}) == ["România"]
    assert main._location({"location": ["Cluj-Napoca"]}) == ["Cluj-Napoca"]
    assert main._location({"location": []}) == ["Oradea"]          # on-site, no city -> seat
    assert main._location({"location": ["Nowhere"]}) == ["Oradea"]  # unknown place -> seat


def test_salary_is_kept_exactly_as_written():
    for raw in ("1-7300", "1 - 7300 RON", "negociabil"):
        assert main._to_job_model({"url": "u", "title": "t", "salary": raw}, "1", "A")["salary"] == raw
    assert "salary" not in main._to_job_model({"url": "u", "title": "t", "salary": "  "}, "1", "A")


# ---------- run(): combining sources ----------

@pytest.fixture
def world(monkeypatch, tmp_path):
    """A fake index that remembers uploads, so the post-scrape check sees real state."""
    monkeypatch.chdir(tmp_path)
    index = {f"{CAREERS}old/", f"{PERSISTENT}#zidar"}
    log = {"upserts": [], "deleted": []}

    def upsert(jobs):
        log["upserts"].append(jobs)
        index.update(j["url"] for j in jobs)

    def delete(url):
        log["deleted"].append(url)
        index.discard(url)

    monkeypatch.setattr(main, "OWN_URL_PREFIX", CAREERS)
    monkeypatch.setattr(api, "query_solr", lambda cif: {"numFound": len(index), "docs": [{"url": u} for u in index]})
    monkeypatch.setattr(api, "upsert_jobs", upsert)
    monkeypatch.setattr(api, "delete_job_by_url", delete)
    monkeypatch.setattr(api, "upsert_company", lambda doc: None)
    monkeypatch.setattr(job_validator, "validate_by_content",
                        lambda url, **kw: {"url": url, "status": "active", "httpStatus": 200, "title": None, "error": None})
    monkeypatch.setattr(company_validation, "validate_and_get_company",
                        lambda **kw: {"status": "active", "company": "FIRMA SRL", "cif": "12345678", "address": ""})
    monkeypatch.setitem(main.scraper, "staleJobDeletion", True)
    monkeypatch.setitem(main.scraper, "postScrapeCheck", True)
    monkeypatch.setitem(main.scraper, "pipeline", [{"type": "careers"}, {"type": "persistent", "url": PERSISTENT,
                                                                         "roles": ROLES}])
    return log


def persistent_returns(monkeypatch, jobs=None, error=None):
    def fake(spec):
        if error:
            raise sources.SourceError(error)
        return jobs or []
    monkeypatch.setattr(sources, "persistent_jobs", fake)


def test_both_sources_work_and_each_deletes_only_its_own_stale_jobs(monkeypatch, world):
    monkeypatch.setattr(main, "scrape_careers", lambda: [{"url": f"{CAREERS}new/", "title": "Sudor"}])
    persistent_returns(monkeypatch, [{"url": f"{PERSISTENT}#operator", "title": "Operator"}])
    assert main.run() == 2
    assert sorted(world["deleted"]) == sorted([f"{PERSISTENT}#zidar", f"{CAREERS}old/"])


def test_failed_careers_page_still_uploads_the_other_source_deletes_nothing_of_its_own_and_fails(monkeypatch, world):
    monkeypatch.setattr(main, "scrape_careers", lambda: [])  # broken page
    persistent_returns(monkeypatch, [{"url": f"{PERSISTENT}#operator", "title": "Operator"}])
    with pytest.raises(CanaryError, match="careers"):
        main.run()
    assert world["upserts"][0][0]["url"] == f"{PERSISTENT}#operator"
    assert f"{CAREERS}old/" not in world["deleted"]       # the careers source failed: its jobs stay
    assert world["deleted"] == [f"{PERSISTENT}#zidar"]     # the persistent source worked


def test_every_source_failing_writes_nothing(monkeypatch, world):
    monkeypatch.setattr(main, "scrape_careers", lambda: [])
    persistent_returns(monkeypatch, error="page changed")
    with pytest.raises(CanaryError, match="every source failed"):
        main.run()
    assert world["upserts"] == [] and world["deleted"] == []


def test_platform_sources_are_refused(monkeypatch, world):
    monkeypatch.setitem(main.scraper, "pipeline", [{"type": "platform", "url": "https://www.ejobs.ro/x"}])
    with pytest.raises(CanaryError, match="only careers, persistent and site"):
        main.run()
    assert world["upserts"] == [] and world["deleted"] == []


def test_post_scrape_check_fails_when_the_index_does_not_show_the_upload(monkeypatch, world):
    monkeypatch.setitem(main.scraper, "pipeline", [{"type": "careers"}])
    monkeypatch.setattr(main, "scrape_careers", lambda: [{"url": f"{CAREERS}new/", "title": "Sudor"}])
    monkeypatch.setattr(api, "upsert_jobs", lambda jobs: None)  # API swallowed the upload
    with pytest.raises(RuntimeError, match="post-scrape check"):
        main.run()


def test_site_source_uploads_its_jobs_and_deletes_only_under_its_prefix(monkeypatch, world):
    from scraper import site
    prefix = "https://firma.example.ro/wp-cariere/"
    monkeypatch.setitem(main.scraper, "pipeline", [{"type": "site", "url": prefix, "ownPrefix": prefix}])
    monkeypatch.setattr(site, "fetch_jobs", lambda spec: [{"url": f"{prefix}#sudor", "title": "Sudor"}])
    assert main.run() == 1
    assert world["deleted"] == []  # old jobs are under other prefixes: untouched


def test_failing_site_source_is_a_failure_not_zero_jobs(monkeypatch, world):
    from scraper import site

    def broken(spec):
        raise sources.SourceError("site: page changed")
    monkeypatch.setattr(site, "fetch_jobs", broken)  # whatever this repo's site.py does
    monkeypatch.setitem(main.scraper, "pipeline", [{"type": "site", "url": CAREERS, "ownPrefix": CAREERS}])
    with pytest.raises(CanaryError, match="every source failed"):
        main.run()
    assert world["deleted"] == []  # the careers-prefix job in the index is kept
