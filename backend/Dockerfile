FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# GDAL, GEOS and PROJ are needed by GeoDjango, gettext turns the Swahili texts into what Django reads.
RUN apt-get update \
    && apt-get install -y --no-install-recommends gdal-bin libgeos-dev gettext \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN msgfmt --check -o locale/sw/LC_MESSAGES/django.mo locale/sw/LC_MESSAGES/django.po
# "frontend" is the ../frontend folder, passed in by docker-compose.yml
COPY --from=frontend templates /frontend/templates
COPY --from=frontend static /frontend/static

EXPOSE 8000
CMD ["sh", "entrypoint.sh"]
