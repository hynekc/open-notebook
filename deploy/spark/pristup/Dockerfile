# Služba „přístup“ pro Open Notebook – práva ke sdíleným sešitům
# Autor: Hynek Cihlář (Bc. Hynek Cihlář)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt
COPY pristup /app/pristup

RUN useradd --uid 10001 --create-home pristup && mkdir -p /data && chown pristup /data
USER pristup
VOLUME ["/data"]
EXPOSE 8090
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8090/pristup/zdravi', timeout=4).status == 200 else 1)"
CMD ["uvicorn", "pristup.app:vytvor_aplikaci", "--factory", "--host", "0.0.0.0", "--port", "8090", "--proxy-headers", "--log-level", "info"]
