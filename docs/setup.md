# Running the project

## Docker

Start PostgreSQL and execute the clean pipeline from the repository root:

```bash
docker compose up -d postgres
docker compose run --rm pipeline python scripts/pipeline.py --orders 100000 --report-dir reports/run-clean --docs
```

Each execution needs a new report directory. The dirty demonstration changes the raw and staging data but does not rebuild the reporting tables.

```bash
docker compose run --rm pipeline python scripts/pipeline.py --orders 100000 --dirty --report-dir reports/run-dirty
docker compose run --rm pipeline python scripts/verify_demo.py reports/run-dirty/summary.json
```

Restore clean data afterward:

```bash
docker compose run --rm pipeline python scripts/pipeline.py --orders 100000 --report-dir reports/run-restored --docs
```

To browse dbt lineage after a successful run with documentation generated:

```bash
docker compose run --rm -p 127.0.0.1:8080:8080 pipeline dbt docs serve --profiles-dir . --host 0.0.0.0 --port 8080
```

Open http://localhost:8080. Stop the database with `docker compose down`. Use `-v` only if you want to delete its data.

## Local PostgreSQL (without Docker)

Start PostgreSQL 16 and create an empty database with a user allowed to create schemas. Use Python 3.12.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Adjust .env to match your local database.
set -a
source .env
set +a
python scripts/pipeline.py --orders 100000 --report-dir reports/run-local --docs
```

The dbt profile reads the database connection from environment variables. The example credentials are for local development only.
