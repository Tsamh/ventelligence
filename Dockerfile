FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY sources ./sources
COPY ventelligence ./ventelligence
COPY warehouse ./warehouse

RUN useradd --create-home --uid 1000 etl && mkdir -p /data && chown -R etl:etl /app /data
USER etl

CMD ["python", "-m", "ventelligence.flows"]
