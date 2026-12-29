FROM node:22-alpine AS frontend-build
WORKDIR /web
COPY package*.json ./
RUN npm ci
COPY index.html tsconfig.json vite.config.ts ./
COPY platform/signal.json ./platform/signal.json
COPY src ./src
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY prompts ./prompts
COPY schemas ./schemas
COPY platform ./platform
COPY incident-bundles ./incident-bundles
COPY --from=frontend-build /web/dist ./static
ENV PYTHONPATH=/app DATABASE_URL=sqlite:////app/traceroot.db
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
