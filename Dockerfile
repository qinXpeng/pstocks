FROM python:3.11-slim

WORKDIR /app

# Install system deps for py_mini_racer
RUN apt-get update && apt-get install -y --no-install-recommends \
    libv8-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY ths.js .
COPY app.py .
COPY static/ static/

EXPOSE 5000

CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "--timeout", "60", "app:app"]
