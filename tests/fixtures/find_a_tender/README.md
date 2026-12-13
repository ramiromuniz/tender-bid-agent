# Find a Tender fixtures

Recorded from the live Find a Tender OCDS API (`/api/1.0/ocdsReleasePackages?stages=tender`) on 2026-12-13,
then trimmed by hand. Tests use these files; CI never calls the live API.

Contains public sector information licensed under the
[Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).

**Edits made:**
- `parties` removed from every release (it holds named contact people, emails and phone numbers; we only need `buyer`).
- Release-level `links` removed.
- Split into two pages; page 1's `links.next` cursor (`UEFHRTI=`) is made up, so tests can follow pagination.
- `lotDetails.maximumLotsBidPerSupplier: Infinity` left as-is: the API really sends this non-standard JSON.

| File | Release | Why it is here |
|---|---|---|
| page 1 | 117384-2026 Belfast City Council | Insurance, 2 lots with values; lot CPVs only on items (66516000 liability, 66514110 motor) |
| page 1 | 117546-2026 | Payment services, CPV 66110000 (banking): must be **excluded** |
| page 1 | 117434-2026 | Accounting advice, CPV 66171000 + 792xxxxx: must be **excluded** |
| page 2 | 116030-2026 Dunbritton Housing Association | Insurance, 8 lots, **no lot values**, includes generic 66000000 |
| page 2 | 117656-2026 | Construction (45331100): must be **excluded** |
