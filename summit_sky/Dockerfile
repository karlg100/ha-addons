# Debian slim Python, pinned by digest so an image only changes when the
# update workflow moves it (and the tests pass). fonts-inter supplies the
# Inter Bold the chart's lettering uses.
FROM python:3.13-slim@sha256:608ead88b4be5e5f73e861b3fc7cc07076c9565a907051140a252e4d7be36534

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
