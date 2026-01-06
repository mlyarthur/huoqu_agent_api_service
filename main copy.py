import uvicorn
import sys
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from service import urls
from utils.logger import RequestLogMiddleware, async_log_dispatcher

# Windows系统下使用ProactorEventLoop避免select()限制
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
@asynccontextmanager
async def lifespan(app: FastAPI):
    await async_log_dispatcher.start()
    try:
        yield
    finally:
        await async_log_dispatcher.stop()


# 创建FastAPI应用实例，并配置文档
app = FastAPI(
    title="Service Interface API",
    description="服务接口API文档",
    version="1.0.0",
    docs_url="/docs",  # 指定Swagger UI文档的URL路径
    redoc_url="/redoc",  # 指定ReDoc文档的URL路径
    lifespan=lifespan,
)

# 注册请求日志中间件
app.add_middleware(RequestLogMiddleware)

# 2. 注册路由
app.include_router(urls.router)

if __name__ == '__main__':
    # Windows系统下减少workers数量，避免select()文件描述符限制
    # 每个worker会创建多个连接，4个workers可能超过限制
    workers = 1 if sys.platform == 'win32' else 4
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=12345,
        workers=workers,  # Windows下使用单进程，Linux下使用多进程
        # loop="uvloop",  # Windows不支持uvloop，使用默认事件循环
        reload=False,  # 生产模式关闭热重载
        limit_concurrency=1000,  # 限制并发连接数
        timeout_keep_alive=30  # 保持连接超时时间
     )















# class StandardResponse(BaseModel):
#     code: int
#     data: Dict[str, Any] = {}
#     message: str
#
# @app.get("/")
# async def root():
#     return {"message": "Hello World"}
#
# @app.get("/hello/{name}")
# async def say_hello(name: str):
#     return {"message": f"Hello {name}"}
#
# @app.get("/api/info", response_model=StandardResponse)
# async def get_info():
#     return StandardResponse(
#         code=200,
#         data={"version": "1.0", "name": "test-api", "status": "running"},
#         message="操作成功"
#     )
#
#
