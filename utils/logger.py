import asyncio
import logging
import os
import sys
from datetime import datetime
from logging.handlers import RotatingFileHandler
from typing import Optional, Tuple, Dict, Any

# 导入FastAPI中间件相关组件
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

# ==================== 基础配置（可按需调整） ====================
LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
os.makedirs(LOG_DIR, exist_ok=True)

LOG_FILE = f"app_{datetime.now().strftime('%Y%m%d')}.log"
LOG_FILE_PATH = os.path.join(LOG_DIR, LOG_FILE)

# 日志格式：新增 [IP:xxx] 字段，记录客户端IP
LOG_FORMAT = "%(asctime)s - %(levelname)s - [IP:%(client_ip)s] - %(module)s:%(lineno)d - %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# 日志轮转配置
MAX_FILE_SIZE = 50 * 1024 * 1024  # 单个文件最大50MB
BACKUP_COUNT = 5  # 保留5个备份
LOG_LEVEL = logging.INFO

# 敏感信息过滤（避免泄露Authorization、Cookie等）
SENSITIVE_HEADERS = ["authorization", "cookie", "set-cookie", "token"]

# ==================== 自定义日志适配器（注入客户端IP） ====================
class RequestLogAdapter(logging.LoggerAdapter):
    """自动给日志注入客户端IP，无需手动传递"""
    def process(self, msg, kwargs):
        # 允许 logger.info(..., extra={"client_ip": "1.2.3.4"}) 覆盖默认IP
        extra = kwargs.get("extra") or {}
        client_ip = extra.get("client_ip") or self.extra.get("client_ip", "unknown")
        merged_extra = {**self.extra, **extra, "client_ip": client_ip}
        kwargs["extra"] = merged_extra
        return msg, kwargs

# ==================== 初始化日志器 ====================
def get_logger(name: str = "fastapi_app") -> RequestLogAdapter:
    logger = logging.getLogger(name)
    logger.setLevel(LOG_LEVEL)
    logger.propagate = False

    if logger.handlers:
        return RequestLogAdapter(logger, extra={})

    # 1. 控制台处理器
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(logging.Formatter(LOG_FORMAT, DATE_FORMAT))
    logger.addHandler(console_handler)

    # 2. 轮转文件处理器
    file_handler = RotatingFileHandler(
        filename=LOG_FILE_PATH,
        maxBytes=MAX_FILE_SIZE,
        backupCount=BACKUP_COUNT,
        encoding="utf-8",
        delay=False
    )
    file_handler.setFormatter(logging.Formatter(LOG_FORMAT, DATE_FORMAT))
    logger.addHandler(file_handler)

    # 返回带IP上下文的日志适配器
    return RequestLogAdapter(logger, extra={})

# ==================== 全局日志实例 ====================
logger = get_logger()

class AsyncLogDispatcher:
    """将日志写入后台线程，避免阻塞事件循环。"""

    def __init__(self, target_logger: logging.LoggerAdapter, queue_size: int = 2048):
        self.logger = target_logger
        self.queue: asyncio.Queue[Optional[Tuple[int, str, Dict[str, Any]]]] = asyncio.Queue(maxsize=queue_size)
        self._worker_task: Optional[asyncio.Task] = None

    async def start(self):
        if self._worker_task and not self._worker_task.done():
            return
        self._worker_task = asyncio.create_task(self._worker())

    async def stop(self):
        if not self._worker_task:
            return
        await self.queue.put(None)
        await self._worker_task
        self._worker_task = None

    async def _worker(self):
        while True:
            item = await self.queue.get()
            if item is None:
                self.queue.task_done()
                break
            level, msg, kwargs = item
            try:
                await asyncio.to_thread(self.logger.log, level, msg, **kwargs)
            except Exception:
                # 这里不能再次调用 dispatcher，否则递归；直接输出到 stderr
                logging.exception("异步日志写入失败")
            finally:
                self.queue.task_done()

    def log(self, level: int, msg: str, **kwargs):
        try:
            self.queue.put_nowait((level, msg, kwargs))
        except asyncio.QueueFull:
            # 队列满时退化为同步日志，避免信息丢失
            self.logger.log(level, msg, **kwargs)


async_log_dispatcher = AsyncLogDispatcher(logger)


def log_request(level: int, msg: str, **kwargs):
    async_log_dispatcher.log(level, msg, **kwargs)


class RequestLogMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        client_ip = request.headers.get("X-Real-IP")
        if not client_ip:
            x_forwarded_for = request.headers.get("X-Forwarded-For")
            client_ip = x_forwarded_for.split(",")[0].strip() if x_forwarded_for else None
        if not client_ip:
            client_ip = request.client.host if (request.client and request.client.host) else "unknown"

        method = request.method
        url = str(request.url)
        filtered_headers = {
            k: v if k.lower() not in SENSITIVE_HEADERS else "***"
            for k, v in request.headers.items()
        }

        log_request(
            logging.INFO,
            f"REQUEST RECEIVED - Method:{method} - URL:{url} - Headers:{filtered_headers}",
            extra={"client_ip": client_ip}
        )

        try:
            response = await call_next(request)
            log_request(
                logging.INFO,
                f"RESPONSE SENT - Status:{response.status_code}",
                extra={"client_ip": client_ip}
            )
            return response
        except Exception as e:
            log_request(
                logging.ERROR,
                f"REQUEST FAILED - Method:{method} - URL:{url} - Error:{str(e)}",
                extra={"client_ip": client_ip},
                exc_info=True
            )
            raise