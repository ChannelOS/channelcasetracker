FROM python:3.11-slim

WORKDIR /app

# Install deps first (layer cache)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# App code
COPY app.py ./
COPY templates ./templates
COPY static ./static

# Persist DB + uploads
RUN mkdir -p /data /app/uploads
ENV CCT_DB_PATH=/data/cct.db \
    CCT_UPLOAD_DIR=/data/uploads \
    PORT=5000 \
    PYTHONUNBUFFERED=1

EXPOSE 5000

# 2 workers is plenty for a ~300-agent lookup tool
CMD ["gunicorn", "-w", "2", "-b", "0.0.0.0:5000", "--timeout", "60", "app:app"]
