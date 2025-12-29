from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from dotenv import load_dotenv
import os
from model.models import Base

# 加载环境变量
load_dotenv()

# 异步引擎（aiomysql 驱动）
ASYNC_DATABASE_URL = os.getenv("ASYNC_DATABASE_URL")
async_engine = create_async_engine(
    ASYNC_DATABASE_URL,
    echo=False,  # 打印 SQL 语句（调试用）
    pool_size=30,  # 增加基础连接池大小
    max_overflow=50,  # 增加最大溢出连接数
    pool_pre_ping=True,  # 连接前ping，确保连接有效
    pool_recycle=3600,  # 1小时后回收连接，避免长时间连接失效
    pool_timeout=30,  # 获取连接的超时时间
    connect_args={"connect_timeout": 10}  # 连接超时时间
)

# 异步会话工厂
AsyncSessionLocal = sessionmaker(
    async_engine,
    class_=AsyncSession,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False  # 提交后不失效
)

# 异步初始化数据库（创建表）
async def init_async_db():
    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)  # 同步创建表（兼容现有模型）

# 异步获取数据库会话（用于FastAPI依赖注入）
async def get_async_db() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()  # 自动提交
        except Exception as e:
            await session.rollback()  # 异常回滚
            raise e
        finally:
            await session.close()  # 关闭会话

# 直接获取数据库会话（用于内部函数调用）
async def get_db_session() -> AsyncSession:
    """直接获取数据库会话，需要手动管理生命周期"""
    return AsyncSessionLocal()