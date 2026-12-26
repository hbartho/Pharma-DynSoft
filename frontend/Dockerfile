FROM node:20-alpine AS build

WORKDIR /app/frontend
ENV NODE_OPTIONS=--max-old-space-size=4096 \
    GENERATE_SOURCEMAP=false \
    CI=false

COPY package.json yarn.lock ./
RUN yarn install --network-timeout 600000

COPY . .
ARG REACT_APP_BACKEND_URL=""
ENV REACT_APP_BACKEND_URL=$REACT_APP_BACKEND_URL
RUN yarn build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY nginx-app.inc /etc/nginx/dynpharma/app.inc
COPY nginx-https.sh /docker-entrypoint.d/50-https.sh
RUN sed -i 's/\r$//' /docker-entrypoint.d/50-https.sh && chmod +x /docker-entrypoint.d/50-https.sh
COPY --from=build /app/frontend/build /usr/share/nginx/html
ARG APP_BUILD=dev
RUN printf '%s' "$APP_BUILD" > /usr/share/nginx/html/version.txt
EXPOSE 80 443
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD wget -qO- http://localhost/ >/dev/null || exit 1
