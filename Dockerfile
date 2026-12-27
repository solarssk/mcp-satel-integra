FROM python:3.14-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && mkdir /data && chown 10001:10001 /data
COPY panel.py server.py ./
USER 10001:10001
ENV SATEL_DB=/data/profiles.sqlite PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python","server.py"]
