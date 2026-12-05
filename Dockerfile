FROM python:3.12-slim

# Hugging Face Space 的容器固定以 uid 1000 运行，不建用户会在装包/写文件时 permission denied
RUN useradd -m -u 1000 user

WORKDIR /home/user/app

# 先装依赖，利用 Docker 层缓存：只要 requirements.txt 没变就不会重装
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=user . .

# 数据目录：容器内可写。HF 免费版重启会丢数据，
# 所以启动时如果库是空的，db._seed_demo_data() 会自动灌一份演示数据，页面不会是空白
ENV DB_PATH=/home/user/app/data/platform.db
RUN mkdir -p /home/user/app/data && chown -R user:user /home/user/app/data

USER user
ENV HOME=/home/user

# HF Space 要求监听 7860（由 README 里的 app_port 指定）
EXPOSE 7860

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7860"]
