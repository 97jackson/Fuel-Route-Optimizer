# Fuel Route Optimizer

A Django REST Framework backend for planning fuel purchases along a fixed US driving route. It uses Geoapify for address lookup and routing, PostgreSQL for the verified station catalog, and Redis to reuse provider results.

## Environment setup

Create a local `.env` from the template if one does not already exist.

```sh
cp -n .env.example .env
```

Set `DJANGO_SECRET_KEY` and `POSTGRES_PASSWORD` in `.env` to independently generated values. For example, run `python3 -c 'import secrets; print(secrets.token_urlsafe(48))'` separately for each value. The setup tests and process health endpoint work without a Geoapify key.

Django loads the project-root `.env` automatically. Variables already set in your terminal or by Docker Compose take precedence.

## Native development on macOS

Use Python 3.13, Homebrew PostgreSQL 17 and Redis, and the workspace virtual environment.

```sh
brew install postgresql@17 redis
export PATH="$(brew --prefix postgresql@17)/bin:$PATH"
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install --only-binary=:all: -r requirements.txt
bash scripts/local-services.sh start
python manage.py migrate
python -m pytest -q
python manage.py runserver
```

Native PostgreSQL listens on `127.0.0.1:55432` and Redis on `127.0.0.1:56379` with the example settings. The start command initializes the PostgreSQL cluster under `.local/` on first use. It creates the development database and a login with permission to create the separate pytest database. Run `bash scripts/local-services.sh stop` to stop both services. PostgreSQL data persists under `.local/postgres/`.

## Run a fresh clone with Docker

Use Docker with the Compose plugin to build and run the stack in containers. Compose uses its own database and cache service addresses.

```sh
docker compose up -d --wait db redis
docker compose run --rm --build web python manage.py migrate
docker compose up -d web
curl --fail http://127.0.0.1:8000/health/
```

The web service uses Django's development server on port 8000, bound to the host loopback interface. `GET /health/` returns `{"status":"ok"}` when Django can handle requests. PostgreSQL and Redis are reachable within the Compose network. PostgreSQL uses a persistent volume and Redis uses a disposable cache.

For the live refuelling demo, get the authorized enriched catalog and its adjacent manifest and place both under `data/curated/`. Set your own `GEOAPIFY_API_KEY` in `.env`, then run:

```sh
docker compose run --rm --user "$(id -u):$(id -g)" \
  -v "$PWD/data/curated:/app/data/curated:ro" \
  web python manage.py import_fuel_stations --input data/curated/nyc-miami-enriched.jsonl
docker compose up -d --force-recreate web
```

The health check, validation requests, and test suite work from a fresh clone. Valid live trips require a server-side Geoapify key. Trips that need refuelling also require the verified catalog.

## Tests in Compose

```sh
docker compose run --rm web python manage.py check
docker compose run --rm web python -m pytest -q -p no:cacheprovider
```

The integration tests use PostgreSQL and Redis. Pytest-Django creates a separate test database, and the cache test uses a short-lived unique key. Run `docker compose stop` when finished to stop the containers and keep the PostgreSQL data.

## Prepare the station dataset

These commands run offline and work without PostgreSQL, Redis, or a Geoapify key.

```sh
python manage.py audit_fuel_data --input fuel-prices-for-be-assessment.csv --output data/reports/audit.json
python manage.py normalize_fuel_data --input fuel-prices-for-be-assessment.csv --output data/curated/normalized.jsonl
```

The audit contains source line numbers and quarantine reasons. Normalization produces one JSONL record per usable OPIS ID, including Canadian records for auditing. The adjacent `normalized.manifest.json` records the source hash, catalog hash, normalization version, and counts. The JSONL is deterministic for equivalent input rows.

Apply a reviewed coordinate file locally after verifying each station against its operator listing.

