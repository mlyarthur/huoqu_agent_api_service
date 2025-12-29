import asyncio

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import text
from dotenv import load_dotenv
import os
from typing import Dict, Optional
from model.models import Base
from datetime import datetime

from utils.logger import logger

# 加载环境变量
load_dotenv()

# 基础配置：无数据库名的URL（从.env读取）
BASE_ASYNC_DATABASE_URL = os.getenv("ASYNC_DATABASE_URL")

# 缓存：key=数据库名，value=(async_engine, AsyncSessionLocal) ## 避免重复创建Engine，节省资源
_engine_session_cache: Dict[str, tuple] = {}

# 通用的Engine配置（复用连接池参数）
ENGINE_CONFIG = {
    "echo": False,
    "pool_size": 30,
    "max_overflow": 50,
    "pool_pre_ping": True,
    "pool_recycle": 3600,
    "pool_timeout": 30,
    "connect_args": {"connect_timeout": 10}
}


def get_db_session_local(db_name: str) -> sessionmaker:
    """
    根据数据库名，获取对应的AsyncSessionLocal（会话工厂）
    :param db_name: 目标数据库名
    :return: 对应数据库的AsyncSessionLocal
    """
    # 缓存命中则直接返回
    if db_name in _engine_session_cache:
        logger.info(f"🟢 缓存命中：{db_name}")
        return _engine_session_cache[db_name][1]



    # 未命中时打日志
    logger.error(f"🔴 缓存未命中：{db_name}，创建新Engine")
    # 未命中则创建：拼接带数据库名的URL
    from sqlalchemy.engine import make_url
    url = make_url(BASE_ASYNC_DATABASE_URL)
    new_url = url.set(database=db_name)  # 动态设置数据库名

    # 创建该数据库的Engine
    async_engine = create_async_engine(new_url, **ENGINE_CONFIG)

    # 创建该数据库的会话工厂
    AsyncSessionLocal = sessionmaker(
        async_engine,
        class_=AsyncSession,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False
    )

    # 存入缓存
    _engine_session_cache[db_name] = (async_engine, AsyncSessionLocal)

    return AsyncSessionLocal


# （可选）保留默认数据库的SessionLocal，兼容旧代码
DEFAULT_DB_NAME = os.getenv("DEFAULT_DB_NAME", "wzb_algo_db")
AsyncSessionLocal = get_db_session_local(DEFAULT_DB_NAME)


###################################################################
from fastapi import Query, Depends

# 异步获取指定数据库的会话（FastAPI依赖注入用,Depends引入）
async def get_async_db(db_name: str = Query(DEFAULT_DB_NAME, description="目标数据库名")) -> AsyncSession:
    AsyncSessionLocal = get_db_session_local(db_name)
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception as e:
            await session.rollback()
            raise e
        finally:
            await session.close()

######################################################################
# 直接获取指定数据库的会话（内部函数调用用）
async def get_db_session(db_name: str = DEFAULT_DB_NAME) -> AsyncSession:
    AsyncSessionLocal = get_db_session_local(db_name)
    return AsyncSessionLocal()



# 释放指定数据库的引擎和连接池
async def dispose_db_engine(db_name: str):
    """释放指定数据库的引擎和连接池"""
    if db_name not in _engine_session_cache:
        return {"error": "数据库未初始化"}
    engine, _ = _engine_session_cache.pop(db_name)
    await engine.dispose()  # 关闭引擎，释放所有连接
    logger.info(f"数据库 {db_name} 引擎已释放")



#
async def get_product_sale_data_orm(db_name: str = DEFAULT_DB_NAME):
    # 1. 方式1：用上下文管理器（推荐，自动关闭）
    AsyncSessionLocal = get_db_session_local(db_name)
    async with AsyncSessionLocal() as db:
        try:
            # 第一步：切换到目标数据库（MySQL语法）
            await db.execute(text(f"USE wzb_algo_db;"))
            raw_sql = text("""
                SELECT product_id, SUM(pay_num) AS total_quantity, SUM(pay_price) AS total_amount
                FROM eb_order_detail
                GROUP BY product_id;
            """)
            result = await db.execute(raw_sql)
            return [dict(row) for row in result.mappings()]
        except Exception as e:
            print(f"查询失败: {str(e)}")
            return []



if __name__ == '__main__':
    async def main():
        # 3、获取某一业务员的订单记录 todo 可优化点添加每一个的订单的统计数量
        gmv_list = await get_product_sale_data_orm("test_")
        logger.info(gmv_list)
        gmv_list = await get_product_sale_data_orm("wzb_algo_db")
        logger.info(gmv_list)
        logger.info(await dispose_db_engine("wzb_algo_db"))



    asyncio.run(main())










# # 接口使用示例 get_async_db的使用示例
# @app.get("/product-sale/{day_num}")
# async def get_product_sale(
#     day_num: int,
#     db: AsyncSession = Depends(get_async_db)  # 自动接收查询参数db_name
# ):
#     # db已自动绑定指定的数据库
#     sale_data = await get_product_sale_data_orm(day_num, db_name=db.bind.url.database)
#     return {"data": sale_data}