FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y \
    git \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY local/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY local/src /app/local/src
COPY local/config /app/config
COPY shared /app/shared

ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

EXPOSE 8080

CMD ["python", "-m", "local.src.main"]
