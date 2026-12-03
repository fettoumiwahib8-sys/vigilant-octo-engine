FROM python:3.12-slim

WORKDIR /app

# Install system dependencies for Pillow/WebP image processing
RUN apt-get update && apt-get install -y --no-install-recommends \
    libwebp-dev \
    libjpeg-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
