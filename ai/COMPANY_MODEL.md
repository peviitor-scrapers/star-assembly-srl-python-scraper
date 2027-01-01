# Company Model Schema

## Required Fields

| Field   | Type   | Description |
|---------|--------|-------------|
| id      | string | CIF/CUI of the company (2-13 digits, no RO prefix, never zero-padded) |
| company | string | Legal name from Trade Register. DIACRITICS REQUIRED. Use uppercase |

## Optional Fields

| Field        | Type     | Description |
|--------------|----------|-------------|
| brand        | string   | Commercial brand name (e.g. "Dacia", "Cotnari") |
| group        | string   | Parent company group, if any |
| status       | string   | "activ", "suspendat", "inactiv", or "radiat" |
| location     | string[] | Romanian cities/addresses. DIACRITICS ACCEPTED. Multi-valued array |
| website      | string[] | Official company website. Must be valid HTTP/HTTPS URL |
| career       | string[] | Official career/jobs page. Must be valid HTTP/HTTPS URL |
| lastScraped  | string   | Date of last scrape in ISO8601 format |
| scraperFile  | string   | URL of the scraper's GitHub repository |

## Notes

- Fields marked `string[]` are multi-valued arrays stored as arrays in SOLR/OpenSearch
- Company status "activ" means jobs should be kept, otherwise remove jobs
- website and career should be canonical URLs without trailing slash
- **scraperFile**: the URL of the scraper's GitHub repository (decision 2027-01-01), e.g.
  `https://github.com/peviitor-scrapers/star-assembly-srl-python-scraper`. The scraper sends it with the company
  core on every real run, so the index always shows the right link (saving it in the admin
  panel does not reach the index).
