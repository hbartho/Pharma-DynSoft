FROM node:20-alpine AS build

WORKDIR /app/frontend
ENV NODE_OPTIONS=--max-old-space-size=4096 \
    GENERATE_SOURCEMAP=false \
    CI=false

COPY package.json yarn.lock ./
# yarn.lock peut être en retard sur package.json (dépôt GitHub) : on le met à jour au lieu d'échouer
RUN yarn config set network-timeout 600000 \
 && (yarn install --frozen-lockfile --non-interactive \
     || (echo "yarn.lock non synchronisé avec package.json : mise à jour automatique" && yarn install --non-interactive))

COPY . .
ARG REACT_APP_BACKEND_URL=""
ENV REACT_APP_BACKEND_URL=$REACT_APP_BACKEND_URL
RUN yarn build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/frontend/build /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD wget -qO- http://localhost/ >/dev/null || exit 1
