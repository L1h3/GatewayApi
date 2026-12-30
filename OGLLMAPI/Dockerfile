FROM node:20-bookworm-slim AS frontend
WORKDIR /opt/ogllmapi/web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ .
COPY docs/legal /opt/ogllmapi/docs/legal
RUN npm run build

# Stage 2: Python backend
FROM python:3.12-slim
WORKDIR /app

# 创建非 root 用户
RUN groupadd -r appuser && useradd -r -g appuser -d /app -s /sbin/nologin appuser

# 使用国内镜像加速
RUN sed -i 's|deb.debian.org|mirrors.aliyun.com|g' /etc/apt/sources.list.d/debian.sources

COPY requirements.txt .
RUN apt-get update && apt-get install -y --no-install-recommends gcc libffi-dev && \
    pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt && \
    apt-get purge -y gcc libffi-dev && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*

COPY . .
COPY gunicorn.conf.py .
COPY --from=frontend /opt/ogllmapi/web/dist /app/web/dist

# 设置文件权限
RUN chown -R appuser:appuser /app

# 切换到非 root 用户
USER appuser

EXPOSE 8000

# 健康检查
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/livez')" || exit 1

CMD ["gunicorn", "app.main:app", "-c", "gunicorn.conf.py"]
