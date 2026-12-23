FROM python:3.12-slim

# LibreOffice: sistemde doldurulan resmi formu (docx) PDF'e çevirir (app.formlar.sablon).
# fonts-liberation2: formdaki yazı tipinin (Arial) ölçüleriyle aynı yazı tipi.
RUN apt-get update && apt-get install -y --no-install-recommends \
        libreoffice-writer-nogui fonts-liberation2 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
