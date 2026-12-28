FROM python:3.12-slim
WORKDIR /srv
RUN useradd --uid 10001 --create-home app && mkdir /srv/data && chown app /srv/data
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
USER 10001
ENV DATA_DIR=/srv/data
EXPOSE 8101
HEALTHCHECK --interval=15s --timeout=3s --start-period=30s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8101/healthz')"
CMD ["uvicorn", "app.main:factory", "--factory", "--host", "0.0.0.0", "--port", "8101"]
