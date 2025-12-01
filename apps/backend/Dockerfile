FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app

# Default to running with uvicorn; for HTTPS mount certs and add --ssl-keyfile/--ssl-certfile
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
