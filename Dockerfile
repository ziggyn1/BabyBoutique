FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --system --uid 10001 --create-home boutique && mkdir -p /app/data && chown boutique:boutique /app/data
COPY shop.py .
COPY site ./site
USER boutique
EXPOSE 8000
CMD ["uvicorn","shop:app","--host","0.0.0.0","--port","8000"]
