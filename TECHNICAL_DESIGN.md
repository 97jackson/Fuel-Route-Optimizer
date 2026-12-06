# Fuel Route Optimizer

**Technical design, implementation specification and interview reference**\
**Prepared for:** Jackson Patrick\
**Design baseline:** 6 December 2026\
**Status:** Backend implemented and verified with a six-station pilot catalog. Wider station coverage and submission checks remain open.\
**Audience:** Codex (implementation agent), Jackson (architecture owner), and technical reviewers

**Phase 0 evidence, 6 December 2026:** The CSV audit and dependency checks passed. G2 returned all six live routes, including a coast-to-coast route and a route with Canadian crossings. G1 reviewed 100 candidates and accepted six with independent identity corroboration. ADR-004 and ADR-005 remain conditional pending review. The detailed feasibility report is kept with the local assessment files.

**Phase 1 setup, 6 December 2026:** Jackson requested the initial scaffold. The project is named Fuel Route Optimizer. The local Compose stack built with pinned Python and dependency versions. Django's initial auth and content types migrations applied, and `manage.py check` found no issues. The first test run failed while loading the missing Django settings before the scaffold was written. After setup, three tests passed in Compose, covering the process health endpoint, PostgreSQL numeric values, and a Redis cache round trip. The published local health endpoint returned HTTP 200. [Setup and test commands](README.md)

