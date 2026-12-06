# syntax=docker/dockerfile:1
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# The Nginx front door: serves the SPA and proxies /api to the backend.
# Its config is mounted from deploy/nginx/ by docker-compose.yml.
FROM nginx:stable-alpine
COPY --from=build /app/dist /usr/share/nginx/html
