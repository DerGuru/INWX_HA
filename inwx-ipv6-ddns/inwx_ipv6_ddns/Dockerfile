# For the HA add-on the base image is set by the Supervisor via BUILD_FROM,
# for the standalone build via docker-compose. python:3.12-alpine is multi-arch.
ARG BUILD_FROM=python:3.12-alpine
FROM ${BUILD_FROM}

# iproute2 provides the 'ip' command for local IPv6 detection.
RUN apk add --no-cache iproute2 || (apt-get update && apt-get install -y --no-install-recommends iproute2 && rm -rf /var/lib/apt/lists/*)

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

CMD ["python", "-m", "app.main"]
