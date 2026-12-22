# CAE / Docker 部署文件
FROM python:3.11-slim

WORKDIR /app

# 安装依赖（先复制 requirements 利用 docker 缓存）
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 复制项目代码
COPY . .

# CAE 容器内监听端口（平台会注入 $PORT）
ENV PORT=8000
EXPOSE 8000

# 启动命令：绑定 0.0.0.0 才能被平台访问
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000}"]