```sh
python manage.py enrich_station_coordinates \
  --input data/curated/normalized.jsonl \
  --verified data/curated/nyc-miami-coordinate-review.json \
  --output data/curated/nyc-miami-enriched.jsonl
```

The review JSON uses a top-level `catalog_sha256` from the normalization manifest and a `stations` array. Each entry gives `opis_id`, `store_number` as a string, `city`, `state`, numeric `latitude` and `longitude`, public HTTPS `source_url`, and ISO date `reviewed_on`. The command checks the station identity, preserves CSV prices, and marks only reviewed stations as accepted. Its manifest identifies the result as partial coverage.

With local PostgreSQL running and migrations applied, import the accepted stations from the enriched file.

```sh
python manage.py import_fuel_stations --input data/curated/nyc-miami-enriched.jsonl
```

The importer verifies the adjacent manifest and writes stations and their price observations in one transaction. You can rerun the same import without duplicates. Partial imports preserve other stations from the same normalized dataset and reject a different dataset version. Inspect the enriched manifest to see how much of the source catalog has been verified.

The route search loads accepted US stations from PostgreSQL into a reusable spatial index. It finds stations within two miles of a route and returns how far into the trip each one appears. The saved New York–Miami route found all six verified stations and produced four fuel stops in the base-route plan.

The detour estimator recalculates fuel purchases after adding the geometric round trip to each selected station. The New York–Miami replay added 2.026 estimated miles, and the longest estimated leg was 405.060 miles. These offsets approximate detours. Actual station access depends on the road network.

## Plan a journey

Set `GEOAPIFY_API_KEY` in your local `.env` and start Django. Trips that need refuelling also need an imported station catalog.

```sh
curl --fail-with-body http://127.0.0.1:8000/api/v1/journeys/optimize/ \
  -H 'Content-Type: application/json' \
  --data '{"start":"New York City, NY, USA","destination":"Miami, FL, USA"}'
```

The response includes map geometry, fuel stops, total distance with estimated detours, and estimated fuel purchase cost. A trip within the starting fuel range skips the catalog and returns an empty list of fuel stops. The current catalog is a verified pilot subset, so coverage varies by route. Restart Django after updating the catalog to rebuild the worker's station index.

The planner assumes a full 50-US-gallon tank at 10 MPG, giving a 500-mile starting range. It plans purchases along the provider's driving route, checks verified stations within two miles, and allows partial refuelling. `summary.estimated_fuel_purchase_cost_usd` covers fuel bought during the trip, using the supplied CSV prices. Prices have no timestamp or specified fuel type. The total distance includes any estimated station detours. When rounded stop costs differ from the rounded total, `summary.rounding_adjustment_usd` gives the difference.

