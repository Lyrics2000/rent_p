#!/bin/sh
set -e

python manage.py migrate --noinput
python manage.py collectstatic --noinput
if [ "$SEED_DEMO_DATA" = "True" ]; then
    python manage.py seed_demo
fi

exec daphne config.asgi:application --port 8000 --bind 0.0.0.0
