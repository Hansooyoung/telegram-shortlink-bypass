FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    BYPASS_HOST=0.0.0.0 \
    PORT=8787

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src

RUN pip install --no-cache-dir .

EXPOSE 8787

CMD ["sh", "-c", "uvicorn bypasslink.server:app --host 0.0.0.0 --port ${PORT:-8787}"]
