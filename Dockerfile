# Playwright base includes Chromium and system deps for headless scraping.
FROM mcr.microsoft.com/playwright/python:v1.44.0-jammy

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY main.py .
COPY sources/ sources/
COPY utils/ utils/

RUN mkdir -p data/raw data/output logs screenshots

# Default: fast sources without login (override CMD for full run).
ENTRYPOINT ["python", "main.py"]
CMD ["--sources", "techmap", "spynation", "tech_parks", "--no-fuzzy"]
