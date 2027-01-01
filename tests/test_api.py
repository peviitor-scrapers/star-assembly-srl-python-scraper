"""scraper.api -- the peviitor v1 API client (query/upsert/delete)."""

import json

import pytest

from scraper import api


def test_api_cif_is_never_zero_padded():
    assert api.api_cif("5045437") == "5045437"   # RURIS IMPEX: 7 digits in the index
    assert api.api_cif("05045437") == "5045437"
    assert api.api_cif(12345678) == "12345678"
    assert api.api_cif(" 39040710 ") == "39040710"


@pytest.mark.parametrize("bad", ["", "1", "RO123", "12345678901234"])
def test_api_cif_rejects_what_the_api_rejects(bad):
    with pytest.raises(ValueError):
        api.api_cif(bad)


def test_query_solr(requests_mock):
    requests_mock.get(
        f"{api.API_BASE}/scraper/jobs/?cif=12345678&rows=500",
        json={"total": 2, "data": [{"url": "a"}, {"url": "b"}]},
    )
    result = api.query_solr("12345678")
    assert result == {"numFound": 2, "docs": [{"url": "a"}, {"url": "b"}]}


def test_query_solr_company_without_jobs_is_empty_not_an_error(requests_mock):
    requests_mock.get(
        f"{api.API_BASE}/scraper/jobs/?cif=12345678&rows=500",
        status_code=404,
        json={"error": "No jobs for CIF 12345678", "code": 404},
    )
    assert api.query_solr("12345678") == {"numFound": 0, "docs": []}


def test_query_solr_other_404_still_fails(requests_mock):
    requests_mock.get(f"{api.API_BASE}/scraper/jobs/?cif=12345678&rows=500", status_code=404, text="Not Found")
    with pytest.raises(RuntimeError, match="API jobs query error: 404"):
        api.query_solr("12345678")


def test_upsert_jobs_sends_the_cif_unpadded(requests_mock):
    m = requests_mock.post(f"{api.API_BASE}/scraper/jobs/upload/", json={"count": 1})
    api.upsert_jobs([{"cif": "123", "title": "X"}])
    sent = json.loads(m.last_request.body)
    assert sent[0]["cif"] == "123"


def test_delete_job_by_url_treats_404_as_success(requests_mock):
    requests_mock.delete(f"{api.API_BASE}/scraper/jobs/delete/", status_code=404)
    api.delete_job_by_url("https://example.com/jobs/gone/")  # must not raise


def test_delete_job_by_url_raises_on_error(requests_mock):
    requests_mock.delete(f"{api.API_BASE}/scraper/jobs/delete/", status_code=500, text="boom")
    with pytest.raises(RuntimeError):
        api.delete_job_by_url("https://example.com/jobs/x/")


def test_delete_jobs_by_cif_sends_the_cif_unpadded(requests_mock):
    m = requests_mock.delete(f"{api.API_BASE}/cleanjobs/", json={"success": True})
    api.delete_jobs_by_cif("123")
    sent = json.loads(m.last_request.body)
    assert sent["cif"] == "123"


def test_delete_jobs_by_cif_treats_404_as_success(requests_mock):
    requests_mock.delete(f"{api.API_BASE}/cleanjobs/", status_code=404)
    api.delete_jobs_by_cif("12345678")  # must not raise


def test_upsert_company_sends_the_id_unpadded_and_requires_success_flag(requests_mock):
    m = requests_mock.put(f"{api.API_BASE}/firme/company/add/", json={"success": True})
    api.upsert_company({"id": "123", "company": "ACME SRL"})
    sent = json.loads(m.last_request.body)
    assert sent["id"] == "123"
    assert sent["company"] == "ACME SRL"


def test_upsert_company_raises_when_api_reports_failure(requests_mock):
    requests_mock.put(f"{api.API_BASE}/firme/company/add/", json={"success": False, "error": "bad doc"})
    with pytest.raises(RuntimeError):
        api.upsert_company({"id": "12345678", "company": "ACME SRL"})


def test_upsert_company_raises_on_http_error(requests_mock):
    requests_mock.put(f"{api.API_BASE}/firme/company/add/", status_code=500, text="boom")
    with pytest.raises(RuntimeError):
        api.upsert_company({"id": "12345678", "company": "ACME SRL"})