**Phase 1 station data, 6 December 2026:** Added the station and price observation models, their initial migration, and the offline audit and normalization commands. The command and model tests first failed against the missing functionality. The final suite passed all 15 tests against native PostgreSQL and Redis, and Django reported no missing migrations. The local dataset run produced 6,738 station records and 8,023 distinct per-station price observations from 8,151 source rows, with zero quarantined rows. Repeat normalization produced byte-identical JSONL and a matching manifest hash. The catalog, audit and provenance are kept with the local data. Coordinate enrichment and loading the enriched catalog remain later milestones. [Dataset commands](README.md#prepare-the-station-dataset)

**Phase 2 optimizer, 6 December 2026:** Tests failed to collect before the domain implementation existed. The fixed-route greedy implementation passed 22 optimizer tests, including comparison with an independent exhaustive solver on 400 seeded integer-aligned routes. The full suite passed 37 tests using native PostgreSQL and Redis. The optimizer compares Decimal metres equivalent to fuel above reserve and divides by metres per gallon to produce quantities and costs. This avoids cumulative division error in the reachability checks. Provider contracts, station coordinate enrichment and detour revalidation remain separate implementation steps.

**Phase 2 routing adapter, 6 December 2026:** The adapter takes two known coordinates and converts one Geoapify response into ordered route legs, step spans and a Decimal road distance. It records region uncertainty when country metadata is absent and rejects known unsupported crossings. The parser allows up to 1 m per step or leg for cumulative provider rounding and preserves the provider distances for later projection. Twelve adapter tests passed and the full suite passed 51 tests. Replaying six earlier live responses accepted the five US routes and rejected the Detroit–Buffalo Canadian crossing. These checks used local responses and made no new live calls. Text location lookup and API wiring remain pending.

**Phase 2 endpoint resolution, 6 December 2026:** The same Geoapify client now resolves free-text endpoints through a separate geocoding contract. The initial matching policy requires a full match with confidence at least 0.95 for a routable location type. It collapses duplicate results at the same coordinates and rejects competing credible matches. The supported endpoints are in the contiguous states or DC. Replaying two saved city lookups followed by routing used exactly three mock requests. Twelve new geocoding tests passed, and the full suite passed 63 tests against native PostgreSQL and Redis. Station enrichment and the HTTP journey endpoint remain pending.

**Phase 3 corridor pilot, 6 December 2026:** Added the reviewed-coordinate command and used it to enrich six CSV station identities from operator listings. The local manifest records partial coverage. A feasibility replay against the saved 1,289.902-mile New York–Miami road route found all six stations within two miles and selected four fuel purchases. The longest estimated leg was 405.060 miles after adding 2.026 miles in modeled detours. The replay used geometric offsets for feasibility. Actual road access, nationwide coverage, transactional catalog loading and runtime spatial search remain unverified or pending. The full suite passed 73 tests. The evidence and enriched catalog are stored under the ignored local data directories.

**Phase 3 PostgreSQL import, 6 December 2026:** The importer checks the adjacent manifest, catalog hash, and station counts before opening a transaction. A PostgreSQL transaction lock serializes writers. The normalized catalog hash identifies the dataset, and partial imports preserve existing stations from that version. An attempted mix of versions fails explicitly. The command loaded the local corridor twice and the database held six accepted stations with six price observations after the second run. All 77 tests passed, including rollback, repeat imports, and hash validation. The next step is loading accepted stations for runtime spatial search.

**Phase 3 spatial search, 6 December 2026:** The repository loads accepted US station records and their catalog version in one query. The search builds a Shapely STRtree once per snapshot and projects nearby candidates in station-centered metric coordinates. It divides long geodesic edges into pieces of at most 2 km and weights offsets along each provider road step. The corridor includes its two-mile boundary, with a one-micrometre tolerance for floating-point roundoff. Consecutive in-corridor segments for one station count as one encounter. Leaving the corridor for a segment and returning creates a new occurrence. On the saved 1,289.902-mile New York–Miami route, indexed search matched a full scan of the six accepted PostgreSQL stations and the optimizer selected four base-route fuel stops. All 84 tests passed. Service wiring, automatic index initialization per worker, and production detour revalidation remain pending.

**Phase 4 estimated detours, 6 December 2026:** The estimator adds round-trip offsets for selected stations and reruns the optimizer on the adjusted itinerary. It drops visits with zero purchases and recalculates if needed. A fuel gap after the adjustment raises a detour validation error for that itinerary. The saved New York–Miami route replay used six accepted PostgreSQL stations, selected four fuel stops, added 2.026 estimated miles, and had a longest estimated leg of 405.060 miles. Five detour tests passed, and the full suite passed 89 tests. Service and API wiring remain pending.

**Phase 4 journey API, 6 December 2026:** The JSON endpoint now resolves text locations, routes, finds nearby accepted stations, and validates the estimated fuel plan. A request within the starting fuel range skips the catalog. Identical coordinates return a GeoJSON Point. The native live smoke test returned HTTP 200 on consecutive New York–Miami requests with four fuel stops and an estimated additional purchase cost of $269.50. The cold request used three Geoapify calls and measured 4,251.419 ms of planning. The repeat used zero calls and measured 194.055 ms of planning. These are two observations, with no latency percentile or SLA implied. The full suite passed 105 tests. Automated benchmarks, wider catalog coverage, and submission materials remain pending.

**Reviewer setup verification, 6 December 2026:** A fresh copy of the tracked project files and proposed Postman collection built successfully in an isolated Docker Compose project. Django applied migrations and all 105 tests passed with generated test credentials and without a Geoapify key or the assessment files. For the live Postman run, only the enriched catalog and its manifest were mounted read-only for import, and the Geoapify key was supplied at runtime. Newman passed all five collection assertions over the published localhost port, including a four-stop fuel plan, zero upstream calls on repeat, and HTTP 400 for missing input. The isolated containers and database volume were removed after the run.

**Phase 5 benchmark, 6 December 2026:** The benchmark replays saved provider responses through the Django endpoint in a single process. Each route had three warm-up requests before the 30 cold-cache samples and one cache-priming request before the 30 warm-cache samples. Cold samples each made three calls to the mock transport and warm samples made zero. The first New York–Miami request used one database query. Later requests reused the index and made zero queries. Long-route station search took about 197 ms at the median with six accepted stations, and the warm total had a P95 of 274.226 ms. These measurements exclude live provider and client-server network latency. Dense catalog and multi-worker performance remain unmeasured. The full suite passed 107 tests. [Benchmark commands and results](README.md#measure-journey-performance)

**Submission audit, 7 December 2026:** GitHub `main` contained the same files as the tested checkout. All 107 tests passed against local PostgreSQL and Redis, `manage.py check` reported no issues, and the running local server returned HTTP 200 from `/health/`. The earlier live API run, Docker verification and replay benchmarks above describe the six-station pilot. ADR-004 and ADR-005 retain their conditional status. ADR-007's fixed-route optimality remains subject to the detour scope in ADR-008.

## Contents

1. [Implementation mandate](#1-implementation-mandate)
2. [Assessment and scope](#2-assessment-and-scope)
3. [Architecture decision register](#3-architecture-decision-register)
4. [Dataset quality assessment](#4-dataset-quality-assessment)
5. [Data preparation and coordinate enrichment](#5-data-preparation-and-coordinate-enrichment)
6. [Routing and geographic processing](#6-routing-and-geographic-processing)
7. [Fuel optimization and detour validation](#7-fuel-optimization-and-detour-validation)
8. [Application architecture](#8-application-architecture)
9. [Database and data lifecycle](#9-database-and-data-lifecycle)
10. [REST API contract](#10-rest-api-contract)
11. [Caching, resilience and performance](#11-caching-resilience-and-performance)
12. [TDD specification](#12-tdd-specification)
13. [Implementation milestones](#13-implementation-milestones)
14. [Deployment, security and submission](#14-deployment-security-and-submission)
15. [Risks, limitations and open questions](#15-risks-limitations-and-open-questions)
16. [Interview reference](#16-interview-reference)
17. [References and evidence](#17-references-and-evidence)

## 1. Implementation mandate

Codex must read this entire document before changing application code. Work incrementally, using Red–Green–Refactor. The assessment belongs to Jackson; keep the code understandable enough for him to explain and maintain. Do not substitute an unnecessarily sophisticated algorithm merely to impress reviewers.

- Preserve the approved design unless a feasibility experiment or correctness test demonstrates a problem. Record any necessary deviation in an ADR amendment with evidence, alternatives, impact, and approval status. Do not silently change requirements.
- Prioritize real, usable station coordinates and a working long-distance route over secondary features. Run the provider experiments early, before committing to bulk enrichment.
- Keep domain logic independent of Django, the ORM, networking and the cache. Prefer small functions, typed dataclasses and focused contracts. Apply SOLID, KISS, DRY and YAGNI pragmatically.
- Write failing tests before implementation. Use real PostgreSQL for database integration tests; keep fast pure tests independent of services. Use fake providers for normal regression tests.
- Implement one real routing/geocoding provider and test doubles. No need for a second production provider unless the conditional choice fails.
- Do not commit secrets, unlicensed source data, sensitive logs, or fabricated results. Keep an audit trail of experiments, data version, test outcomes and measured timings.
- Deliver a reproducible GitHub project, clear setup instructions, example Postman requests, map-ready route and station data, and a concise Loom demo. The primary deliverable is a working backend, not a theoretical architecture.

**Decision labels:** APPROVED = design policy accepted; CONDITIONAL = approved direction but not yet empirically accepted; PROPOSED DETAIL = reasonable implementation default selected in this consolidation, subject to tests/owner review; VERIFIED = evidence directly obtained from the CSV or cited documentation. The implementation must differentiate these labels.

## 2. Assessment and scope

### 2.1 Requirements as established in discussion

The original assessment text is not reproduced verbatim here because the complete original message was not available for independent reinspection. The following is the consolidated requirements baseline agreed during the design discussions. Check it against the original invitation before submission.

| ID | Requirement | Acceptance criterion |
|---|---|---|
| R01 | Accept a start and finish location within the United States | Valid textual US locations resolve to an origin and destination; invalid inputs fail clearly |
| R02 | Produce a driving route | Return actual provider-supplied road geometry and distance, suitable for displaying on a map |
| R03 | Return cost-effective fuel stops | Select stations from the supplied CSV using normalized prices and validated coordinates |
| R04 | Vehicle range is 500 miles | No modeled fuel leg exceeds available usable fuel; capacity 50 US gallons at 10 MPG |
| R05 | Fuel efficiency is 10 miles per gallon | Fuel consumption follows distance / 10, including modeled selected detours |
| R06 | Return total money spent on fuel | Sum modeled additional purchases, in USD, with initial fuel separately disclosed |
| R07 | Use the supplied fuel price dataset | Source OPIS IDs and prices trace to the CSV; no replacement live fuel price feed |
| R08 | Find a free routing/map API | Free-tier provider selected conditionally; verify usable quota, route limits and attribution |
| R09 | Use latest stable Django | Verify official release and compatible DRF at implementation time, then pin versions |
| R10 | API should return quickly | Measure cold/warm latency, spatial search, optimizer, and actual calls; demonstrate rather than promise speed |
| R11 | Minimize external map/routing API calls | Ideally one; two or three accepted in discussion. Design caps normal runtime at three attempted external calls; offline work is separate |
| R12 | Deliver within three days | Prioritize MVP and feasibility, then robustness, benchmarks, documentation and demo |
| R13 | Submit GitHub code and Loom demonstration | Repository reproducible; Postman API demonstration and code overview within five minutes, as discussed |

### 2.2 Approved modeling assumptions

- **Fixed route:** obtain one driving route, then optimize fuel purchases along it. Do not optimize alternative road networks or route selection jointly with fuel prices.
- **Starting tank:** 50 gallons (full); vehicle configuration internally supports another initial level and minimum reserve. Default reserve zero gallons. This is a mathematical assessment setting, not real-world driving advice.
- **Fuel:** treat prices as USD per US gallon and suitable for the vehicle; the CSV does not explicitly state currency, units, or fuel type. These are assumptions, not verified facts. No fuel-type selection or currency conversion.
- **Cost objective:** minimize additional purchase expenditure under the fixed-route model. Initial fuel has unknown historical cost and is excluded. Report gallons consumed, purchased, initial and remaining separately. No station visit fee, time penalty, or minimum purchase increment in the mathematical model.
- **Partial fills:** continuous fractional purchases are permitted. Do not round quantities to whole gallons for computation.
- **Coverage:** use validated US stations only. Dataset represents the contiguous 48 states, not all US territories or Alaska/Hawaii. The default supported geography is therefore the contiguous US; this explicit scope is a consolidation detail to verify against the invitation. Reject known unsupported endpoints/routes. If cross-border travel cannot be verified, disclose rather than claim US-only road coverage. Do not silently accept a known Canadian transit leg as a supported plan.
- **Driving profile:** standard car driving, not certified commercial-truck routing; no truck dimensions, hazmat or height/weight restrictions were specified.
- **Map output:** backend provides GeoJSON plus marker coordinates, not a new frontend or real navigable detour instructions. An optional simple visualization is secondary to the API and Postman demo.
- **Detours:** local geometric approximation only, explicitly qualified. Exact road accessibility and global optimum with detours are not guaranteed.

### 2.3 Non-goals

No real-time fuel price refresh, payment, authentication system, account management, fleet management, route history database, navigation engine, custom road graph, microservices, Celery, Kubernetes, PostGIS, or dynamic-programming production optimizer. Do not add these unless a verified requirement changes. Redis is approved for shared caching, not as a system of record or queue.

## 3. Architecture decision register

| ADR | Decision | Status | Primary reason |
|---|---|---|---|
| 001 | Fixed-route optimization | APPROVED | Separate road routing from fuel purchasing |
| 002 | Full 50-gallon tank, 10 MPG, partial fills, zero default reserve; minimize additional purchases | APPROVED | Explicit reproducible cost model |
| 003 | Immutable raw CSV; deduplicate by OPIS ID; mean of distinct prices; US filter | APPROVED | Preserve identities and audit ambiguous data |
| 004 | Hybrid offline station geocoding/enrichment; Geoapify batch first | CONDITIONAL | Missing coordinates and ambiguous highway addresses require evidence |
| 005 | Geoapify runtime geocoding/routing; OSRM possible alternative | CONDITIONAL | Free-tier provider and road geometry; live long-route tests pending |
| 006 | PostgreSQL, Django ORM, Shapely, pyproj, STRtree, Docker Compose | APPROVED | Precision, stack alignment, and independently testable spatial processing |
| 007 | Greedy fixed-route optimizer with independent exhaustive test oracle | APPROVED, model-limited | Optimal for ordered on-route stations under assumptions |
| 008 | Two-mile corridor; estimate selected detours; recalculate and validate | APPROVED | Preserve API call budget; disclose approximation |
| 009 | Modular monolith with service layer, selective Protocols, TDD | APPROVED | Maintainability and dependency isolation |
| 010 | Redis through Django cache framework, graceful degradation, pooled HTTPX, measured performance | APPROVED (revised) | Shared cache, less upstream traffic, job-stack relevance |

### ADR-001 — Fixed route

**Decision:** request a single road route, search nearby stations, optimize refuelling along its ordered positions. **Alternatives:** joint road graph/fuel-price optimization, multiple provider routes, simple cheapest-station heuristic. Joint optimization expands scope and provider calls; cheapest-only selection is not generally optimal. **Consequence:** do not advertise the globally cheapest road route in the US. **Verification:** route fixture unchanged by optimizer; selected positions monotonically ordered; map geometry is actual base route.

### ADR-002 — Vehicle and objective

**Decision:** capacity = 500 / 10 = 50 US gal; initial = 50; reserve = 0 by default. Minimize purchased fuel cost subject to bounds, partial fills allowed. **Alternatives:** assume empty tank (requires a station at origin), price the starting fuel (no price evidence), always fill completely (can overbuy), positive reserve by default (not requested). **Consequence:** a 300-mile trip consumes 30 gallons and purchases zero, leaving 20 gallons; $0 additional expenditure does not imply zero economic cost. **Verification:** exact range boundary, reserve and initial-level tests, fuel conservation.

### ADR-003 — Data normalization

**Decision:** preserve the original CSV and audit; group by OPIS ID; retain aliases and distinct observations with occurrence counts; use arithmetic mean of distinct positive prices; US-only; no address-based merging; quarantine invalid/conflicting identities. **Alternatives:** minimum is optimistic, maximum pessimistic, row-frequency mean weights duplicates, last row has no timestamp meaning, median is reasonable but not chosen. **Consequence:** effective price is a modeled estimate, not a verified current price. **Verification:** source hash, repeatable import, examples and counts in section 4.

### ADR-004 — Coordinate enrichment (conditional)

**Decision:** offline Geoapify batch geocoding first, after a representative 100-station PoC; fallback queries and optional Overture/OSM POI matching if needed; only accepted coordinates enter search. **Alternatives:** public Nominatim bulk queries (not appropriate for thousands), generic city-center geocoding (false proximity), US Census batch (useful for conventional addresses, weaker for many highway exits), manual lookup (not scalable). **Consequence:** missing/uncertain stations are not silently assigned coordinates; completeness depends on match quality and quota. **Gate:** section 5. Do not report this as implemented or guaranteed.

### ADR-005 — Routing provider (conditional)

**Decision:** Geoapify geocoding + Routing API with normalized adapter; standard driving; full geometry; use actual provider road distances. OSRM may be evaluated if primary fails, not automatic runtime failover. **Alternatives:** paid-only providers, self-hosted national road graph, separate geocoder and router. **Consequence:** at most three attempted runtime calls on uncached text inputs. Quota and attribution matter; longest routes must be tested. **Gate:** section 6. No API key or successful live response has been verified.

### ADR-006 — Database and spatial processing

**Decision:** PostgreSQL for persistence/constraints/native NUMERIC; Shapely and pyproj for geometry; STRtree per worker for search; Docker Compose. SQLite was viable for 6,626 unique US IDs but PostgreSQL better aligns with the job stack and preserves decimal storage without a workaround. PostGIS is a legitimate alternative, particularly for shared spatial queries and frequent updates, but is not essential for the small static catalog. **Consequence:** application must handle CRS and index lifecycle; each worker holds its own snapshot. **Verification:** indexed/reference equivalence, precision tests, real memory/latency measurements. Do not claim Shapely is faster than PostGIS without a comparison.

### ADR-007 — Fuel algorithm

**Decision:** pure Python greedy first-cheaper-reachable algorithm; simple lookahead initially; optional monotonic stack optimization if justified; independent exhaustive small-case oracle. **Alternatives:** cheapest reachable (counterexample in section 7), discretized DP, graph search, exhaustive production enumeration. **Consequence:** global optimality only for the ideal fixed-path model, not optional station detours. **Verification:** exchange argument, oracle comparison, invariants.

### ADR-008 — Corridor and detours

**Decision:** two-mile inclusive corridor (configurable); project accepted stations onto actual base-route geometry; interpolate provider road distance; approximate each visited station's round-trip detour as twice geometric offset; recalculate and validate fuel plan for selected stops. **Alternatives:** ignore detours (underestimates fuel), route through every selected station (usually fourth cold HTTP call and may invalidate original solution), joint detour-aware optimizer (greater complexity). **Consequence:** report approximate distance and cost, not actual road access. If selected plan fails, do not equate failure with proof of infeasibility of all plans. **Verification:** selected-only detours, inbound/outbound accounting, capacity checks and projection tests.

### ADR-009 — Architecture

**Decision:** modular monolith with one principal Django app, thin DRF views/serializers, application service, pure domain, spatial module, focused repository, provider adapters, dataclasses, selective `typing.Protocol`, constructor injection, composition function. Management commands for preprocessing. **Alternatives:** fat views/models, full framework-heavy Clean Architecture, microservices. **Consequence:** small modules with justified interfaces, no generic repository or DI framework. **Verification:** isolated unit tests, adapter contract tests, PostgreSQL integration, API tests.

### ADR-010 — Cache and performance (revised)

**Decision:** Redis through Django's built-in RedisCache, seven-day location TTL and 24-hour route TTL (configurable), no full fuel-plan cache, in-memory station index, graceful cache failures, synchronous HTTPX with connection pooling, no automatic runtime retry, three attempted external calls maximum, structured telemetry and reproducible benchmarks. **Alternatives:** LocMemCache (per process), DB cache (shared but database load), no caching. Redis was selected by Jackson to share results between workers and align with desirable backend skills; no benchmark proves a speed advantage yet. **Consequence:** third Compose service and an additional failure mode; correctness remains independent of Redis. **Verification:** cross-worker reuse, expiry, key isolation, failure tests and cold/warm measurements.

## 4. Dataset quality assessment

### 4.1 Source and reproducibility

Verified directly on 6 December 2026 from the supplied file `fuel-prices-for-be-assessment.csv` (577,081 bytes). SHA-256:

```text
c704371f141ded9c54df6c32d488a0ba2ceb589f88c936c967daa5330e0cd241
```

Seven headers (in source order): `OPIS Truckstop ID`, `Truckstop Name`, `Address`, `City`, `State`, `Rack ID`, `Retail Price`. Parsed as CSV with Python `csv.DictReader`, treating numeric prices as Decimal, using all rows excluding the header. State codes distinguish the 48 contiguous US states from Canadian provinces/territories in this particular file. Use an explicit allowlist in production (not merely “not Canadian”). Preserve the raw bytes and hash in the audit manifest.

| Verified metric | Count/value |
|---|---:|
| Data rows | 8,151 |
| Distinct OPIS IDs | 6,738 |
| US rows / IDs | 7,531 / 6,626 |
| Canadian rows / IDs | 620 / 112 |
| Distinct US states / Canadian province or territory codes | 48 / 9 |
| OPIS IDs appearing more than once (all countries) | 678 |
| Additional exact duplicate rows (beyond first identical row) | 26 |
| Maximum rows for one ID | 6 |
| IDs with more than one raw name | 227 |
| IDs with more than one distinct numeric price | 597 |
| US IDs with more than one distinct numeric price | 487 |
| IDs with conflicting address / city / state / rack ID | 0 / 0 / 0 / 0 |
| Exact US address/city/state groups shared by multiple IDs | 268 |
| Shared groups after trim + casefold | 345 |
| Shared groups after collapse all whitespace + casefold | 353 |
| US IDs with `EXIT` as a case-insensitive whole word in address | 3,727 |
| US IDs with `EXIT` as a substring | 3,738 |
| Rows with leading/trailing whitespace in city / address / name | 1,256 / 97 / 3 |
| Blank fields after stripping | 0 |
| Rows with non-digit OPIS or rack ID | 0 |
| Price range (all rows) | 2.68733333–6.399 |
| Maximum fractional price digits | 8 |
| Non-positive prices | 0 (minimum above zero) |
| Missing US states | Alaska, Hawaii |

The earlier design discussion used 3,727 EXIT-address IDs and 345 normalized shared-address groups. Both are correct **under their specific definitions** (whole-word regex and trim+casefold). The broader substring and whitespace-collapse counts are different; do not confuse them. These counts are not geocoding accuracy or station operating-status statistics. An OPIS ID is the source identity, not independently verified physical uniqueness.

### 4.2 Defects, evidence, impact, alternatives, resolution and tests

| ID | Verified finding / evidence | Engineering impact | Approved resolution and rejected alternatives | Acceptance test |
|---|---|---|---|---|
| D01 | 678 repeated IDs; 26 extra exact rows. ID 4885, LOVES TRAVEL STOP #384, I-70 EXIT 45, Greenville IL, $3.689, occurs four times identically | Duplicate markers and artificial price weighting | Group by OPIS ID; preserve counts; do not use each row as a station or discard audit evidence | Four repeated fixture rows yield one station and one distinct price observation, occurrence count four |
| D02 | 227 IDs have name variants. ID 20: `PILOT TRAVEL CENTER #1243` and `PILOT #1243`, same I-8 EXIT 119 & SR-85, Gila Bend AZ, $3.899 | Matching by name can create duplicate stations | Use OPIS ID; retain all aliases; choose deterministic canonical name (longest trimmed, lexicographic tie) rather than arbitrary last row | Row shuffle produces same canonical name and aliases |
| D03 | 597 price-conflicting IDs (487 US). ID 1028: 3.449 and 3.399, same FOUR STATES TRUCK STOP, New Castle DE | Cannot infer latest price or cheapest current price | Mean distinct values = 3.424. Reject choosing last, min, max or frequency-weighting without evidence | Exact Decimal mean and observations retained |
| D04 | ID 4563 has six rows, two name variants, distinct prices 3.599, 3.399, 3.499. Bloomington IL city is padded | Name and duplicate handling interact with pricing | Mean distinct values = 3.499; both aliases and each occurrence retained | Deduplicate price observations, preserve original counts, trim city |
| D05 | 268 exact shared-address groups across distinct US IDs; ID 7 WOODSHED OF BIG CABIN ($3.00733333) and ID 70557 LOVES TRAVEL STOP #727 ($3.41233333), both I-44 EXIT 283 & US-69, Big Cabin OK, different rack IDs | Address is not a reliable unique identity; common coordinate can be ambiguous | Keep distinct IDs; geocode by identity/brand/store and locality; flag unresolved identity rather than merge | Shared address fixture retains two station IDs; ambiguous common coordinate flagged for review |
| D06 | 3,727 US IDs include whole-word EXIT, roughly 56.25% of 6,626. Examples IDs 20 and 4563 | Standard street-address geocoding may return junction/road/city instead of station | Prefer POI/name/store number + locality; alternate query, validated POI fallback; no centroid substitution | Wrong POI/city center/exit-only result rejected or uncertain |
| D07 | 620 rows / 112 IDs in Canada (AB, BC, MB, NB, NS, ON, QC, SK, YT); no explicit country column | Wrong geography and potentially incompatible units/currency | Derive country from explicit allowlists; retain raw/audit, exclude Canadian stations from optimization | ON/AB filtered, CA remains California; unknown state quarantined |
| D08 | City padding in 1,256 rows; 97 addresses and 3 names padded; ID 4563 city illustrates it | Unstable joins and geocoder query keys | Trim and normalize whitespace in search keys; preserve original values in raw source; do not erase store identifiers or highway numbers | Whitespace variants give same normalized key, original intact |
| D09 | No coordinate fields or postal code; no explicit country field | Spatial search impossible directly from CSV | Offline validated enrichment; record provenance/status; no runtime catalog geocoding | Unresolved station persists but cannot appear in spatial candidates |
| D10 | No timestamp, currency, unit or fuel type fields | Cannot claim current diesel/gas price or infer observation order | USD/US gal modeling assumption; disclose; call values source observations, not history | API assumptions include units and lack of price timestamp |
| D11 | Fractional source prices up to 8 decimal digits; e.g. ID 7 price 3.00733333 | Binary float and premature cent rounding lose precision | Decimal, PostgreSQL NUMERIC; source precision retained, effective mean 12 fractional digits | Exact round-trip for source price; recurring mean rounded once deterministically |
| D12 | No blank fields/non-digit IDs/nonpositive prices or same-ID address/city/state/rack conflicts found in this file | Future corrupt files can still break imports | Validate explicitly; quarantine bad records/groups; do not assume clean future sources | Inject missing field, bad decimal, nonpositive price and conflicting station identity |
| D13 | Alaska/Hawaii absent; highly nonuniform state row distribution (TX 790, IL 774, CA 16, RI 2) | Potential gaps even with good geocoding | Document contiguous-US catalog scope; coverage errors refer to available stations, not real-world absence | Sparse-region fixture and route gap > range |

Price samples and counts above are actual source evidence, not hypothetical coordinates. No fuel station has been independently verified to be open or reachable.

### 4.3 Reproduce the core audit

The audit command should implement equivalent calculations (not hard-code the counts). The following illustrative Python is sufficient to reproduce the key grouping definitions; production additionally validates schema and emits a machine-readable audit manifest.

```python
import csv, hashlib, re
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

p = Path('data/raw/fuel-prices-for-be-assessment.csv')
raw_hash = hashlib.sha256(p.read_bytes()).hexdigest()
with p.open(encoding='utf-8-sig', newline='') as f:
    rows = list(csv.DictReader(f))
ID, PRICE = 'OPIS Truckstop ID', 'Retail Price'
US = set('AL AZ AR CA CO CT DE FL GA ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY'.split())
CANADA = set('AB BC MB NB NL NS NT NU ON PE QC SK YT'.split())
by_id = defaultdict(list)
for r in rows:
    by_id[r[ID]].append(r)
us_rows = [r for r in rows if r['State'].strip() in US]
ca_rows = [r for r in rows if r['State'].strip() in CANADA]
repeated_ids = sum(len(group) > 1 for group in by_id.values())
extra_exact_rows = len(rows) - len({tuple(r.values()) for r in rows})
price_conflicts = sum(len({Decimal(r[PRICE]) for r in group}) > 1 for group in by_id.values())
exit_ids = {r[ID] for r in us_rows if re.search(r'\bEXIT\b', r['Address'], re.I)}
for normalize in (lambda s: s, lambda s: s.strip().casefold(),
                  lambda s: ' '.join(s.split()).casefold()):
    address_groups = defaultdict(set)
    for r in us_rows:
        key = tuple(normalize(r[k]) for k in ('Address', 'City', 'State'))
        address_groups[key].add(r[ID])
    print('Shared address groups:', sum(len(ids) > 1 for ids in address_groups.values()))
```

## 5. Data preparation and coordinate enrichment

### 5.1 Offline pipeline

```mermaid
flowchart TD
    A[Immutable CSV + SHA-256] --> B[Schema audit and quarantine]
    B --> C[Normalize and group by OPIS ID]
    C --> D[Preserve aliases + price observations]
    D --> E[Filter US and build geocoding requests]
    E --> F[Offline batch enrichment + validation]
    F --> G[Curated artifact + coverage report]
    G --> H[Transactional import to PostgreSQL]
    H --> I[Reload immutable worker snapshots]
```

The audit, normalization, reviewed-coordinate, and partial catalog import commands are available.

```bash
python manage.py audit_fuel_data --input data/raw/fuel-prices-for-be-assessment.csv --output data/reports/audit.json
python manage.py normalize_fuel_data --input data/raw/fuel-prices-for-be-assessment.csv --output data/curated/normalized.jsonl
python manage.py enrich_station_coordinates --input data/curated/normalized.jsonl --verified data/curated/nyc-miami-coordinate-review.json --output data/curated/enriched.jsonl
python manage.py import_fuel_stations --input data/curated/enriched.jsonl
```

The sample flag must not accidentally replace the full catalog. Store sample results separately or merge by ID with explicit completeness flags. A complete import must reconcile counts and indicate incomplete coverage. Use versioned files, atomic writes and manifest of raw hash, normalization version, geocoder policy version, creation date and record counts. Preserve source line numbers and original raw CSV externally. Record malformed rows and unresolved matches with reason codes. Do not make external API calls inside database transactions.

### 5.2 Normalization rules

1. Check exact expected headers; reject malformed schema; parse CSV safely with UTF-8 BOM support.
2. Trim/collapse whitespace for canonical/search values; preserve raw source and aliases. Validate numeric IDs and finite Decimal prices > 0. Derive country from allowlists. Unknown region is quarantined, not assumed US.
3. Group by OPIS ID. If a group has contradictory normalized address/city/state/rack or a malformed identity-critical row, quarantine group rather than invent the identity. A malformed price row can be quarantined individually if the remaining group is valid; document count and policy. If no valid price remains, exclude station.
4. Count price occurrences from valid original rows, including exact duplicates; mean distinct numeric values only. `3.399` and `3.3990` are the same numeric observation. Effective price = `sum(distinct_prices) / len(distinct_prices)`, quantized to 12 decimal places using HALF_EVEN (consolidation detail); source observations preserve original precision. Choose longest trimmed canonical name, lexicographic tie; keep aliases sorted.
5. Emit all normalized groups or audit exclusions (including Canada). Optimize US accepted only. Do not merge on names, rack IDs, addresses or approximate coordinates.
6. Re-running same source/policy produces logically identical records, even if output metadata timestamps differ. Compare stable content hashes separately from timestamps.

### 5.3 Conditional geocoding strategy

Geoapify batch geocoding is the first candidate. Build identity-rich queries from station name, store number, address, city, state and USA; test variations rather than trusting one generic geocode. Prioritize POI results with matching station name/brand/store, correct state/country, plausible locality and address/road evidence. Preserve the provider result type, confidence signals, place ID, query variant, data-source attribution and matched labels. Confidence alone does not prove identity.

Status values:

- `ACCEPTED`: finite WGS84 coordinates, appropriate US/state location and credible station identity. Validate brand/store/POI or strong address plus locality evidence, with no unresolved contradiction. A generic road or city match is not sufficient.
- `UNCERTAIN`: plausible location but uncertain exact identity, several conflicting candidates, junction-only result, or shared-address ambiguity. Requires independent evidence or manual review.
- `UNRESOLVED`: no candidate, invalid response, unsupported location or exhausted attempts.
- `PENDING`: not attempted yet. No pending/uncertain/unresolved station participates in spatial search.

Use independently verifiable POI evidence where available (e.g. official station locator or licensed geographic POI data). Preserve evidence and reason codes; never invent coordinates or use a city centroid. Alternative query order: canonical name + store number + city/state; name + full address; alias/brand + road + city/state; candidate match against licensed Overture/OSM POI data if necessary. US Census batch is a possible conventional address fallback, not presumed effective for highway exits. Do not use public Nominatim for bulk enrichment; no abuse of provider rate limits or quota circumvention.

### 5.4 Feasibility gate G1 (ADR-004)

Run as early as possible. Sample a reproducible, geographically stratified 100 unique US IDs (suggested exclusive buckets: 50 exit-style, 20 conventional street, 20 other road-only, 10 shared-address/ambiguous; choose shared-address first then fill other buckets to avoid double counts). Persist random seed, exact IDs, ground-truth/evidence process and candidate results. Manually inspect a representative subset including every suspicious/shared-address case. Report:

| Metric | Required evidence |
|---|---|
| Accepted/uncertain/unresolved | Counts by bucket, not just overall percentage |
| False positive risk | Candidate evidence review; state/country/identity mismatch examples |
| Match quality | POI vs road vs centroid result counts and manual validation method |
| Provider quota | Credits, batch job creation/polling/retry overhead and reset timing |
| Time | Actual wall-clock and completion latency; distinguish processing from polling |
| Coverage | Geographic gaps and representative route feasibility |

Decision guidance: >=90/100 accepted with credible validation is promising; 70–89 requires targeted fallback and coverage check; <70 or material false positives is high risk. These are proposed engineering gates, not provider promises or statistical confidence bounds. Even 90% aggregate coverage can hide a 500-mile corridor gap. Record conditional acceptance or revise ADR-004 before bulk runs. Never increase acceptance merely to improve coverage metrics.

Official docs reviewed on design date describe a 3,000-credit daily free plan, batches of up to 1,000 addresses, and a default 0.5 credit multiplier for batch items. First-pass arithmetic for 6,626 unique US IDs: 6,626 × 0.5 = 3,313 item credits, before job/poll/retry/fallback overhead and runtime usage; therefore at least two daily quota periods at that rate. Seven batches if every batch allows 1,000 items. Quota and billing details may change; actual account and timing must be verified. Do not promise complete nationwide enrichment within three days. Resume completed station work, schedule within available quota, and report coverage honestly if time runs out. No live job has been run.

### 5.5 Import and dataset publication

Keep station catalog and observations persistent in PostgreSQL, while enrichment checkpoints and original source remain auditable files. Use transactionally consistent imports; reject duplicate keys/invalid rows before committing. Use explicit snapshot semantics for removed IDs, not accidental partial deletion. Publish dataset version only after successful import, then restart/reload all workers. Use fixture data for tests and for reviewer setup if original data redistribution is not permitted. Confirm employer permission for publishing source or derived CSV; employer-provided data is not automatically public. Geoapify free attribution and upstream data source licensing apply independently. If public sharing is restricted, commit code and synthetic fixtures plus local import instructions; provide actual dataset privately only with authorization.

## 6. Routing and geographic processing

### 6.1 Runtime provider contract

Use Geoapify's forward geocoding and Routing API (not Route Planner or Route Matrix, which solve other problems). Keep HTTP/JSON conventions inside the adapter. Text requests normally use two independent forward geocoding calls followed by one routing call. An endpoint cache hit avoids its call; a route cache hit avoids routing. No station geocoding at runtime. No additional road-detour call in default flow. A failed attempted request counts toward the budget; no automatic redirect, retry or provider failover that can exceed it.

Resolve location within the allowed region, validate finite coordinate range and meaningful result identity. A city request may legitimately resolve to a city center; station geocoding has stricter POI-level requirements. Prefer explicit state/country in user input and never guess between equally plausible conflicting locations. If origin and destination resolve to the same place/coordinate, return a zero-distance plan with no provider routing call (after endpoint resolution and validation). Reject a nonzero route with missing or unusable geometry/distance.

Normalize the provider response to `Route`: WGS84 ordered geometry (GeoJSON LineString or MultiLineString as appropriate), distance in metres, duration seconds if available, ordered legs/steps with geometry index spans and distances, resolved and snapped waypoints if available, attribution and provider name. Preserve order, do not create straight-line bridges between disconnected parts. Verify continuity or reject invalid response. Routing query coordinates may be `lat,lon`, while GeoJSON coordinates are `[longitude, latitude]`; verify the API schema and use explicit conversions. Use `always_xy=True` for pyproj transformers. Never swap coordinate order based on guesses.

### 6.2 Feasibility gate G2 (ADR-005)

Before bulk data enrichment, test valid routing/geocoding with a real provider key. Proposed cases:

| Route / case | What to verify |
|---|---|
| Chicago IL → Milwaukee WI | Short route, geometry, miles vs metres, snapped points |
| New York NY → Miami FL | Long route, step/leg distance and geometry mapping |
| Chicago IL → Dallas TX | Representative refuelling trip |
| Los Angeles CA → New York NY | Coast-to-coast provider limits, geometry completeness, response size and credits |
| Seattle WA → Detroit MI | Potential border traversal; verify what country metadata/avoid options actually exist |
| Invalid / ambiguous endpoint | No invented location, controlled errors |
| Same endpoint | Zero-distance handling |

Record sanitized request/response fixtures, exact profile/options, geometry vertex count, provider distance, step and leg reconciliation, wall latency, HTTP attempts, billed credits if available and response status. Do not expose key in logs/fixtures. Verify the provider permits the intended caching/storage and attribution. Check API docs for avoidance options; do not assume a country avoidance parameter exists. If a route crosses Canada and the provider cannot enforce a US-only path within budget, reject known crossing, or if region cannot be confirmed disclose region-verification uncertainty and document the scope. A strict guarantee needs explicit region validation (e.g., licensed boundary geometry plus tested tolerance for border ambiguity), not only US endpoints. This is a pending implementation detail.

The Routing API docs describe GeoJSON geometry, distance, legs/steps and credit surcharges for long distances. A single route call can cost multiple credits (completed 500 km increments). Credits are not synonymous with HTTP calls. Verify actual quota for representative long routes. If provider fails this gate, evaluate a permitted free OSRM-compatible routing service and compatible geocoding option under the same call budget; public demo servers must not be assumed production or bulk services. Document any provider change and get approval before switching the production adapter. No live tests have been run at design time.

### 6.3 Spatial catalog and corridor

Load only `country=US`, `status=ACCEPTED`, valid coordinates and positive effective prices into an immutable catalog per worker. Store ordinary typed station records and Shapely points. Build one STRtree; map returned indexes back to station records. Build lazily on first request or via explicit worker initialization with a lock and readiness indicator (avoid DB queries in `AppConfig.ready()` and avoid constructing before process fork). Do not rebuild for each route. Atomically replace the snapshot if reloading; initial policy is restart after import. The catalog is a source-derived snapshot, not the Redis route cache.

Two-mile corridor radius on each side of route (inclusive). Internal config default = 3,218.688 m. 1 mile = 1,609.344 m exactly. A station can project to multiple occurrences on a looping/self-crossing route. Keep travel order and distinguish occurrence ID from OPIS station identity; don't globally deduplicate by station ID before evaluating route occurrences. Avoid treating adjacent segments of the same physical encounter as separate fuel stops: group neighboring projections representing the same approach and choose nearest with deterministic tie-break. Distinct separated encounters may remain. Define the encounter tolerance after real geometry inspection and test it. Do not merge distinct stations merely because their coordinates are the same.

### 6.4 Coordinate systems and spatial search implementation

Latitude/longitude are angular degrees; distances in degrees are not miles. Shapely operates in a planar coordinate space. Do not call `point.distance(line)` in WGS84 and label the output metres. The following is the recommended implementation refinement, to be validated against a simple reference implementation:

1. Store the global STRtree on WGS84 `Point(lon,lat)` for bounding-box **candidate discovery only**. Split route into ordered short sections/segments (e.g., provider steps with further splits for long geometry sections). Compute conservative geographic bounding boxes expanded enough to contain the entire two-mile corridor; account for latitude-dependent longitude expansion and the full section geometry. Validate conservative coverage against a scan. For unsupported edge geography or uncertain envelopes, fall back to scan rather than miss a station.
2. For each short section, construct or reuse a suitable local projected CRS (e.g., local azimuthal equidistant centered on the section, or appropriate UTM zone). Transform both section and candidates with pyproj. Project nearest points with Shapely and measure offset in metres. Use `pyproj.Geod` ellipsoidal distance checks where appropriate. Establish a tested error tolerance; do not claim universal accuracy of a single projection across the US. Densify unusually long geometry segments if needed, keeping the original distance mapping.
3. Include a station iff its modeled offset is <= corridor radius; boundary inclusive. Use deterministic numerical tolerance only for floating roundoff, documented and tested. Preserve route occurrence and original provider distance mapping.
4. Determine cumulative road position using the provider step/leg distances, not straight-line distance. Within a valid step, interpolate by fraction of geometric arclength; use geodesic segment lengths for weighting or a validated short-section equivalent. Build cumulative sums once and normalize to provider distance where justified by small rounding differences. Large geometry/index/distance inconsistencies must produce an upstream error rather than silent rescaling.
5. For each projection store station ID, occurrence, projection coordinates, `route_position_m`, `offset_m`, effective price, station coordinates and provenance. Order by route position, price, OPIS ID, occurrence as deterministic tie-break. Convert to Decimal distance/fuel units at the domain boundary; preserve precision consistently.

Illustration: three steps of 100, 150 and 200 miles. A station projects halfway through the third step, at modeled road position 100 + 150 + 0.5 × 200 = 350 miles. Its distance from the road is a separate value, not its route position. A single route-wide bounding box would include many irrelevant points on a diagonal or coast-to-coast route; section-level envelopes reduce that waste. Benchmark query grouping/transformer reuse before optimizing further.

**Verification:** reference scan must apply equivalent metric and occurrence rules to all accepted stations for representative routes; indexed and reference candidate sets match within documented numerical tolerance. Include east/west routes, high latitude in contiguous US, multi-zone routes, looped geometry, repeated vertices, sharp curves and boundary cases. Report spatial tolerance and any approximations. No accuracy tests have yet been executed.

## 7. Fuel optimization and detour validation

### 7.1 Mathematical model

Let `C` = tank capacity (50 gal), `F0` = starting fuel (50), `R` = minimum reserve (0), `e` = efficiency (10 mi/gal), `D` = base route distance in miles, `x_i` = projected position of station i, and `p_i` = normalized USD/gal price. Candidate list ordered by `x_i`. At each station let `a_i` be arrival fuel, `q_i >= 0` purchase, `b_i = a_i + q_i` departure fuel. For a leg of length `d_i`, next arrival is `b_i - d_i/e`.

Constraints: `0 <= R <= F0 <= C`, `R < C`, `e > 0`, `R <= a_i <= C`, `R <= b_i <= C`; never buy at virtual origin or destination unless origin coincides with a real eligible station (destination purchases not needed). Each leg must be feasible. Usable range = `(C - R) * e`. Optimize `sum(p_i * q_i)`; initial fuel's cost is excluded. Terminal fuel must be >= R. Fuel conservation: `F0 + sum(q_i) - total_consumed = final_fuel`. No negative fuel or capacity violation hidden by rounding.

Use Decimal for price and fuel arithmetic. Spatial float results enter domain using a consistent documented conversion, e.g., Decimal(str(value)) in metres; do not introduce premature cent/mile rounding. Domain conversions: `fuel_needed = distance_m / 1609.344 / efficiency_mpg`. Use adequate Decimal context precision (e.g., 34 digits), explicit distance comparison tolerance only for numeric representation error, never round away a material fuel shortage. Return exact zero if within tightly justified tolerance and record convention in tests. Final cost rounding policy is in section 9.

### 7.2 Greedy base-route algorithm

This is the classical fixed-path gas station problem with continuous fuel purchases, known positive prices, no stop fees and no change in path distance when visiting stations. Use the first strictly cheaper station within usable range. If none, target full capacity or the fuel required to finish, whichever is less. Destination is a non-selling endpoint; it may be represented as a zero-price sentinel for lookahead only. This ensures cheaper stations before destination are still considered. If existing fuel covers target, buy nothing. Iterate all sorted candidates for bookkeeping, but only positive purchases are actual stops.

Illustrative pseudocode (implementation must handle equal positions, origin, terminal and errors explicitly):

```text
validate vehicle, candidates and D
if D == 0: return empty plan with F0
sort candidates by (position, price, station_id, occurrence)
exclude destination-position candidates from buying (no onward travel)
if initial usable fuel covers D: return empty purchase plan
fuel = F0; previous = 0; stops = []
for each candidate i in order:
    fuel -= fuel_needed(x_i - previous)
    if fuel < reserve beyond numeric tolerance: raise coverage error
    target = reserve + min(C - reserve, fuel_needed(D - x_i))
    for subsequent candidate j in route order:
        if x_j - x_i > usable_range: break
        if p_j < p_i:
            target = reserve + fuel_needed(x_j - x_i)
            break
    q = max(0, target - fuel)
    if q > 0: record purchase and arrival/departure fuel
    fuel += q
    assert reserve <= fuel <= C
    previous = x_i
fuel -= fuel_needed(D - previous)
if fuel < reserve beyond tolerance: raise coverage error
return stops, purchase total, total consumption, remaining fuel
```

The first cheaper station must be **within** the destination and tank's usable range; candidate validation assures that. If the destination is reachable, do not automatically buy enough to reach it if a cheaper station occurs earlier. Ties: deterministic ordering, no need to stop merely because prices equal; cost optimality does not imply minimum number of stops. Equal-position stations sorted by ascending price avoid pointless expensive purchase; physically distinct stations are retained in catalog. A zero-mile projected gap does not establish identical actual locations. Handle reserve using usable range consistently, including at destination. Failure detection may be done by a preliminary coverage scan (initial gap uses F0-R; subsequent gaps use C-R), but the optimizer must still enforce all constraints.

### 7.3 Worked examples

**Example A: 300 miles, full tank.** Consumption 30 gallons, purchase 0, remaining 20, additional purchase cost $0.

**Example B: 1,100 miles, full tank, no detours.**

| Position | Price | Arrival gal | Buy gal | Departure gal | Cost |
|---|---:|---:|---:|---:|---:|
| Start 0 | — | 50 | 0 | 50 | $0 |
| A 150 | 3.80 | 35 | 0 | 35 | $0 |
| B 400 | 3.10 | 10 | 30 | 40 | $93 |
| C 550 | 3.60 | 25 | 0 | 25 | $0 |
| D 800 | 2.90 | 0 | 30 | 30 | $87 |
| End 1100 | — | 0 | 0 | 0 | $0 |

110 gallons consumed; 60 purchased; selected stops B and D; $180. A and C are bookkeeping positions, not actual visits. With zero reserve, exact-zero arrival is mathematically feasible but not a real-world safety recommendation.

**Example C: counterexample to cheapest reachable.** Start at a selling station with empty tank (test-only alternative initial configuration), price $4; station A at mile 100 price $3; station B at mile 400 price $2; destination 600. Buying 40 gallons at start and 20 at B costs $200. Buy 10 at start, 30 at A, 20 at B instead: $40 + $90 + $40 = $170. Greedy must look for first cheaper reachable, not globally cheapest reachable.

### 7.4 Correctness and complexity

Exchange argument: when a cheaper station is reachable, any purchased fuel carried beyond that first cheaper station can be shifted to the cheaper station (subject to equivalent fuel state and capacity) without increasing cost. Buying less than needed to reach it may require buying at intervening stations with price at least the current price; shift those purchases to current station, respecting capacity. If no cheaper station is reachable, purchasing up to useful capacity can replace more expensive purchases before the next opportunity, never exceeding destination demand. Applying the exchange at successive positions yields an optimum for the idealized fixed path. Initial fuel is already owned and cannot be sold; use it before unnecessary purchases. Tests support implementation correctness but are not a proof for detour-aware optimization.

For N candidates, sorting O(N log N) and simple lookahead O(N²) worst-case, O(N) best-case when lookaheads terminate quickly; O(1) auxiliary space excluding input/output and sorting. Candidate set is local, not entire national catalog. Optional monotonic stack calculates nearest strictly cheaper later index for each station in O(N) time/space (pop >= price in a reverse scan); if that nearest cheaper is beyond usable range, no cheaper one lies within range. After sorting, greedy pass O(N). Introduce only after correctness and benchmarks. Do not describe theoretical complexity as measured time.

### 7.5 Selected detour model (approved approximation)

Let selected station i have base route position `x_i` and geometric offset `h_i >= 0` miles. Model a spur from projected route point to station and back to same point, each of length `h_i`. This is an estimated direct geometric connection, NOT actual road distance, lower-bound guarantee on actual added trip mileage, or assurance of an accessible exit. Actual routes could rejoin at another point. Never display the spur as a navigable road.

For selected stops ordered by base route position:

- Start → first station: `x_1 + h_1`.
- Between stations i and j: `(x_j - x_i) + h_i + h_j`.
- Last station → end: `(D - x_last) + h_last`.
- Total modeled distance: `D + 2 * sum(h_i)`.

Create an adjusted fixed itinerary with cumulative station positions from these leg lengths. Re-run the greedy purchase calculation on **only the selected stations**, using adjusted distances, to account for additional fuel. Revalidate every leg and tank bound. Do not add detour fuel afterward to a plan that has not been checked. Only selected visits incur detours; skip unused candidate stations. As a consolidation detail, if recalculation produces a zero-purchase selected visit, remove it and recompute adjusted itinerary, iterating until all returned stops have positive purchases (bounded by number of selected visits). This is a heuristic cleanup, not a proof of optimal selection. If recalculation fails, return `FUEL_PLAN_VALIDATION_FAILED`; don't label entire route impossible. An alternative-stop search is optional future work requiring evidence/approval, not MVP.

**Worked estimated-detour example:** from Example B, let B have offset 1 mile, D 0.5 mile. Adjusted legs 401, 401.5 and 300.5 miles. Arrival B 9.9 gal, buy 30.25 gal, depart 40.15; arrival D 0, buy 30.05; final fuel 0. Total modeled distance 1,103 mi, consumption 110.3 gal, purchased 60.3 gal, cost 30.25 × 3.10 + 30.05 × 2.90 = $180.92 before final formatting (exact total 180.92). This example is synthetic, not an actual route.

**Boundary failure:** a station projected at mile 500 with 1-mile offset is reachable in the base model with 50 gal but requires 50.1 gal in the adjusted model. Return validation failure if that selected itinerary fails. Another eligible station might permit a feasible route; do not claim none exists. A gap >500 miles in the ideal base model can establish infeasibility only relative to available modeled candidates. An incomplete geocoded catalog can be the cause.

**Guarantee:** minimum cost for base fixed-path idealization only; final result is a feasible estimated-detour plan for the selected itinerary, not globally minimum road-trip cost. This distinction must appear in README, API metadata, documentation and demo. Exact road accessibility, actual detour distance and fuel prices remain unverified.

## 8. Application architecture

### 8.1 Structure and dependency rules

One Django project and one main modular application. Thin presentation, orchestrating application services, independent domain, geographic computation and adapter/infrastructure boundaries. The following layout is a guide; create files incrementally when tests require them. No unnecessary wrappers or abstract base classes.

```text
fuel-route-optimizer/
├── config/
│   ├── settings.py
│   ├── urls.py
│   ├── wsgi.py
│   └── asgi.py
├── fuel_planner/
│   ├── api/
│   │   ├── views.py
│   │   ├── serializers.py
│   │   ├── urls.py
│   │   └── exception_handler.py
│   ├── services/
│   │   └── journey_planner.py
│   ├── domain/
│   │   ├── entities.py
│   │   ├── optimizer.py
│   │   ├── fuel_calculator.py
│   │   ├── plan_validator.py
│   │   └── exceptions.py
│   ├── spatial/
│   │   ├── spatial_index.py
│   │   ├── route_projection.py
│   │   └── detour_estimator.py
│   ├── providers/
│   │   ├── contracts.py
│   │   ├── geoapify.py
│   │   └── http_client.py
│   ├── repositories/
│   │   └── station_repository.py
│   ├── preprocessing/
│   │   ├── normalizer.py
│   │   ├── coordinate_enrichment.py
│   │   └── match_validator.py
│   ├── management/commands/
│   ├── migrations/
│   ├── models.py
│   └── dependencies.py
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── api/
│   ├── contracts/
│   ├── fixtures/
│   └── benchmarks/
├── data/{raw,curated,reports}/
├── manage.py
├── Dockerfile
├── compose.yaml
├── .env.example
├── .gitignore
├── pyproject.toml
├── requirements lock or equivalent
├── README.md
└── TECHNICAL_DESIGN.md
```

```mermaid
flowchart TD
    HTTP[DRF view + serializers] --> S[JourneyPlanningService]
    S --> G[Geocoding and Routing contracts]
    S --> C[Station catalog / spatial search]
    S --> O[Pure greedy optimizer]
    S --> V[Detour estimator + plan validator]
    G --> A[Geoapify adapter + HTTPX]
    G --> K[Django cache abstraction]
    K --> R[(Redis)]
    A --> P[Geoapify]
    C --> SH[Shapely / pyproj / STRtree]
    C --> REP[Focused station repository]
    REP --> DB[(PostgreSQL)]
    CMD[Offline management commands] --> REP
```

Runtime interaction diagram, not strict import dependency graph. Domain must not import Django, HTTPX, ORM, Redis, provider JSON or spatial libraries. Spatial components may use domain coordinate/route/candidate types. Provider adapters implement contracts and translate JSON; repository maps models to snapshot objects. Application service coordinates but does not contain formulas or provider parsing. Cache wrapper may be in providers/infrastructure layer; don't leak Redis-specific objects to domain. API layer maps errors to HTTP responses, never imports routing SDK internals. Composition root wires concrete components and test doubles. Do not instantiate expensive clients/index on every request.

### 8.2 Patterns and contracts

- **Service layer:** `JourneyPlanningService.plan()` owns use-case sequencing. A view validates serializer then calls it once.
- **Adapter:** `GeoapifyProvider` converts external payload into internal typed `ResolvedLocation` and `Route`. Implement separate geocoding and routing contracts, even if one concrete adapter implements both.
- **Strategy:** optimizer contract supports a future algorithm or test fake without changing orchestration. Implement only greedy for production; exhaustive oracle test-only.
- **Repository:** focused `load_accepted_stations()` and import operations, not a generic CRUD layer over Django ORM.
- **Constructor injection:** simple composition function, worker-scoped shared HTTP client and immutable catalog. `typing.Protocol` where there is a meaningful substitution/testing boundary. Concrete functions for straightforward math. No framework DI container; no interface for every class.

Example signatures (illustrative; settle names/types with tests):

```python
from typing import Protocol, Sequence

class GeocodingProvider(Protocol):
    def resolve(self, text: str) -> ResolvedLocation: ...

class RoutingProvider(Protocol):
    def route(self, origin: Coordinate, destination: Coordinate) -> Route: ...

class StationRepository(Protocol):
    def load_accepted_stations(self) -> StationCatalogSnapshot: ...

class FuelOptimizer(Protocol):
    def optimize(self, candidates: Sequence[FuelStopCandidate],
                 distance_m: Decimal, vehicle: VehicleConfig) -> FuelPlan: ...
```

`Protocol` provides structural typing, not runtime enforcement of business guarantees. Validate boundary values and use contract tests. ABC is reasonable where runtime enforcement of abstract methods/shared implementation is needed, but not mandated. SOLID: separate responsibilities; replace providers without altering service; contracts require equivalent semantics; separate geocode/routing operations; core code depends on contracts rather than concrete integrations.

### 8.3 Internal data objects

Prefer frozen dataclasses, immutable sequences, Decimal monetary and domain fuel values, explicit coordinate order and units. `Coordinate(lon, lat)` names fields even if provider requests use lat/lon. `ResolvedLocation(input_text, label, coordinate, country_code, state_code, place_id?)`. `Route(geometry, distance_m, duration_s?, legs, attribution, provider, region_validation)`. `VehicleConfig(capacity_gal, efficiency_mpg, initial_fuel_gal, reserve_gal)`. `StationRecord(opis_id, canonical_name, city, state, address, price_usd_per_gal, coordinate, provenance)`. `FuelStopCandidate(station, occurrence_id, route_position_m, offset_m, projected_coordinate)`. `FuelStop(candidate, arrival_gal, purchase_gal, departure_gal, leg_distance_m, unrounded_cost)`. `FuelPlan(stops, distance_m, consumed_gal, purchased_gal, final_gal, raw_cost)`. `JourneyResult(origin, destination, route, base_plan, estimated_plan, warnings, dataset_version, diagnostics)`. Exact names may change without changing boundary semantics.

### 8.4 Request lifecycle

1. Validate input and request ID; initialize call budget and timing context.
2. Resolve endpoints via cache/provider; validate supported region; same-coordinate fast path.
3. Obtain route from cache or provider; validate geometry, step mapping and geographic scope.
4. Obtain ready catalog; if starting usable fuel covers base journey, skip station search and return zero-purchase/no-detour plan (catalog readiness may still be required as a service policy; specify in tests).
5. Find nearby candidates and project to ordered route positions.
6. Run base greedy optimizer; if infeasible, return explicit coverage error.
7. Estimate selected detours, re-optimize purchases on selected itinerary, validate or fail clearly.
8. Assemble response and warnings, record actual attempted calls/cache hits/timings. Do not persist journey history.

## 9. Database and data lifecycle

### 9.1 PostgreSQL schema

Use Django migrations and constraints. Core models only, with optional tiny dataset-version metadata if a manifest/config cannot reliably identify the loaded snapshot. Internal primary key vs source ID separated. Types below are consolidation details; verify max raw lengths/IDs and adjust without truncation.

| FuelStation field | Suggested type / constraint |
|---|---|
| `id` | BigAutoField primary key |
| `opis_id` | PositiveBigIntegerField, unique; source identity |
| `name` | TextField or validated CharField, nonempty |
| `aliases` | JSONField list, deterministic ordering |
| `address`, `city` | TextField / validated CharField |
| `state`, `country` | CharField(max_length=2), allowlisted values |
| `rack_id` | PositiveBigIntegerField, not unique |
| `effective_price` | DecimalField(max_digits=20, decimal_places=12), >0 |
| `latitude`, `longitude` | FloatField nullable, finite, ranges [-90,90] / [-180,180] |
| `geocoding_status` | choices PENDING/ACCEPTED/UNCERTAIN/UNRESOLVED |
| `geocoding_provider` | CharField nullable or blank |
| `geocoding_metadata` | JSONField, provenance + reason codes, no API key |
| `geocoded_at` | DateTimeField nullable, enrichment timestamp not price timestamp |
| `dataset_version` | Version identifier or snapshot manifest association |

| FuelPriceObservation field | Suggested type / constraint |
|---|---|
| `id` | BigAutoField |
| `station` | ForeignKey(FuelStation, on_delete=CASCADE, related_name=...) |
| `observed_price` | DecimalField(max_digits=20, decimal_places=12), >0 (preserves all current <=8 decimals exactly) |
| `occurrence_count` | PositiveIntegerField, >=1 |

Unique constraint `(station, observed_price)`; accepted station must have non-null valid coordinates; coordinate pair both null or both present; no accepted out-of-region station; positive prices and counts; application validates finite values, allowlists and canonical strings (do not assume database range checks alone catch all malformed input). Add DB check constraints where practical. PostgreSQL indexes: unique OPIS, unique observation tuple, FK index; consider `(country, geocoding_status)` if query plan justifies. No spatial database index or PostGIS; STRtree is in-memory. Do not index all columns blindly. Never store cache-only route history in PostgreSQL.

### 9.2 Transactions and idempotency

Normalize and enrich before entering transaction. Validate all artifacts. Use `transaction.atomic()` to upsert stations and replace/upsert their distinct observations consistently. Avoid row-by-row excessive queries; reasonable bulk batches, preserve IDs. Import only one catalog writer at a time; management command operational lock or serialized deployment, no concurrent uncoordinated imports. Do not expose half-completed catalog. If an import fails, rollback all associated changes. On same-input rerun, same OPIS station count and effective values, not duplicate observations. Explicit full-snapshot replacement or inactive records policy for removed IDs; don't delete production data from a sample import. Write version manifest only once commit succeeds; restart workers/readiness check. If multiple worker snapshots disagree, log dataset version and restart all before declaring refresh complete.

### 9.3 Numeric precision and API rounding

Source precision retained exactly; calculated mean quantized once to 12 decimal places using ROUND_HALF_EVEN. This precision/rounding choice is a proposed consolidation detail filling an earlier open item. Domain uses Decimal and sufficient precision; no float price conversion. Final total = sum unrounded per-stop costs rounded once to cents using ROUND_HALF_UP (explicit presentation choice; verify owner preference if changed). Per-stop display costs may round individually, causing a cent discrepancy. Expose `rounding_adjustment_usd = rounded_total - sum(displayed_stop_costs)` so totals reconcile transparently; no arbitrary price change. Alternatively reconcile through an explicitly documented allocation, but do not silently overwrite arithmetic. Represent monetary/quantity decimals as JSON strings, with units in field names; coordinate pairs are JSON numeric values for GeoJSON. Example quantities 6 decimal places and distances 3 decimal miles for presentation; do not use them to validate internal feasibility. If a displayed plan appears to violate constraints by tiny rounding, explain display precision and test it.

## 10. REST API contract

### 10.1 Principal endpoint

`POST /api/v1/journeys/optimize/` with `Content-Type: application/json`. Return 200 on successful calculation; not 201 because no persistent journey created. JSON only for core endpoint. Simple internal vehicle defaults; do not expose unrequested customization in public MVP. Optional coordinate input was discussed as possible future enhancement (one route call), not required in the approved textual API; do not add it if it delays MVP.

```json
{
  "start": "Chicago, IL",
  "destination": "Dallas, TX"
}
```

Both fields required nonempty strings, trim exterior whitespace, reject null, blank, wrong type and excessive length (proposed 256 characters); avoid silent numeric-to-string coercion by explicit validation. Normalize cache keys conservatively (trim/collapse whitespace, casefold as appropriate, preserve meaningful punctuation/numbers). Region validation happens after resolution. Invalid input errors should not call external APIs. Reject unexpected fields or document DRF behavior; recommendation: reject to catch misspellings. Avoid a separate call to check region or station availability.

### 10.2 Successful response schema

| Field | Type / semantics |
|---|---|
| `request_id` | string, correlation ID |
| `origin`, `destination` | objects: original/normalized label, coordinate `[lon,lat]`, country/state if verified |
| `route` | object: `geometry` valid GeoJSON, `distance_miles` decimal string, `duration_seconds` nullable number, provider, `region_validation`, attribution |
| `vehicle` | object: tank capacity, MPG, starting fuel, reserve, maximum range (decimal strings) |
| `fuel_stops` | ordered array of positive purchases; source OPIS ID, occurrence ID, name/address/city/state, station and projected coordinates, base route position/offset, inbound leg miles, arrival/purchase/departure fuel, effective price, purchase cost |
| `summary` | base and modeled total miles, modeled detour miles, consumed/purchased/remaining gallons, selected count, `base_model_minimum_purchase_cost_usd`, `estimated_total_purchase_cost_usd`, rounding adjustment |
| `assumptions` | explicit fixed route, full starting tank, initial fuel excluded, partial fills, price unit/type/timestamp uncertainty, corridor, detour approximation |
| `warnings` | structured `{code, message}` entries; actual access not verified, no detour-global-optimality, incomplete station coverage if applicable, region uncertainty if applicable |
| `dataset` | version/source hash and accepted/total US counts when available |
| `diagnostics` | optional non-sensitive attempted external calls/cache indicators and timing for demo/benchmark; no raw secret data |

The following is a **synthetic illustrative response** for section 7.5, not actual map coordinates or a Geoapify result. Geometry and station markers are illustrative placeholders chosen for schema demonstration only, not consistent geographic evidence for the hypothetical distances. Real output must use provider-supplied geometry and validated station coordinates.

```json
{
  "request_id": "example-only",
  "origin": {"label": "Example origin", "coordinate": [-90.0, 40.0], "country_code": "US"},
  "destination": {"label": "Example destination", "coordinate": [-100.0, 35.0], "country_code": "US"},
  "route": {
    "geometry": {"type": "LineString", "coordinates": [[-90.0,40.0],[-94.0,38.0],[-98.0,36.0],[-100.0,35.0]]},
    "distance_miles": "1100.000", "duration_seconds": null,
    "provider": "example", "region_validation": "not_verified",
    "attribution": []
  },
  "vehicle": {"capacity_gallons":"50.000000", "efficiency_mpg":"10", "initial_fuel_gallons":"50.000000", "reserve_gallons":"0.000000", "maximum_range_miles":"500.000"},
  "fuel_stops": [
    {"opis_id": 10001, "occurrence_id":"10001:0", "name":"Example B", "address":"Example address", "city":"Example city", "state":"MO",
     "coordinate":[-94.01,38.0], "projected_coordinate":[-94.0,38.0], "route_position_miles":"400.000", "offset_miles":"1.000",
     "inbound_leg_miles":"401.000", "arrival_fuel_gallons":"9.900000", "purchase_gallons":"30.250000", "departure_fuel_gallons":"40.150000", "price_usd_per_gallon":"3.100000000000", "purchase_cost_usd":"93.78"},
    {"opis_id":10002, "occurrence_id":"10002:0", "name":"Example D", "address":"Example address", "city":"Example city", "state":"KS",
     "coordinate":[-98.005,36.0], "projected_coordinate":[-98.0,36.0], "route_position_miles":"800.000", "offset_miles":"0.500",
     "inbound_leg_miles":"401.500", "arrival_fuel_gallons":"0.000000", "purchase_gallons":"30.050000", "departure_fuel_gallons":"30.050000", "price_usd_per_gallon":"2.900000000000", "purchase_cost_usd":"87.15"}
  ],
  "summary": {"base_distance_miles":"1100.000", "estimated_detour_miles":"3.000", "estimated_total_distance_miles":"1103.000", "estimated_fuel_consumed_gallons":"110.300000", "fuel_purchased_gallons":"60.300000", "remaining_fuel_gallons":"0.000000", "selected_stop_count":2, "base_model_minimum_purchase_cost_usd":"180.00", "estimated_total_purchase_cost_usd":"180.92", "rounding_adjustment_usd":"-0.01"},
  "assumptions": {"optimization_scope":"fixed_route", "initial_fuel_cost_included":false, "partial_refuelling":true, "price_unit":"USD_per_US_gallon_assumed", "fuel_type":"unspecified", "price_timestamp":null, "corridor_radius_miles":"2.000", "detour_model":"twice_geometric_offset", "detour_aware_global_optimality":false},
  "warnings": [{"code":"ESTIMATED_DETOURS", "message":"Actual road access and mileage are not verified."}, {"code":"ESTIMATED_PRICES", "message":"Prices are normalized CSV observations without timestamps."}],
  "dataset": {"version":"example-only", "accepted_us_stations":null, "total_us_stations":null}
}
```

Check arithmetic: $93.775 rounds to $93.78, $87.145 rounds to $87.15; exact sum $180.920 rounds to $180.92; adjustment -$0.01. Map client draws base route as line(s) and stops as points. No actual navigable detour geometry. Return `fuel_stops: []` for a no-purchase trip, not null. For identical locations use a documented zero-distance geometry representation (e.g. valid GeoJSON Point at origin); never emit an invalid one-coordinate LineString. Keep route geometry type documented and tested.

### 10.3 Errors and HTTP mapping

Central DRF exception handler for domain/provider/validation exceptions. Error format stable; safe detail only, no stack trace, key or raw upstream payload. Use `request_id` for troubleshooting. Distinguish user input, provider failures and modeled infeasibility.

| Exception / code | HTTP | Semantics |
|---|---:|---|
| `VALIDATION_ERROR` | 400 | Invalid request body/fields |
| `INVALID_LOCATION` | 400 | No unambiguous valid location match |
| `UNSUPPORTED_REGION` | 422 | Known endpoint/route outside supported geography |
| `ROUTE_NOT_FOUND` | 422 | Provider reports no route for supported inputs |
| `INSUFFICIENT_FUEL_STATION_COVERAGE` | 422 | No feasible base plan using available candidate catalog |
| `FUEL_PLAN_VALIDATION_FAILED` | 422 | Selected base-plan stops fail estimated-detour validation; alternatives not exhausted |
| `PROVIDER_UNAVAILABLE` | 503 | Network/provider service failure or configuration failure (safe details) |
| `PROVIDER_RATE_LIMITED` | 503 | Upstream quota exhausted, not necessarily client throttle |
| `PROVIDER_TIMEOUT` | 504 | Upstream timeout |
| `INVALID_PROVIDER_RESPONSE` | 502 | Invalid geometry/distance/schema from upstream |
| `STATION_CATALOG_NOT_READY` | 503 | Catalog absent/uninitialized/import failed |
| `EXTERNAL_CALL_BUDGET_EXCEEDED` | 503 | Internal protection prevents extra upstream attempts |
| `INTERNAL_ERROR` | 500 | Unexpected error logged internally |

```json
{"error":{"code":"FUEL_PLAN_VALIDATION_FAILED","message":"The selected base-route stops could not satisfy fuel constraints after estimated detours. Other station combinations have not been ruled out.","details":{"maximum_range_miles":"500.000"}},"request_id":"example-only"}
```

For coverage error, include safe diagnostic gap position/distance and candidate/catalog counts if known; never claim no real fuel stations exist. Upstream connection/read timeout classification should be consistent; configuration errors should be detected early. Cache errors alone are not API failures. OpenAPI should include success and all meaningful error examples. Optional `/health/` and readiness endpoint can check DB/catalog and report Redis degraded without treating cache outage as core not-ready; no external routing call in health probes.

## 11. Caching, resilience and performance

### 11.1 Redis policy (approved revision)

Use Django's cache abstraction backed by `django.core.cache.backends.redis.RedisCache` and the compatible `redis` Python package. Redis is an independent shared service in Compose alongside Django and PostgreSQL. The cache remains disposable; station data lives in PostgreSQL and spatial indexes in worker memory. No Redis queue, Redis spatial catalog or Celery. Redis availability is not required for mathematically correct optimization.

| Data | Backend | Lifetime / key policy |
|---|---|---|
| Validated geocoded endpoints | Redis | 7 days, provider/region/options/schema version + deterministic hash of normalized text |
| Validated routes | Redis | 24 hours, provider/profile/options/schema version + ordered endpoint coordinates |
| Accepted station catalog + STRtree | In-memory per worker | Until reload/restart after catalog version changes |
| Complete fuel optimization response | Not cached initially | Recompute using current catalog and vehicle/model configuration |
| Failed provider responses | Not cached initially | Explicit errors; no false positive hit |

Key examples: `geocode:v1:geoapify:us:<sha256>`; `route:v1:geoapify:drive:<sha256>`. Hash canonical JSON including normalized text/ordered coordinate pair and all options affecting results; don't round endpoints into accidental key collisions. No user-supplied key injection, raw address in cache key/logs, or reverse-route aliasing. Cached data must carry a schema version and be validated before use; corrupt/obsolete entries are treated as misses. Cache the normalized successful provider representation, not API credentials or full request URL. Keep payload sizes bounded and measure route cache memory; set Redis memory/eviction policy appropriate for disposable entries, avoid unlimited growth. Do not expose Redis publicly. Use short connection/read timeouts for cache operations (proposed 0.2–0.5 seconds locally, adjustable after tests). Confirm actual Django/redis client options and exception behavior for pinned versions.

Graceful degradation is explicit: catch expected cache connection, timeout and serialization errors at the cache wrapper; log a sanitized warning, read failure becomes cache miss; write failure does not invalidate successful upstream result. Do not catch all errors and hide programmer bugs. Upstream call budget still enforced; if both Redis and provider fail, return the appropriate upstream error. Avoid an unbounded retry loop in redis-py as well as HTTPX. Cross-worker cache reuse must be tested. Redis persistence is optional for temporary cached data; a Redis restart may clear cache. No mandatory distributed locking, cache stampede mechanism or stale-if-error policy for MVP; if simultaneous misses duplicate work, measure and document it, add bounded deduplication only if justified. Do not claim one global request per cache key under concurrency.

Example illustrative config (verify actual compatible versions and settings):

```python
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.redis.RedisCache',
        'LOCATION': env('REDIS_URL'),
        'KEY_PREFIX': 'fuel-route-optimizer',
        'TIMEOUT': 86400,
        # Configure redis client connection/socket timeouts with the
        # supported backend OPTIONS for the pinned version.
    }
}
```

### 11.2 External call budget and HTTP lifecycle

Use a reusable synchronous HTTPX client per worker, established after worker fork, with connection pooling and bounded connection limits. Release at worker shutdown. No new client for every stage. Client must support safe use under the configured worker/thread model. Set `follow_redirects=False`, TLS verification enabled, automatic retries disabled for normal API requests, and explicit timeouts. Proposed starting values: connect 3 s, read 10 s, write 5 s, pool 2 s; configurable and tested. Per-operation HTTPX timeouts are not a complete request deadline; a route may exceed expected wall time. Add a documented overall API deadline if needed based on real tests, not a fabricated latency SLA. Cap response size/geometry complexity as appropriate without silently truncating routes. A simple bounded thread pool for independent endpoint geocodes is a possible later latency improvement; no asynchronous rewrite or background queue in MVP.

| Text request state | Normal attempted external calls |
|---|---:|
| Neither endpoint nor route cached | <=3 (2 forward geocode + 1 routing) |
| One endpoint cached | <=2 (1 geocode + 1 routing) |
| Both endpoints cached, route miss | 1 |
| Both endpoints and route cached | 0 |
| Same resolved coordinates | 0–2 geocodes, no routing |
| Failure at any stage | <=3, no automatic retry |

These are modeled upper bounds, not measured success rates. A route cache hit alone does not bypass resolving uncached textual inputs. Use a per-request `ExternalCallBudget` or equally simple counter at the actual transport boundary, increment on every attempted HTTP operation including failed requests. Disable redirects that consume extra network requests. Provider polling and batch jobs are offline and separately measured. API key only via env; do not log URLs containing query credentials. Reject untrusted upstream geometry/schema at adapter boundary. No automatic fallback to another provider or second route call without a documented ADR revision.

### 11.3 Performance engineering plan

First remove avoidable work: offline station enrichment; shared route/location caching; per-worker station snapshot/index; reusable HTTP connections; section-level spatial discovery and geometry projection; only then optimize greedy algorithm (monotonic stack) or parallelize geocoding based on profiling. Avoid external calls when input is invalid. Do not claim Redis, STRtree or a particular algorithm is faster before measuring it.

Measure using `time.perf_counter()` at stages: total request, endpoint geocoding (each), routing, catalog load/DB queries, index build, candidate search, projection, optimizer, detour validation, serialization; capture attempted HTTP call count, cache hits/misses/errors, dataset version, candidate count and selected stops. Measure memory via process RSS and/or tracemalloc with limitations disclosed (native GEOS allocations not fully captured by Python tracemalloc). Compare indexed and reference search with identical semantics; benchmark cold and warm separately. Do not run massive live-provider loops on free quota; use saved sanitized routes/fake providers to isolate local computation.

| Scenario | Required coverage |
|---|---|
| Short trip <500 mi | Cold cache, warm cache; no unnecessary fuel purchase |
| Trip requiring one stop | Correctness and timing |
| Long interstate / coast-to-coast | Geometry length, candidate count, latency, quotas |
| Dense corridor | Reference vs indexed results and performance |
| Sparse/infeasible corridor | Explicit error and latency |
| Fresh worker | DB load, index build, first-request overhead |
| Redis unavailable | Graceful fallback, correct result and <=3 attempts |
| Multi-worker repeat | Verify shared Redis hit, per-worker index independence |

Report methodology: pinned dependencies, hardware/OS, worker configuration, raw hash and accepted station counts, route fixtures, sample sizes, warmup, cache reset scope, whether real network or mock, P50/P95 and individual stage timing. A proposed local benchmark is 30+ repetitions per case after warmup, with enough samples for a meaningful percentile; for live calls use a small quota-aware sample and label percentiles unreliable if too few. Never combine local fixture timings with live network timings as a single P95. Measure on actual evaluator-like setup where possible. Report exact method for percentile interpolation. Benchmark results are pending.

| Results to fill in after implementation | Cold application | Cold cache (catalog warm) | Warm cache |
|---|---|---|---|
| Sample size / route set | Pending | Pending | Pending |
| P50 / P95 total milliseconds | Pending | Pending | Pending |
| HTTP attempts / credits | Pending | Pending | Pending |
| DB query count | Pending | Pending | Pending |
| Spatial search + projection | Pending | Pending | Pending |
| Greedy + detour validation | Pending | Pending | Pending |
| Index init + memory | Pending | Pending | Pending |

### 11.4 Logging and observability

Structured logs with correlation/request ID (generate server-side or validate safe incoming ID), stage durations, error code, provider name, attempted calls, cache hits/misses/errors, catalog version, accepted/candidate/selected station counts and route distance as appropriate. Don't log addresses, query strings containing API keys, raw provider response bodies, auth headers, sensitive input or Redis data. Use logs rather than Prometheus/Grafana for MVP. Expose a basic health endpoint and readiness status; Redis degraded is not a correctness dependency. Bound log volume. All metrics must reflect actual observations, never hard-coded numbers.

## 12. TDD specification

### 12.1 Test strategy and commands

Use pytest and pytest-django, fixtures, parametrization and optional Hypothesis for generated examples. Separate unit tests (no DB/network), integration tests (real PostgreSQL/Redis, local only), provider contract tests (sanitized recorded/mocked responses), API tests (DRF client and fake providers), opt-in live feasibility tests and benchmarks. Default regression suite must not use external credentials or internet. Mock HTTP at transport boundary so call counts include attempted failures. Integration tests should run with actual Redis and PostgreSQL in Compose; LocMemCache is acceptable only as an isolated fake/unit-test convenience and not the production configuration. No SQLite substitution for numeric or constraint integration tests. Separate test DB/cache namespace, never flush shared production Redis. Test concurrency/reload behavior with deterministic fixtures, not sleeps where avoidable.

Suggested commands (adjust to actual project, document exact working commands):

```bash
pytest tests/unit tests/contracts
pytest tests/integration tests/api
pytest -m 'not live and not benchmark'
pytest -m live                    # explicitly opt-in, key + quota required
pytest -m benchmark               # local fixture benchmark by default
```

Tests should be named by behavior, not internal implementation details; require assertions on both output and invariants. Red → Green → Refactor per milestone. Do not weaken tests to make implementation pass. Capture command output and honest failures. Test coverage percentage is secondary to correctness of high-risk behavior.

### 12.2 Traceable acceptance test matrix

| ID | Input / scenario | Expected behavior | ADR |
|---|---|---|---|
| N01 | Exact repeated row ID 4885 x4 | One station; occurrence count 4 | 003 |
| N02 | ID 20 aliases; shuffled input | One ID; stable canonical name and aliases | 003 |
| N03 | ID 1028: 3.449, 3.399 | Effective 3.424 | 003 |
| N04 | ID 4563 repeated 3.399, 3.499, 3.599 | Effective 3.499 independent of repetitions; aliases retained | 003 |
| N05 | Numeric values 3.399 and 3.3990 | One distinct observation with count 2 | 003 |
| N06 | IDs 7,70557 share address | Distinct identities; no address merge | 003/004 |
| N07 | State CA vs AB/ON vs unknown | California retained; Canada filtered; unknown quarantined | 003 |
| N08 | Missing header/blank ID/bad price/negative/NaN/Infinity | Validation or quarantine with reason | 003 |
| N09 | Same ID conflicting address/state/rack | Identity group quarantined, never random winner | 003 |
| N10 | Whitespace and name variants | Stable search keys; raw unchanged | 003 |
| N11 | Repeat import, row reorder, precision | Stable logical content, no duplicates, exact source prices | 003/006 |
| G01 | Correct brand/store/state/POI | Accepted with evidence | 004 |
| G02 | Wrong state/country, city centroid, road only | Not accepted | 004 |
| G03 | Ambiguous shared address | Uncertain unless identity independently validated | 004 |
| G04 | Batch interruption and resume | Previously completed IDs not needlessly repeated; no duplicate imports | 004 |
| G05 | Missing/invalid/out-of-range coordinate | Excluded from catalog; reason retained | 004/006 |
| R01 | Valid geocoder response | Standard internal coordinates and labels | 005 |
| R02 | Ambiguous/invalid/non-US text | Explicit 400 or 422; no invented match | 005 |
| R03 | Route LineString/MultiLineString, ordered steps | Correct normalized geometry and provider distances | 005/008 |
| R04 | GeoJSON lon/lat vs request lat/lon | No coordinate swaps | 005/008 |
| R05 | Invalid JSON, empty geometry, invalid step span | Controlled 502 | 005 |
| R06 | Provider no-route response | Controlled 422 | 005 |
| R07 | Identical origin/destination | Zero consumption, no route call, valid geometry | 002/005 |
| R08 | Known cross-border route | Unsupported-region policy; unknown verification disclosed | 005 |
| S01 | Offset exactly zero, inside, outside and boundary | Inclusive 2-mile criterion | 006/008 |
| S02 | Accepted vs uncertain/unresolved stations | Only accepted enters index | 004/006 |
| S03 | Known metric fixtures, east/west, different latitudes | Distance units correct, not degrees mislabeled | 006/008 |
| S04 | Candidate near route halfway through provider step | Road-position interpolation uses step distance | 008 |
| S05 | Looped/self-crossing geometry and repeated vertex | Distinct occurrences preserved, adjacent projections deduped | 008 |
| S06 | Equal coordinates for distinct source IDs | Preserve separate station identities | 003/008 |
| S07 | Large diagonal bounding-box false positives | Exact local filter removes irrelevant points | 006/008 |
| S08 | Reference scan vs indexed results | Same eligible occurrence set within documented tolerance | 006 |
| S09 | Worker reuses index; restart after import | No per-request rebuild; new catalog version visible | 006/010 |
| F01 | 300 mi, full tank | 30 consumed, 0 purchase, 20 remaining, $0 | 002/007 |
| F02 | 500 mi, full tank and zero reserve | Exactly feasible with zero arrival fuel | 002/007 |
| F03 | 500.1 mi, no stations | Explicit base coverage failure | 007 |
| F04 | 1,100-mi example B | B: 30 gal, D: 30 gal; $180 | 007 |
| F05 | First-cheaper counterexample C | $170 rather than $200 | 007 |
| F06 | No cheaper reachable, destination near | Buy no more than useful demand | 007 |
| F07 | Destination reachable but cheaper station earlier | Buy only enough to reach cheaper station if additional purchase needed | 007 |
| F08 | Fuel already sufficient | No unnecessary purchase/stop | 007 |
| F09 | Equal prices/equal positions | Deterministic optimum cost; no negative gaps | 007 |
| F10 | First gap > initial usable range or station gap > usable capacity | Coverage failure | 007 |
| F11 | Alternative initial fuel and positive reserve | Correct usable range, reserve never breached | 002/007 |
| F12 | Fractional purchase, high-precision prices | No early rounding; correct cost | 002/007 |
| F13 | Invalid vehicle: reserve/capacity/efficiency/fuel bounds | Domain validation failure | 002 |
| F14 | Exhaustive small generated examples | Same min cost/feasibility as independent oracle | 007 |
| F15 | All successful plans | Fuel conservation; nonnegative purchases; ordered positions; capacity and reserve invariants | 002/007 |
| D01 | Selected stop offset 1 mile | 2-mile estimated round-trip detour | 008 |
| D02 | Skipped candidate offset >0 | No added mileage | 008 |
| D03 | Example B offsets 1 and 0.5 mi | 1,103 mi; 60.3 gal purchased; $180.92 total | 008 |
| D04 | Station projected at 500 mi + 1 mi inbound | Selected plan validation failure, not global no-plan assertion | 008 |
| D05 | Between-stop inbound/outbound offsets | Both included exactly once in leg lengths | 008 |
| D06 | Zero-purchase stop after adjustment | Remove and recompute, or explicit tested policy; no phantom detour | 008 |
| D07 | Selected detours increase leg beyond capacity | No successful invalid response | 008 |
| D08 | Estimated cost vs base-model minimum | Distinct values and warnings, no detour optimality claim | 008 |
| DB01 | Unique ID, observed price uniqueness, positive constraints | PostgreSQL rejects invalid records | 006/009 |
| DB02 | Accepted station with null/out-of-range coordinate | Reject | 006/009 |
| DB03 | Forced error during import | Full transaction rollback | 009 |
| DB04 | Decimal round-trip and repeating mean | No float conversion; deterministic rounding | 003/006 |
| A01 | Valid text request, fake providers | 200; full schema, attribution, stops and summary | 009 |
| A02 | Blank/missing/non-string/oversized body | 400; zero external calls | 009 |
| A03 | No refuelling needed | Empty stop array; correct consumption and remaining fuel | 002/009 |
| A04 | Coverage vs detour-validation errors | Distinct 422 codes and messages | 007/008/009 |
| A05 | Provider unavailable/rate-limit/timeout/bad response | Correct 503/504/502 mapping | 009/010 |
| A06 | Unhandled exception | Sanitized 500 with request ID; no credential leak | 009 |
| A07 | Cent rounding discrepancy | Displayed stops + adjustment = displayed total | 009 |
| C01 | Fully cold text request | <=3 attempted HTTP operations | 010 |
| C02 | One or both geocode hits | <=2 or <=1 calls respectively (route miss) | 010 |
| C03 | Both geocodes and route hit | 0 external calls, fresh optimizer execution | 010 |
| C04 | Expiry/version changes/reversed endpoints/profile options | Correct misses/key separation | 010 |
| C05 | Provider fails | No successful cache write, attempted call counted | 010 |
| C06 | Redis read timeout / outage | Treat as miss; valid result if provider succeeds | 010 |
| C07 | Redis write error | Successful calculation returned, warning logged | 010 |
| C08 | Two workers share Redis | Reuse normalized successful results | 010 |
| C09 | Reload station prices | New cost even with cached route | 006/010 |
| C10 | Extra redirect/retry attempt | Disabled or blocked by budget | 010 |
| C11 | Corrupt cached entry | Treat as miss safely, validate replacement | 010 |
| C12 | Cache/provider unavailable simultaneously | Correct upstream error within budget | 010 |

### 12.3 Independent exhaustive reference solver

Use small integer-distance/fuel-unit cases where all leg consumption and capacity are integral in chosen fuel units (e.g., 1 gallon or tenths of a gallon). For each ordered station, enumerate feasible integer purchases from zero through remaining capacity, propagate arrival at next station, discard states violating reserve/capacity, keep minimum accumulated cost for every feasible state. No purchase at virtual non-selling endpoints. At destination take minimum cost among feasible final states, or report infeasible. This is a small finite exhaustive/DP oracle, not production algorithm. Generate bounded random fixtures, fixed seeds, prices as integer cents/Decimal; compare exact minimum cost and feasibility, not exact stop list when multiple optima exist. Include origin station, equal prices and positions, initial/reserve bounds, no stations, and exact-range cases. The discrete oracle validates integer-aligned instances; it does not prove continuous correctness for arbitrary fractional values or detours. Add analytical fractional tests separately and retain the exchange argument.

Property checks: distance nonnegative; fuel at every arrival/departure in bounds; sum purchased minus consumed equals change in tank; only positive actual purchases; monetary cost equals sum quantity × price; no off-catalog station; deterministic tie policy; indexed/reference equivalence. For detour tests validate estimated itinerary independently by replaying actual modeled legs; don't reuse the exact same formula implementation in both production and test oracle without independent expected examples.

## 13. Implementation milestones

Three-day target is from the assessment; confirm the real receipt time/deadline with Jackson. The following is a prioritized schedule, not guaranteed duration. Provider credentials/quota and station matching are critical path. No additional design work should delay the initial feasibility experiments.

| Phase | Deliverable and definition of done | Priority |
|---|---|---|
| 0 — Day 1 start | Verify original assessment, repository state, file/hash, current dependencies, permission to distribute data. Establish API key via local env (Jackson supplies it, never commit). Run G1/G2 on samples, record outcomes, update conditional ADRs | Critical |
| 1 — Day 1 | Scaffold Django/DRF/PostgreSQL/Redis Compose, pytest setup, models/migrations, audit and normalization tests/commands. Produce reproducible normalized catalog and manifest. Start quota-aware bulk enrichment only after gate evidence | Critical |
| 2 — Day 1/2 | Pure domain TDD: vehicle validation, greedy algorithm, reference oracle, exact fixtures and constraints. Implement provider contracts/fakes and sanitized response fixtures. Must pass unit tests without network | Critical |
| 3 — Day 2 | Implement accepted-coordinate import, immutable worker catalog, STRtree corridor search, route projection and reference tests. Continue enrichment across quota reset; report actual coverage. Validate real representative routes against catalog | Critical |
| 4 — Day 2/3 | Detour estimator and revalidation, application service, DRF endpoint, errors, Redis cache wrapper, pooled HTTPX, call budget and logging. Pass API/DB/cache integration tests and demonstrate at least one real refuelling journey | Critical |
| 5 — Day 3 | Run cold/warm benchmarks, verify correctness/performance, only justified optimizations. Document actual latency, sample sizes, known gaps. OpenAPI/health/lint if time | High |
| 6 — Day 3 | Clean checkout reproducibility, reviewer README, Postman collection, GitHub publication after licensing review, Loom <=5 min, final submission verification | Critical |

For every milestone: list tests written first, code files changed, actual test command/output, remaining issues, ADR changes and next gate. Commit small coherent changes (e.g., `test: define greedy fuel planning cases`, `feat: implement fixed-route greedy optimizer`, `test: validate provider adapter`, `feat: import normalized station catalog`). No artificial history or fabricated test-first claims; commit what was actually done. If an existing repo has code, inspect and preserve useful work instead of overwriting. Use `git status`, review diffs and avoid unrelated changes.

If feasibility fails: do not stall in theoretical discussions. Record G1/G2 evidence and choose a practical fallback with Jackson; use a validated partial catalog if needed, explicitly label coverage and limit demo to honest feasible journeys. Never use arbitrary station coordinates or fake provider success in the final live demo. Synthetic tests are legitimate when clearly labelled. If no genuine refuelling route can be demonstrated, report blocker and partial work rather than claiming completion. Prefer a correct smaller implementation over unnecessary features.

## 14. Deployment, security and submission

### 14.1 Dependencies and reproducibility

Official Django release page and security announcement show **Django 6.1.4** on 6 December 2026 (released 2 December); official DRF docs list Django 6.1 support. Use latest stable patch release verified when implementation starts, not pre-release/dev or stale version. Check Python compatibility and DRF release notes; Python 3.13 is a reasonable starting candidate, subject to verified compatibility with pinned Django, DRF, Shapely, pyproj and psycopg wheels. Pin compatible versions and transitive lock where practical; verify actual installs/tests. Suggested packages: Django, djangorestframework, psycopg, shapely, pyproj, httpx, redis, pytest, pytest-django, optional hypothesis and an OpenAPI generation package compatible with pinned DRF. Use standard tools (Ruff, typing checks if helpful); no speculative dependencies. Choose supported PostgreSQL/Redis image tags and pin exact versions after validation. No `latest` images in reproducible final setup.

Compose services: `web`, `db` (PostgreSQL), `redis`. DB volume persistent; Redis cache disposable; healthchecks and startup sequencing; migrations run explicitly. Web only exposed host port for demo; DB/Redis internal network by default. Environment configuration example names (not real credentials): `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `DATABASE_URL` or explicit `POSTGRES_*`, `REDIS_URL`, `GEOAPIFY_API_KEY`, `GEOCODE_CACHE_TTL_SECONDS=604800`, `ROUTE_CACHE_TTL_SECONDS=86400`, `CORRIDOR_RADIUS_MILES=2`, timeout settings, `MAX_EXTERNAL_CALLS=3`, dataset path/version. Django does not read DATABASE_URL automatically without a parser; either use explicit variables or add/configure a justified parser. Never put a key in `.env.example`. Ignore `.env`, raw/derived restricted data, local outputs and secrets. Do not publish database dumps containing restricted station data without permission.

Suggested setup workflow (ensure actual README matches implementation):

```bash
cp .env.example .env
# Set local secrets and provider key; place authorized raw/curated data locally.
docker compose up -d db redis
docker compose run --rm web python manage.py migrate
# Run audit/normalization/enrichment/import as documented, or import authorized curated catalog.
docker compose up -d web
docker compose run --rm web pytest -m 'not live and not benchmark'
```

Use an appropriate WSGI server for benchmark/deployment (pin compatible dependency if using gunicorn); Django dev server is acceptable only for local demonstration and clearly labelled. Document clean checkout steps, expected readiness, required data path, time/quota cost of first-time enrichment, and fixture-only mode distinct from live mode. Do not make web startup call provider thousands of times or rebuild index repeatedly. Check that a reviewer with valid key and authorized data can run the API without manual code edits. No claim of public deployment unless actually deployed.

### 14.2 Security and reliability

No authentication requirement in assessment; local/demo endpoint may be unauthenticated. If exposing publicly, add appropriate protection and rate limits for provider quota before deployment; do not expose a public unlimited key-backed API. Validate request length/types, safe error messages, no secret logs, TLS for provider, fixed trusted provider base URL (no arbitrary user-specified upstream URL), environment-based secrets and production DEBUG false. Use safe cache trust boundary: Django Redis serialization may use pickle internally; Redis must not be writable by untrusted clients. Use private network/auth as appropriate. DB migrations and least-privilege credentials; don't use a superuser in public production. Keep dependency versions patched. Dataset publication/attribution gates are independent of technical correctness. Avoid committing confidential application materials or proprietary CSV to public GitHub without authorization.

### 14.3 Deliverable checklist

- [x] Source code and pinned dependencies published on GitHub `main`.
- [x] Technical design updated with implementation evidence, measured results and remaining scope limits.
- [x] README documents the problem, setup, API, station-data workflow, tests, measurements, and pilot coverage.
- [x] Reproducible CSV audit, normalization manifest, local reviewed-coordinate evidence, and attributed routing responses.
- [x] Live API verified for a short zero-purchase route and the four-stop New York–Miami demo, with geometry, station markers, and fuel cost.
- [x] Postman collection and curl example for localhost. The collection passed all five Newman checks.
- [x] Unit, integration, provider contract, and API tests passed. Live smoke tests and offline benchmark reports are labeled separately.
- [x] Live cold/warm call counts verified. An automated test exercises cache degradation.
- [x] Fresh Docker setup verified for migrations, tests, service startup, and a read-only mount for importing the authorized enriched catalog.
- [ ] If the reviewer needs to repeat the live multi-stop demo, confirm an authorized way to share the enriched catalog and its manifest.
- [ ] Loom recording <=5 minutes (per discussed requirement), actual API response and concise code walkthrough; check video accessibility before sending.
- [ ] Confirm the deadline, repository visibility requirements and submission instructions against the original invitation.

Share the GitHub repository link so the interviewer can review `main` and run the automated tests using the README. A live request also requires a Geoapify key. A live trip that needs fuel stops requires the enriched catalog and its manifest. The recording can show the live multi-stop trip with the locally imported catalog. Share those files privately if the interviewer needs to rerun that trip and sharing is authorized.

The pilot demonstrates New York–Miami. Routes with too few verified stations can return a coverage error. If the original invitation expects working fuel plans across many US routes, expand the catalog using the existing review and import commands. Verify station identities and coordinates against source listings, then test several long routes in different regions.

The approved scope returns GeoJSON for the route and station coordinates for pins. If the original invitation requires a visible map, confirm that requirement before adding a map view. A cold request uses two address lookups and one driving-route request. Check the invitation for the exact call limit before changing the provider workflow.

### 14.4 Suggested Loom outline (target under five minutes)

| Time budget | Demonstration |
|---|---|
| 0:00–0:30 | Introduce assessment and fixed-route, full-tank/price assumptions |
| 0:30–1:40 | Postman live route requiring fuel, show base geometry/station markers, gallons and cost; explain modeled detours |
| 1:40–2:20 | Repeat request, demonstrate measured cache hit and external call count; short route or coverage error if time |
| 2:20–3:30 | Walk through service layer, pure greedy optimizer and provider adapter, PostgreSQL/Redis/STRtree separation |
| 3:30–4:20 | Show tests, verified data audit and actual cold/warm benchmark results |
| 4:20–4:55 | State limits: incomplete geocoding if applicable, no verified road detours/global detour optimum; GitHub and setup |

The [recording walkthrough](README.md#record-the-assessment-demo) includes the Postman requests, the four files to show, and a script timed to about four minutes and forty seconds. Recording and verifying the Loom link remain open.

## 15. Risks, limitations and open questions

| Risk / unresolved item | Impact | Mitigation / owner action |
|---|---|---|
| G1 batch matching fell below the gate | High: six of 100 candidates were corroborated in the first-pass review | The manual fallback verified a six-station demo corridor. Bulk enrichment still needs improved matching and approval |
| G2 runtime routing validated on sampled routes | Low for the demo. Maximum route distance and billed credits still need account evidence | Six live routes returned geometry, including the coast-to-coast and Canadian-crossing cases |
| Daily free credits insufficient for single-day enrichment | High: at least 3,313 item credits before overhead | Start early across quota periods, resume, partial catalog transparent if necessary |
| Reviewer needs their own Geoapify key | Live requests require provider credentials | Configure the key locally. The Compose test suite and health check run without a key |
| Data licensing unknown | High: public repository may expose proprietary data | Confirm employer and provider permissions; synthetic fixtures and local import if restricted |
| Catalog sparse or unresolved in regions | High: valid road trip may yield coverage error | Report actual coverage, no fabricated stations, test representative corridors |
| Detour approximation | High: selected station may be inaccessible or actual distance greater | Clear API warnings; model inbound/outbound fuel; distinguish validation failure from global infeasibility |
| Zero default reserve | High for real-world use | Disclose mathematical assumption; configurable internal positive reserve, not real-world guidance |
| Base greedy vs detour-aware optimum | Medium/high: final selected stops may not minimize real cost | Explicit scope; optional future detour-aware optimization, not silently claim optimal |
| WGS84/CRS/step interpolation errors | High: incorrect distances and ordering | Local projection, conservative envelopes, reference tests and provider consistency checks |
| Border/region verification and truck suitability | Medium/high | Restrict documented scope, validate known crossings, disclose unknown; standard driving not certified truck route |
| Source fuel type, currency, units and date missing | Medium | Assumed USD/US gallon, no current-price claim, normalized observations |
| Per-worker catalog refresh | Medium: inconsistent prices between workers after import | Atomic import, version manifest, restart workers; no complete fuel plan cache |
| Redis outage or concurrent misses | Medium: additional external calls/latency | Graceful fallback, <=3 attempts per request, bounded timeouts and logs |
| Latest Django/DRF dependency compatibility | Medium | Verify versions, lock and run tests early; document any necessary changes |
| Live measurements cover a small sample | Medium: sample cannot support a live latency percentile | Keep the measured live smoke tests separate from the 30-sample replay results |
| Original assessment full text/deadline not rechecked | Medium | Jackson checks invitation before implementation/submission |

The approved design intentionally does not solve exact road-network detours or globally optimize all possible routes. A future improvement could use a routing matrix for candidate road access and an exact detour-aware optimizer, but that changes the call budget, cost model and algorithm. Another future migration is PostGIS for database-native spatial queries and larger/frequently updated shared catalogs. Neither is MVP. Retain the conditional status of provider decisions until actual evidence is obtained. No actual implementation, live enrichment, road-access validation, benchmark or regression run has been performed at design baseline.

### Decision details added during consolidation (reviewable)

The approved discussions left some implementation details open. This document proposes: explicit contiguous-US default, canonical longest-name/lexicographic tie policy, 12 fractional decimal digits and HALF_EVEN mean / HALF_UP final cents with rounding adjustment, local section CRS and reference search, remove/recompute zero-purchase detour visits, specific API validation and field names, snapshot lifecycle and proposed timeout/config/test defaults. These are practical defaults, not separately approved new ADRs. Validate against the original requirements, provider fixtures and owner review; if they conflict with an approved decision or materially affect behavior, amend the design instead of silently choosing. The detour model, Redis decision, vehicle defaults and algorithm scope are approved policies, not new assumptions.

## 16. Interview reference

Use these as explanations of design intent; after implementation substitute actual measured results and actual evidence. Do not claim tests or fixes were implemented until verified. Be prepared to explain the numerical examples in section 7 and the real CSV examples in section 4.

| Likely question | Core response |
|---|---|
| What was the problem? | Given two US locations, obtain a road route and plan cost-effective fuel purchases for 50-gallon/10-MPG constraints using a supplied CSV. Separate route choice from refuelling optimization. |
| Why fixed path? | Joint road-network and price optimization is larger and conflicts with the short deadline and external API budget. Optimize along one provider route and be explicit about scope. |
| Why greedy? | Under the fixed-path assumptions, buy just enough to reach the first cheaper reachable station; otherwise buy useful capacity. Exchange argument establishes optimality for the idealized model. |
| Why not cheapest reachable? | At $4 now, $3 at 100 mi, $2 at 400 mi, end at 600: stopping at the intermediate station costs $170 vs $200 going directly to cheapest. |
| Why not DP? | Fractional fuel creates many possible states. Greedy solves the ideal fixed-path problem without discretization. Use exhaustive small cases as independent test oracle. |
| What is the complexity? | Sort O(N log N), simple lookahead O(N²) worst-case; optional monotonic stack yields O(N) after sorting. N is route-local candidates. Actual timings require benchmarks. |
| Why full starting tank? | Explicit modeling assumption based on the 500-mi range; starting fuel's historical cost unknown. Report additional purchases, consumed and remaining separately. |
| What was wrong with CSV? | 8,151 rows, 6,738 IDs, 6,626 US IDs, no coords or timestamp, repeated names/prices and shared addresses. Give actual examples ID 1028, 4563, 7 and 70557. |
| Why mean distinct prices? | No time/order evidence; avoid optimistic min, arbitrary latest and repeated-row frequency bias. Preserve observations and counts, treat mean as estimate. |
| Why not merge identical addresses? | Different OPIS IDs can share highway exit/address but represent distinct businesses; Big Cabin example. |
| How did you geocode? | Offline identity-rich batch queries with accepted/uncertain/unresolved evidence, no city-center substitution. Explain actual gate results once available. |
| Why PostgreSQL instead of SQLite? | Both can handle small catalog. PostgreSQL provides precise NUMERIC, constraints, consistent imports and alignment with Spotter's stack. SQLite would be viable for simpler deployment. |
| Why Shapely instead of PostGIS? | Small predominantly static catalog; application-side index, independent spatial testing and separation. PostGIS is valid for frequent updates/shared spatial queries; no unsupported speed claim. |
| What is STRtree? | Immutable spatial bounding-box index. Query candidate envelopes then exact modeled distance; rebuild when dataset changes. |
| Why pyproj? | WGS84 coordinates are degrees; use suitable local projections and geodesic calculations for metric distances, not degree-based mileage. |
| How do you find route positions? | Project station onto ordered geometry; interpolate provider cumulative road distance within steps; retain separate offset and repeated-route occurrences. |
| How do you model detours? | Twice geometric offset for selected stops, inbound/outbound included in legs, re-optimize purchase quantities and validate. Approximate only, not navigable road or exact optimum. |
| What if detour validation fails? | Return a specific failure for chosen plan. Other combinations might work; don't falsely assert no feasible plan exists. |
| Why service layer? | Thin HTTP validation/representation, centralized orchestration; pure algorithm isolated and independently testable. |
| Why Protocol not ABC everywhere? | Structural contracts where substituting providers/test doubles is meaningful; avoid unnecessary abstractions. |
| Why repository with Django ORM? | Focused catalog access and typed domain mapping, not generic CRUD wrappers; tests can use fake catalog. |
| Why Redis? | Shared endpoint/route cache across workers reduces repeated upstream calls. Django cache abstraction isolates backend; Redis failure degrades to provider calls within budget. |
| Why not cache final result? | Station prices/catalog and vehicle/model policy may change; recompute using current loaded catalog while reusing route data. |
| Why no Celery/microservices? | Runtime workflow is a synchronous bounded request; offline prep is management commands. No independent deployment/queue requirement. |
| How did you test? | Pure unit tests, independent oracle, actual PostgreSQL and Redis integration, provider contract fixtures and opt-in live gates. Show actual test results when done. |
| How did you make it fast? | Eliminate runtime station geocoding, cache provider results, reuse HTTP connections and spatial index. Measure cold/warm stage latency before additional optimization. |
| What would you improve? | Better station/access validation, real road detour-aware optimization, wider verified coverage, shared catalog lifecycle, PostGIS if future scale warrants. |

## 17. References and evidence

Primary data evidence: `fuel-prices-for-be-assessment.csv`, SHA-256 and audit definitions in section 4. Exact data counts were recomputed directly from the attached CSV on 6 December 2026. The full original assessment invitation was not independently reopened; requirements above reflect the agreed discussion and must be checked before submission. Provider documentation confirms published features/terms, not that this project's account or routes work. Verify current details at implementation time. URLs below are references, not measured project outcomes.

- Django official release download page: https://www.djangoproject.com/download/ — latest stable version checked on 6 December 2026.
- Django 6.1.4 security release announcement, 2 December 2026: https://www.djangoproject.com/weblog/2026/dec/02/security-releases/
- DRF official supported versions and release notes: https://www.django-rest-framework.org/ and https://www.django-rest-framework.org/community/release-notes/
- Django cache framework / built-in Redis backend: https://docs.djangoproject.com/en/6.1/topics/cache/
- Geoapify Routing API schema and pricing: https://apidocs.geoapify.com/docs/routing/
- Geoapify batch geocoding: https://apidocs.geoapify.com/docs/geocoding/batch/ ; batch pricing: https://www.geoapify.com/pricing-details/
- Geoapify terms and attribution: https://www.geoapify.com/terms-and-conditions/ ; geocoding reuse guidance: https://www.geoapify.com/geocoding-api/ — confirm exact plan/source license before redistribution.
- Shapely STRtree: https://shapely.readthedocs.io/en/stable/strtree.html — query-only immutable index; confirm behavior of pinned version.
- pyproj geodesic and transformation reference (implementation verification): https://pyproj4.github.io/pyproj/stable/api/geod.html and https://pyproj4.github.io/pyproj/stable/api/transformer.html
- Khuller, Malekian, Mestre, *To Fill or Not to Fill: The Gas Station Problem*: https://doi.org/10.1145/1978782.1978791 ; project overview https://www.cs.umd.edu/projects/gas/ — fixed-path problem background, not a claim of detour-aware optimality.
- HTTPX client and timeout reference (implementation verification): https://www.python-httpx.org/advanced/clients/ and https://www.python-httpx.org/advanced/timeouts/
- PostgreSQL numeric type reference (implementation verification): https://www.postgresql.org/docs/current/datatype-numeric.html
- Potential alternatives to investigate only if needed: US Census Geocoder https://geocoding.geo.census.gov/ ; public Nominatim usage policy https://operations.osmfoundation.org/policies/nominatim/ ; Overture Maps https://docs.overturemaps.org/ ; OSRM https://project-osrm.org/ . These are candidate resources, not validated fallback results.

---

**End of design baseline.** Start with feasibility gates and incremental TDD. Update this file with actual implementation decisions, measurements and evidence; preserve the distinction between approved policies and verified outcomes.
