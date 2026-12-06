FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
COPY sql ./sql

RUN pip install --no-cache-dir .

RUN mkdir -p /app/data /app/reports

EXPOSE 8000

CMD ["indodata", "serve", "--host", "0.0.0.0", "--port", "8000"]
