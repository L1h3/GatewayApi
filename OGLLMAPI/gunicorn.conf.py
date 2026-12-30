import multiprocessing
import os

bind = "0.0.0.0:8000"
workers = int(os.getenv("WEB_CONCURRENCY", min(multiprocessing.cpu_count() * 2 + 1, 4)))
worker_class = "uvicorn.workers.UvicornWorker"
timeout = 300
graceful_timeout = 120  # LLM 请求可能较长，需要足够的优雅关闭时间
keepalive = 5
accesslog = os.getenv("GUNICORN_ACCESS_LOG", "-")
errorlog = os.getenv("GUNICORN_ERROR_LOG", "-")
loglevel = "info"
preload_app = False  # async app should not be preloaded

# Worker 轮转：防止长时间运行导致内存泄漏
max_requests = 2000
max_requests_jitter = 200