Route data powered by [Geoapify](https://www.geoapify.com/) and © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).

In one live New York–Miami run with six verified catalog stations, the API returned four stops and an estimated additional purchase cost of $269.50. The cold request made three Geoapify calls and the repeat request reused all three results from Redis. The estimate uses prices from the supplied CSV.

## Postman demo

Import the [Fuel Route Optimizer collection](postman/Fuel-Route-Optimizer.postman_collection.json). Its `base_url` defaults to `http://127.0.0.1:8000`.

1. Run **Health check** to confirm Django is reachable.
2. Run **Short trip — no fuel purchases** with Geoapify configured.
3. Run **New York to Miami — plan fuel stops** after importing the verified catalog.
4. Run **Repeat New York to Miami — reuse provider results** to compare the fuel plan. Find its `request_id` in the Django terminal or `docker compose logs web` and check for `0 calls, 3 cache hits`.
5. Run **Invalid request — missing destination** to see the validation error.

Each journey request logs an indented summary with the UTC timestamp, HTTP status, and request ID. Successful plans include the route, catalog, provider calls, cache hits, and planning time. **Response time** is measured in milliseconds from entry into the Django view through JSON rendering. **Planning time** measures the journey service. Postman's timing also includes the HTTP connection and transfer.

## Measure journey performance

With PostgreSQL and Redis running, replay a saved feasibility response report locally. For trips that need fuel, import the matching station catalog first.

```sh
python manage.py benchmark_journeys \
  --fixture data/reports/geoapify-phase0/g2-nyc-miami.json \
  --output data/reports/benchmark-nyc-miami.json
```

The report records one first request, then 30 cold-cache and 30 warm-cache requests. Geoapify responses are replayed in memory, while PostgreSQL, Redis, and Django handle the rest of the request. P50 and P95 use nearest rank. Cold-cache requests use isolated Redis keys, and the benchmark cleans up its own keys.

| Recorded route | Cold P50 / P95 | Warm P50 / P95 |
|---|---:|---:|
| Chicago → Milwaukee | 6.658 / 8.282 ms | 2.627 / 5.372 ms |
| New York → Miami | 242.506 / 280.289 ms | 214.930 / 274.226 ms |

These are single-process measurements from one Mac using saved provider responses and the six-station catalog. Live provider latency and larger catalogs can change the results.

## Record the assessment demo

Before recording, start the native services and Django, or start the Docker stack. Confirm the verified New York–Miami catalog is imported. Import the [Postman collection](postman/Fuel-Route-Optimizer.postman_collection.json) and run **Health check**. Keep credentials and the raw CSV out of the recording.

| Time | Show | Say |
|---|---|---|
| 0:00–0:30 | README and the journey request | “You give the API a start and a destination. Geoapify supplies the driving route. The vehicle starts with a full 50-gallon tank and gets 10 miles per gallon, so it can drive up to 500 miles before refuelling.” |
| 0:30–1:30 | **New York to Miami — plan fuel stops** in Postman. Expand `summary` and one item in `fuel_stops`. | “This is the road route from Geoapify. The app checks verified stations within two miles of it and works out where to buy fuel and how much to buy. This run shows the number of stops and the estimated cost of the fuel purchased during the trip.” |
| 1:30–2:00 | Repeat the request and find its request ID in the server log. | “Redis saves the address lookups and road route. The repeat can reuse all three, while the app runs the fuel calculation again. The log shows the call count and server-side response time.” |
| 2:00–3:25 | Open the four code files listed below. | “The import prepares station prices and PostgreSQL stores the verified stations. The service calls the parts in order. The optimizer looks ahead for the first cheaper station it can reach, then buys only the fuel needed to get there. The detour check adds the estimated distance to each chosen station and back, then checks the fuel again.” |
| 3:25–4:10 | Tests and the benchmark table in this README. | “The automated suite passed 107 tests. I also ran the Postman collection against a fresh Docker setup. The benchmark replays saved Geoapify responses, so it measures app work separately from the live network.” |
| 4:10–4:40 | The coverage warning and Docker instructions. | “The demo catalog has six verified stations for this corridor. Other routes may have gaps. Detours are estimates, and the fuel prices come from the supplied CSV.” |

For the code walkthrough, open these files in order:

1. [Station import command](fuel_planner/management/commands/import_fuel_stations.py) reads the verified catalog and saves it.
2. [Journey service](fuel_planner/services/journey_planning.py) calls address lookup, routing, station search, and fuel planning.
3. [Fuel optimizer](fuel_planner/domain/optimizer.py) decides how much fuel to buy at each stop.
4. [Detour estimator](fuel_planner/spatial/detour_estimator.py) accounts for leaving and returning to the route.

A verified live run returned four stops and $269.50 in estimated additional fuel purchases. Use the values on screen during the recording.

The design uses a thin Django REST Framework API, a service layer, and a fuel optimizer that runs independently of Django. Geoapify provides road routes, PostgreSQL stores station data, and Redis caches route and location lookups. The initial scaffold provides the runtime configuration and process health endpoint. [Technical design](TECHNICAL_DESIGN.md)

Keep the supplied assessment CSV, the detailed feasibility report, provider response files, and credentials local.
