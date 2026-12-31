FROM python:3.14-alpine@sha256:9d944bbbe74e157fd2489f44c5217fdf29c5edde90a11f1a99626570ae0ce193
WORKDIR /app
COPY requirements.txt .
# Installation tooling is unnecessary in the read-only runtime.
RUN apk upgrade --no-cache \
    && apk add --no-cache 'sqlite-libs>=3.54.1-r2' \
    && python -m pip install --only-binary=:all: --no-cache-dir -r requirements.txt \
    && python -m pip check \
    && python -m pip uninstall -y pip \
    && rm -rf /usr/local/lib/python3.14/ensurepip \
    && mkdir /data && chown 10001:10001 /data
COPY accounts.py panel.py server.py catalog.py meanings.py reports.py insights.py ./
USER 10001:10001
ENV SATEL_DB=/data/profiles.sqlite PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python","server.py"]
