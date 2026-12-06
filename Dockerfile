FROM python:3.13.18-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN python -m pip install --no-cache-dir --only-binary=:all: -r requirements.txt \
    && python -m pip check

RUN useradd --create-home app
COPY manage.py pyproject.toml ./
COPY config/ config/
COPY fuel_planner/ fuel_planner/
COPY tests/ tests/

USER app
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
