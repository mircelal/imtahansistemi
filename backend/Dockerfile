FROM python:3.11-slim

WORKDIR /app

ENV DEJAVU_FONT_DIR=/usr/share/fonts/truetype/dejavu
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    gcc \
    fonts-dejavu-core \
    fonts-noto-core \
    fonts-noto-extra \
    pandoc \
    tesseract-ocr \
    tesseract-ocr-aze \
    tesseract-ocr-rus \
    tesseract-ocr-eng \
    # Playwright Chromium deps
    libnss3 \
    libnspr4 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libdbus-1-3 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libasound2 \
    libpango-1.0-0 \
    libcairo2 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && playwright install chromium

COPY . .

# Windows CRLF → konteynerdə "no such file or directory" (shebang \r)
RUN sed -i 's/\r$//' /app/docker-entrypoint.sh /app/scripts/celery_entrypoint.sh \
    && chmod +x /app/docker-entrypoint.sh /app/scripts/celery_entrypoint.sh

ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
