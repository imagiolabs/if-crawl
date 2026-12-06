FROM node:20-bookworm-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends chromium && rm -rf /var/lib/apt/lists/*
ENV PLAYWRIGHT_BROWSERS_PATH=/usr/bin
COPY package.json ./
RUN npm install --omit=dev
COPY main.js ./
EXPOSE 8080
CMD ["node", "main.js"]
