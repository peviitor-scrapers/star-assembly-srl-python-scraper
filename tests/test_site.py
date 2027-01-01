"""Star Assembly on the Mercedes-Benz portal (ported from the previous scraper's tests;
the 180-day rule is gone)."""

import json
import urllib.parse

import pytest

from scraper import site
from scraper.sources import SourceError

API = "https://jobs.api.mercedes-benz.com/search"


def job(employer="Star Assembly SRL", title="Consilier Juridic",
        url="https://jobs.mercedes-benz.com/consilier-juridic-244043-STA0000103"):
    return {
        "ID": "244043",
        "PositionTitle": title,
        "PositionURI": url,
        "ParentOrganizationName": employer,
        "PositionLocation": [{"CityName": "Sebes", "DisplayName": "Star Assembly SRL, Sebeș"}],
        "PublicationStartDate": "2025-01-10",
    }


def payload(jobs):
    return {"SearchResult": {"SearchResultCount": len(jobs),
                             "SearchResultItems": [{"MatchedObjectDescriptor": j} for j in jobs]}}


class Resp:
    def __init__(self, text, status=200):
        self.text, self.status_code = text, status


def test_search_url_targets_star_assembly():
    data = json.loads(urllib.parse.unquote(site.search_url(API).split("?data=", 1)[1]))
    criteria = {c["CriterionName"]: c["CriterionValue"] for c in data["SearchCriteria"]}
    assert criteria["OrganizationMemberCode"] == ["RO515800A", "RO515800B"]
    assert criteria["ParentOrganization"] == ["156"]


def test_parse_job_fields_and_sebes_with_diacritics():
    parsed = site.parse_job(job())
    assert parsed["title"] == "Consilier Juridic"
    assert parsed["locality"] == "Sebeș"
    assert parsed["url"].startswith("https://jobs.mercedes-benz.com/")


def test_missing_fields_do_not_crash():
    assert site.parse_job({})["locality"] == ""


def test_only_star_assembly_is_kept():
    assert site.is_target_job(site.parse_job(job(employer="SC STAR ASSEMBLY SRL")))
    assert not site.is_target_job(site.parse_job(job(employer="Star Transmission SRL")))


def test_old_jobs_are_kept_now_there_is_no_180_day_rule():
    jobs = site.find_jobs(payload([job(), job(employer="Star Transmission SRL",
                                              url="https://jobs.mercedes-benz.com/other")]))
    assert jobs == [{"url": "https://jobs.mercedes-benz.com/consilier-juridic-244043-STA0000103",
                     "title": "Consilier Juridic", "workmode": "on-site", "location": ["Sebeș"]}]


def test_no_results_is_a_clear_zero():
    assert site.find_jobs(payload([])) == []


def test_results_but_none_star_assembly_is_an_error():
    with pytest.raises(SourceError):
        site.find_jobs(payload([job(employer="Star Transmission SRL")]))


def test_answer_without_search_result_is_an_error():
    with pytest.raises(SourceError):
        site.find_jobs({"Error": "x"})


def test_fetch_jobs_reads_the_api(monkeypatch):
    seen = {}

    def get(url, label="", headers=None):
        seen["url"], seen["ua"] = url, (headers or {}).get("User-Agent", "")
        return Resp(json.dumps(payload([job()])))

    monkeypatch.setattr(site.fetch, "get", get)
    assert len(site.fetch_jobs({"url": API})) == 1
    assert seen["url"].startswith(API + "?data=") and seen["ua"].startswith("Mozilla/5.0")


def test_html_instead_of_json_is_an_error(monkeypatch):
    monkeypatch.setattr(site.fetch, "get", lambda url, label="", headers=None: Resp("<html>blocked</html>"))
    with pytest.raises(SourceError, match="JSON"):
        site.fetch_jobs({"url": API})


def test_http_error_is_an_error(monkeypatch):
    monkeypatch.setattr(site.fetch, "get", lambda url, label="", headers=None: Resp("", 503))
    with pytest.raises(SourceError):
        site.fetch_jobs({"url": API})
