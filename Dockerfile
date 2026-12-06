FROM python:3.12-slim

WORKDIR /app

# 先装依赖，利用 Docker 层缓存
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# 数据目录（容器内可写；重启会重置，届时自动灌演示数据）
ENV DB_PATH=/app/data/platform.db
RUN mkdir -p /app/data

# 腾讯云 CloudBase 云托管默认要求监听 80 端口
EXPOSE 80

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "80"]
