# Base image. The defaults are the public image; a build can use another registry for it
# (--build-arg DOCKERHUB_REGISTRY=...) or another tag (--build-arg BASE_IMAGE_TAG=...).
ARG DOCKERHUB_REGISTRY=docker.io
ARG BASE_IMAGE_TAG=3.13-slim-trixie
FROM ${DOCKERHUB_REGISTRY}/library/python:${BASE_IMAGE_TAG}

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV APP_HOME=/app
ENV PYTHONPATH=/app

# Set the working directory
WORKDIR $APP_HOME

RUN apt-get update && apt-get install -y --no-install-recommends curl \
	&& apt-get upgrade -y \
	&& rm -rf /var/lib/apt/lists/*

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN python -c "import duckdb; c=duckdb.connect(); \
c.execute('INSTALL httpfs'); c.execute('INSTALL aws')"

# Copy the FastAPI application
COPY . .

# Generate OpenAPI spec at build-time
RUN python scripts/generate_openapi.py || true

# Expose the port
EXPOSE 8000

# Run the app with Gunicorn
CMD ["gunicorn", "-k", "uvicorn.workers.UvicornWorker", "--bind", "0.0.0.0:8000", "app.main:app"]
