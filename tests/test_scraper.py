import io
import json
import sys
import unittest
import urllib.error
import urllib.parse
from contextlib import redirect_stdout
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import scraper  # noqa: E402


def api_payload(jobs=None):
    if jobs is None:
        jobs = [job()]
    return {"SearchResult": {"SearchResultCount": len(jobs), "SearchResultItems": [
        {"MatchedObjectDescriptor": j} for j in jobs
    ]}}


def job(employer="Star Assembly SRL", title="Consilier Juridic", posted=None,
        url="https://jobs.mercedes-benz.com/consilier-juridic-244043-STA0000103"):
    posted = posted or date.today().isoformat()
    return {
        "ID": "244043",
        "PositionTitle": title,
        "PositionURI": url,
        "ParentOrganizationName": employer,
        "PositionLocation": [{"CityName": "Sebes", "DisplayName": "Star Assembly SRL, Sebeș"}],
        "PublicationStartDate": posted,
    }


class TestSearchUrl(unittest.TestCase):
    def test_params_target_star_assembly(self):
        url = scraper.search_url()
        self.assertTrue(url.startswith(scraper.SEARCH_ENDPOINT + "?data="))
        data = json.loads(urllib.parse.unquote(url.split("?data=", 1)[1]))
        criteria = {c["CriterionName"]: c["CriterionValue"] for c in data["SearchCriteria"]}
        self.assertEqual(criteria["ParentOrganization"], ["156"])
        self.assertEqual(criteria["TargetGroup.Code"], ["3"])
        self.assertEqual(criteria["OrganizationMemberCode"], ["RO515800A", "RO515800B"])


class TestParseJob(unittest.TestCase):
    def test_fields(self):
        parsed = scraper.parse_job(job())
        self.assertEqual(parsed["title"], "Consilier Juridic")
        self.assertEqual(parsed["employer"], "Star Assembly SRL")
        self.assertEqual(parsed["locality"], "Sebeș")
        self.assertEqual(parsed["posted"], date.today().isoformat())
        self.assertTrue(parsed["url"].startswith("https://jobs.mercedes-benz.com/"))

    def test_missing_fields(self):
        parsed = scraper.parse_job({})
        self.assertEqual(parsed["locality"], "")
        self.assertEqual(parsed["posted"], "")


class TestValidation(unittest.TestCase):
    def test_target_only_star_assembly(self):
        self.assertTrue(scraper.is_target_job(scraper.parse_job(job())))
        self.assertTrue(scraper.is_target_job(scraper.parse_job(job(employer="SC STAR ASSEMBLY SRL"))))
        self.assertFalse(scraper.is_target_job(scraper.parse_job(job(employer="Star Transmission SRL"))))

    def test_legal_name_normalization(self):
        expected = scraper.normalize_company(scraper.COMPANY)
        self.assertEqual(scraper.normalize_company("Star Assembly SRL"), expected)
        self.assertNotEqual(scraper.normalize_company("ALTA FIRMA SRL"), expected)

    def test_fresh_180_days(self):
        today = date(2026, 11, 28)
        self.assertTrue(scraper.is_fresh({"posted": "2026-11-16"}, today))
        self.assertTrue(scraper.is_fresh({"posted": "2026-06-01"}, today))
        self.assertFalse(scraper.is_fresh(
            {"posted": (today - timedelta(days=181)).isoformat()}, today))
        self.assertFalse(scraper.is_fresh({"posted": ""}, today))


class TestBuildJob(unittest.TestCase):
    def test_fields(self):
        built = scraper.build_job(scraper.parse_job(job()))
        self.assertEqual(built["company"], "STAR ASSEMBLY SRL")
        self.assertEqual(built["cif"], "31875758")
        self.assertEqual(built["location"], ["Sebeș"])
        self.assertEqual(built["status"], "scraped")
        self.assertRegex(built["date"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

    def test_no_personal_data(self):
        built = scraper.build_job(scraper.parse_job(job()))
        for key in ("email", "phone", "cv", "person", "contact"):
            self.assertNotIn(key, built)


class TestRobustSource(unittest.TestCase):
    def test_anti_duplicate_endpoint_uses_cif(self):
        self.assertIn("cif=31875758", scraper.PEVIITOR_SEARCH_URL)

    def test_non_json_response_is_reported(self):
        with self.assertRaises(RuntimeError) as ctx:
            scraper.api_data("<html>Cloudflare</html>")
        self.assertIn("Răspuns neașteptat", str(ctx.exception))

    def test_existing_urls_404_means_empty(self):
        err = urllib.error.HTTPError(scraper.PEVIITOR_SEARCH_URL, 404, "Not Found", {}, None)
        with patch.object(scraper, "fetch_text", side_effect=err):
            self.assertEqual(scraper.existing_urls(), set())

    def test_existing_urls_reads_docs(self):
        url = job()["PositionURI"]
        payload = {"response": {"docs": [{"url": url}, {"url": "https://alt.example/job"}]}}
        with patch.object(scraper, "fetch_text", return_value=json.dumps(payload)):
            self.assertEqual(scraper.existing_urls(), {url, "https://alt.example/job"})


class TestMain(unittest.TestCase):
    def run_main(self, argv, existing=None):
        out = io.StringIO()
        with patch.object(scraper, "fetch_text", return_value=json.dumps(api_payload())), \
             patch.object(scraper, "existing_urls", return_value=existing or set()), \
             patch.object(scraper, "upload", return_value='{"count":1}') as upload_mock, \
             patch.object(sys, "argv", ["scraper.py"] + argv), \
             redirect_stdout(out):
            scraper.main()
        return out.getvalue(), upload_mock

    def test_dry_run_does_not_upload(self):
        output, upload_mock = self.run_main([])
        self.assertIn("DRY RUN", output)
        upload_mock.assert_not_called()
        payload = json.loads(output.split("JSON pentru peviitor:\n", 1)[1].split("\nDRY RUN", 1)[0])
        self.assertEqual(len(payload), 1)
        self.assertEqual(payload[0]["location"], ["Sebeș"])

    def test_upload_sends_only_target_jobs(self):
        output, upload_mock = self.run_main(["--upload"])
        self.assertIn("Uploading...", output)
        upload_mock.assert_called_once()
        self.assertEqual(len(upload_mock.call_args[0][0]), 1)

    def test_existing_job_is_not_uploaded_again(self):
        url = job()["PositionURI"]
        output, upload_mock = self.run_main(["--upload"], existing={url})
        self.assertIn("Deja în peviitor (nu se reîncarcă): 1", output)
        self.assertIn("No valid jobs - nothing to upload.", output)
        upload_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
