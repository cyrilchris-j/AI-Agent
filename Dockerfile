FROM node:22-alpine AS frontend-build
WORKDIR /web
COPY package*.json ./
RUN npm install
COPY index.html tsconfig.json vite.config.ts ./
COPY src ./src
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/requirements-watsonx.txt ./requirements-watsonx.txt
ARG INSTALL_WATSONX=false
RUN if [ "$INSTALL_WATSONX" = "true" ]; then pip install --no-cache-dir -r requirements-watsonx.txt; fi
COPY backend/app ./app
COPY schemas ./schemas
COPY incident-bundles ./incident-bundles
COPY --from=frontend-build /web/dist ./static
ENV PYTHONPATH=/app DATABASE_URL=sqlite:////app/traceroot.db
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
