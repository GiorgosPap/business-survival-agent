#!/usr/bin/env bash
# Starts the real database and loads the Chicago data if it is empty. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")/.."

# Set here, so a DATABASE_URL from the shell cannot send the load to another database.
export DATABASE_URL="postgresql://postgres:${POSTGRES_PASSWORD:-devpass}@127.0.0.1:5435/chicago"

count_businesses() {
  docker compose exec -T postgres psql -U postgres -d chicago -Atc 'select count(*) from businesses'
}

docker compose up -d --wait postgres

if [ "$(count_businesses)" = 0 ]; then
  # tracts_2010 is the last source that data.ingest pulls.
  if ! compgen -G 'data/raw/tracts_2010/*/rows.csv' >/dev/null; then
    uv run python -m data.ingest
  fi
  uv run python -m data.build
fi

echo "chicago-business-db is ready on port 5435, with $(count_businesses) businesses."
