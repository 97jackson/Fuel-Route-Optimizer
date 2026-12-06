# Fuel Route Optimizer

A Django REST Framework backend for planning fuel purchases along a fixed US driving route. This checkout contains the project foundation. The journey endpoint, station catalog, and optimizer are later milestones.

## Local Python setup

Use the workspace virtual environment for Python development and tests that do not need PostgreSQL or Redis.

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install --only-binary=:all: -r requirements.txt
DJANGO_SECRET_KEY=development-only-test-key python -m pytest -q -m 'not integration'
```

## Run the full stack

Use Docker with the Compose plugin for the full local stack and integration tests. Create a local `.env` from the template if one does not already exist.

```sh
cp -n .env.example .env
```

Set `DJANGO_SECRET_KEY` and `POSTGRES_PASSWORD` in `.env` to independently generated values. For example, run `python3 -c 'import secrets; print(secrets.token_urlsafe(48))'` separately for each value. The setup tests and process health endpoint work without a Geoapify key.

```sh
docker compose up -d --wait db redis
docker compose run --rm --build web python manage.py migrate
docker compose up -d web
curl --fail http://127.0.0.1:8000/health/
```

The web service uses Django's development server on port 8000, bound to the host loopback interface. `GET /health/` returns `{"status":"ok"}` when Django can handle requests. PostgreSQL and Redis are reachable within the Compose network. PostgreSQL uses a persistent volume and Redis uses a disposable cache.

## Tests

```sh
docker compose run --rm web python manage.py check
docker compose run --rm web python -m pytest -q -p no:cacheprovider
```

The integration tests use PostgreSQL and Redis. Pytest-Django creates a separate test database, and the cache test uses a short-lived unique key. Run `docker compose stop` when finished to stop the containers and keep the PostgreSQL data.

The design uses a thin Django REST Framework API, a service layer, and a fuel optimizer that runs independently of Django. Geoapify provides road routes, PostgreSQL stores station data, and Redis caches route and location lookups. The initial scaffold provides the runtime configuration and process health endpoint. [Technical design](TECHNICAL_DESIGN.md)

Keep the supplied assessment CSV, the detailed feasibility report, provider response files, and credentials local.
