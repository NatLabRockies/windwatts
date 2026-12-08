# Registry for the Node build image, and the nginx image the "split-nginx" target is built on. The defaults
# are the public images, so a plain `docker build .` needs nothing else. A build can point these at other
# registries/images (--build-arg DOCKERHUB_REGISTRY=... NGINX_REPO=... BASE_IMAGE_TAG=...).
ARG DOCKERHUB_REGISTRY=docker.io
ARG NGINX_REPO=wodby/nginx
ARG BASE_IMAGE_TAG=1.30

# Use the base image from NodeJS
FROM node:22-bookworm AS certificates

# Update and upgrade packages then install NREL root certs
RUN apt-get update && apt-get upgrade -y && \
    curl -fsSLk -o /usr/local/share/ca-certificates/nrel_root.crt https://raw.github.nlr.gov/TADA/nrel-certs/v20251216/certs/nrel_root.pem && \
    curl -fsSLk -o /usr/local/share/ca-certificates/nrel_xca1.crt https://raw.github.nlr.gov/TADA/nrel-certs/v20251216/certs/nrel_xca1.pem && \
    update-ca-certificates

FROM ${DOCKERHUB_REGISTRY}/library/node:22-alpine AS build

RUN apk update && apk upgrade

# Copy the installed SSL certs into this image
COPY --from=certificates /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/ca-certificates.crt
COPY --from=certificates /usr/share/ca-certificates /usr/share/ca-certificates
COPY --from=certificates /usr/local/share/ca-certificates /usr/local/share/ca-certificates

ARG VITE_API_BASE_URL
ARG VITE_MAP_API_KEY
ARG VITE_MAP_ID

ENV NODE_EXTRA_CA_CERTS=/etc/ssl/certs/ca-certificates.crt \
  VITE_API_BASE_URL=${VITE_API_BASE_URL} \
  VITE_MAP_API_KEY=${VITE_MAP_API_KEY} \
  VITE_MAP_ID=${VITE_MAP_ID}

WORKDIR /app

COPY package.json package-lock.json ./

RUN npm ci --ignore-scripts

COPY . .

RUN npm run build

# Target "split-nginx": the wodby-layout nginx image (NGINX_REPO:BASE_IMAGE_TAG). Its vhost comes from the
# html preset (SPA fallback to index.html); response headers are set with NGINX_* environment variables
# at deploy time instead of nginx.conf.
FROM ${NGINX_REPO}:${BASE_IMAGE_TAG} AS split-nginx

ENV NGINX_VHOST_PRESET="html" \
    NGINX_SERVER_ROOT="/var/www/html/web"

USER root
COPY --from=build --chown=wodby:wodby /app/dist /var/www/html/web
USER wodby

# Default target (must stay last): stock nginx with the repository's nginx.conf.
FROM nginx:alpine

RUN apk update && apk upgrade && apk add --no-cache ca-certificates

COPY --from=build /app/dist /usr/share/nginx/html

COPY nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
