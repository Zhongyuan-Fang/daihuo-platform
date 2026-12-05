FROM python:3.12-slim

WORKDIR /app

# 先装依赖，利用 Docker 层缓存：只要 requirements.txt 没变就不会重装
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY seed_demo.py .

# 数据目录挂 volume 才能持久化
ENV DB_PATH=/app/data/platform.db
RUN mkdir -p /app/data

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
