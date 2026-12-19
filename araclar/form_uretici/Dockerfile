# Uydurma test formlarını üreten araç. Uygulamanın kapsayıcılarından ayrıdır; LibreOffice ve
# yazı tipleri yalnızca burada kurulur.
FROM python:3.12-slim-bookworm

# fonts-liberation2: formdaki yazılar (Arial ve Times ile aynı ölçüler)
# fonts-breip: elle yazılmış görünen revizyon tarihi (EK-1_21)
RUN apt-get update && apt-get install -y --no-install-recommends \
        libreoffice-writer-nogui poppler-utils fonts-liberation2 fonts-breip \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /arac
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY *.py ./
ENTRYPOINT ["python", "uret.py"]
