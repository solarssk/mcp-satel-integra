FROM python:3.14-alpine
WORKDIR /app
COPY requirements.txt .
RUN apk upgrade --no-cache && pip install --only-binary=:all: --no-cache-dir -r requirements.txt && mkdir /data && chown 10001:10001 /data
COPY panel.py server.py ./
USER 10001:10001
ENV SATEL_DB=/data/profiles.sqlite PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python","server.py"]
