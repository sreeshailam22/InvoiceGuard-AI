FROM python:3.12-slim

WORKDIR /app

# Install Tesseract OCR binary for scanned PDF/image text extraction
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY backend/tests/fixtures ./tests/fixtures
RUN mkdir -p /app/uploads /app/data

ENV AUTO_SEED_ON_EMPTY=true

EXPOSE 8000

CMD ["sh", "-c", "python -m uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
