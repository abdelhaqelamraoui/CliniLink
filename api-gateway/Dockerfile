# API Gateway
# TEMPLATE: the gateway's technology is not chosen and this folder has no code yet, so this
# image does not build or start. It assumes a Python/FastAPI app like the other services;
# replace it if the gateway uses something else (e.g. a configured proxy image).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

RUN useradd --create-home --uid 10001 app
USER app

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
