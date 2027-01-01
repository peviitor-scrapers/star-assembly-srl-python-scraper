# Changelog

## [0.1.0] - 2026-12-09

### Added
- Unified scraper model: one scraper = a list of sources in `config/scraper.json` -> `pipeline`:
  `careers` (own careers page with job cards) and `persistent` (own careers page that asks for
  CVs, roles named in its text). Only the company's own careers pages are scraped.
- One contract for every source: jobs, `[]` only for a clear "zero", an error when unrecognised.
- A failing source does not stop the others; it deletes nothing; the run fails so an Issue opens.
- Stale-job deletion by the scraper, per source, under each source's own URL prefix.
- Location rule: remote -> "România"; on-site -> city found, else the company seat.
- Salary kept exactly as the page writes it ("1-7300", "1 - 7300 RON").
- Post-scrape check against `/v1/scraper/jobs/?cif=`.
- Self-contained workflows (scrape, tests with an HTML report artifact, weekly health summary).
- No GitHub Pages site: `docs/` keeps only `jobs.md` and `company.json`, readable on GitHub.
