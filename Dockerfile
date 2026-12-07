FROM python:3.12-slim

# 时区设为北京时间。SQLite 的 datetime('now','localtime') 依赖系统时区，
# 容器默认是 UTC，不改的话录进去的数据时间会比北京时间晚 8 小时。
# slim 镜像不含 tzdata，先装；装完顺手清缓存，避免镜像变大。
ENV TZ=Asia/Shanghai
RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata \
    && ln -snf /usr/share/zoneinfo/$TZ /etc/localtime \
    && echo $TZ > /etc/timezone \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 先装依赖，利用 Docker 层缓存。用腾讯云内网镜像源，国内构建快很多
COPY requirements.txt .
RUN pip config set global.index-url http://mirrors.cloud.tencent.com/pypi/simple \
    && pip config set global.trusted-host mirrors.cloud.tencent.com \
    && pip install --no-cache-dir -r requirements.txt

COPY . .

# 数据目录（容器内可写；重启会重置，届时自动灌演示数据）
ENV DB_PATH=/app/data/platform.db
RUN mkdir -p /app/data

# 腾讯云 CloudBase 云托管默认要求监听 80 端口
EXPOSE 80

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "80"]
