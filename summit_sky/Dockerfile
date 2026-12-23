# Debian slim Python, pinned by digest so an image only changes when the
# update workflow moves it (and the tests pass). fonts-inter supplies the
# Inter Bold the chart's lettering uses.
FROM python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f

RUN apt-get update \
 && apt-get install -y --no-install-recommends fonts-inter \
 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY app/ /app/
WORKDIR /app
ENV INTER_BOLD=/usr/share/fonts/opentype/inter/Inter-Bold.otf \
    PYTHONUNBUFFERED=1

# Supervisor restarts the add-on if the server stops answering.
HEALTHCHECK --interval=60s --timeout=5s --start-period=60s --retries=3 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8099/health', timeout=4)"

CMD ["python3", "/app/server.py"]
