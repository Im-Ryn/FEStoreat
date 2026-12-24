FROM python:3.11.9-slim

# xgboost butuh OpenMP (libgomp1), image slim tidak menyertakannya
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Instal paket dulu sebelum menyalin kode, supaya layer ini tetap di-cache
COPY requirements-serve.txt .
RUN pip install --no-cache-dir -r requirements-serve.txt

# Kode harus berada di /app/ml/... karena inference.py meng-import "ml.src.preprocess"
COPY src ./ml/src
COPY data/labels.json ./ml/data/labels.json

EXPOSE 8000
CMD ["uvicorn", "ml.src.inference:app", "--host", "0.0.0.0", "--port", "8000"]