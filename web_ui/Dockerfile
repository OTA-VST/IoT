FROM node:20-alpine AS builder
WORKDIR /app
COPY package.json .
RUN npm install --frozen-lockfile
COPY . .
RUN npm run build

FROM nginx:alpine
COPY --from=builder /app/dist /usr/share/nginx/html
# API proxy: forward /api/* to api-server
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
