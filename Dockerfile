FROM node:22-slim AS web
WORKDIR /demo
COPY package*.json ./
RUN npm ci --no-audit --no-fund
COPY ui/ ui/
RUN npm run build

FROM python:3.12-slim AS base
WORKDIR /demo
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

FROM base
COPY *.py *.sql ./
COPY --from=web /demo/static ./static
COPY ui/index.html ./static/
USER 10001
CMD ["uvicorn","app:app","--host","0.0.0.0","--port","8000"]
