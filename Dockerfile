# ---- stage 1: build the Vue frontend ------------------------------------
FROM node:20-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- stage 2: run the FastAPI backend -----------------------------------
FROM python:3.12-slim AS runtime
WORKDIR /app

# Java is only needed for the optional Audiveris engine; keep it out of the slim
# image by default. Build with `--build-arg WITH_JAVA=1` to include it.
ARG WITH_JAVA=0
RUN if [ "$WITH_JAVA" = "1" ]; then \
      apt-get update && apt-get install -y --no-install-recommends default-jre-headless \
      && rm -rf /var/lib/apt/lists/*; \
    fi

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Optional OMR engines. Heavy (TensorFlow etc.); enable per deployment.
ARG WITH_OMR=0
RUN if [ "$WITH_OMR" = "1" ]; then pip install --no-cache-dir homr oemer; fi

COPY engine/ ./engine/
COPY backend/ ./backend/
COPY examples/ ./examples/
COPY --from=frontend /app/frontend/dist ./frontend/dist

ENV PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
