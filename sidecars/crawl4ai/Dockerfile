FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY vendor/crawl4ai /vendor/crawl4ai
RUN pip install --no-cache-dir -r /vendor/crawl4ai/requirements.txt && python -m playwright install --with-deps chromium
COPY sidecars/crawl4ai/main.py ./main.py
ENV IFCRAWL_CRAWL4AI_VENDOR=/vendor/crawl4ai
EXPOSE 8080
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
