# STAR ASSEMBLY SRL — scraper peviitor.ro

Sursă publică: [portalul de cariere Mercedes-Benz](https://jobs.mercedes-benz.com/), interogat prin
endpointul public `https://jobs.api.mercedes-benz.com/search` cu filtrele pentru
`ParentOrganization=156`, `OrganizationMemberCode=[RO515800A, RO515800B]` și
`TargetGroup.Code=3` (exact ca în traficul paginii de joburi Star Assembly SRL, Sebeș).

## Verificări înainte de scraper

- ANAF: `31875758` — STAR ASSEMBLY SRL, înregistrată 18.06.2013, sediu în Sebeș, J01/387/2013.
- peviitor: `/v1/firme/company/?cif=31875758` nu are `scraperFile`.
- anti-dublare: `/v1/search/?company=STAR%20ASSEMBLY&page=1&rows=100` → 404 (0 joburi).
- sitele `stcu.ro/cariera/` trimit către același portal Mercedes-Benz; nu există alt scraper care să acopere firma.

## Reguli

- numai GET public, fără autentificare;
- numai joburile cu `ParentOrganizationName` = Star Assembly SRL;
- doar joburi publicate în ultimele 180 de zile;
- fără date personale (CV-uri, nume de recrutori, telefoane, e-mailuri);
- `python scraper.py` = dry run; `python scraper.py --upload` = trimitere către peviitor;
- teste: `python -m unittest discover tests -v`.
