FROM node:24-slim AS web
WORKDIR /build
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM python:3.12-slim
WORKDIR /opt/evidencelens
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils antiword && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml ./
COPY src/ ./src/
RUN pip install --no-cache-dir .
COPY --from=web /build/out ./web/out
ENV EVIDENCELENS_LISTEN=0.0.0.0
ENTRYPOINT ["evidencelens"]
CMD ["serve", "--results", "/output"]
