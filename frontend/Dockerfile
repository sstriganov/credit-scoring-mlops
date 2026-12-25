FROM node:22-alpine AS build
WORKDIR /app
COPY start.sh /tmp/start.sh
RUN sed -i 's/\r$//' /tmp/start.sh
COPY public/ ./
RUN node --check app.js && for file in index.html app.js style.css; do gzip -9c "$file" > "$file.gz"; done

FROM ghcr.io/nginx/nginx-unprivileged:stable-alpine
USER root
RUN apk upgrade --no-cache
COPY --from=build /app/ /srv/app/
COPY --from=build /tmp/start.sh /opt/frontend/start.sh
COPY nginx.conf /opt/frontend/nginx.conf
USER 101:101
EXPOSE 8080
ENTRYPOINT ["sh", "/opt/frontend/start.sh"]
