# SPDX-License-Identifier: AGPL-3.0-or-later
# ShiftNote — Docker イメージ
#   docker build -t shiftnote .
#   docker run -d -p 8080:8080 -v shiftnote-data:/data --name shiftnote shiftnote
FROM python:3.15-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SHIFTNOTE_APP_DATA_DIR=/data \
    SHIFTNOTE_APP_TIMEZONE=Asia/Tokyo

RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt waitress

COPY . .

# root 以外のユーザーで動かす
RUN useradd --system --uid 10001 --home /app shiftnote \
    && mkdir -p /data && chown shiftnote /data
USER shiftnote
VOLUME ["/data"]
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/healthz', timeout=4).status == 200 else 1)"

CMD ["waitress-serve", "--listen=0.0.0.0:8080", "--threads=8", "wsgi:application"]
