# Doctor & Availability Service (MS2)
# TEMPLATE: app/main.py (the FastAPI app) does not exist yet, so this image does not build or
# start until the service is written. Adjust it to the real code when it lands.
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

RUN useradd --create-home --uid 10001 app
USER app

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
