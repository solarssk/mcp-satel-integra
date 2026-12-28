FROM python:3.14-alpine
WORKDIR /app
COPY requirements.txt .
# Installation tooling is unnecessary in the read-only runtime.
RUN apk upgrade --no-cache \
    && python -m pip install --only-binary=:all: --no-cache-dir -r requirements.txt \
    && python -m pip check \
    && python -m pip uninstall -y pip \
    && rm -rf /usr/local/lib/python3.14/ensurepip \
    && mkdir /data && chown 10001:10001 /data
COPY panel.py server.py ./
USER 10001:10001
ENV SATEL_DB=/data/profiles.sqlite PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python","server.py"]
