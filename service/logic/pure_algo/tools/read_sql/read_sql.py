import pandas as pd
import pymysql
import asyncio
from utils.logger import logger
from typing import Callable, Any, Optional
from dotenv import load_dotenv
import os

async def safe_query(
    coro_func: Callable,  # 接收函数
    *args,
    timeout: int = 3,
    max_retries: int = 5,
    **kwargs
) -> Any:
    """
    安全执行异步查询，支持重试
    
    Args:
        coro_func: 异步函数
        *args: 函数参数
        timeout: 单次请求超时时间
        max_retries: 最大重试次数
        **kwargs: 函数关键字参数
    
    Returns:
        函数执行结果，失败返回[]
    """
    for attempt in range(1, max_retries + 1):
        try:
            # 每次重试都重新调用函数创建新的 coroutine
            coro = coro_func(*args, **kwargs)
            if not asyncio.iscoroutine(coro):
                # 如果函数返回的不是 coroutine，直接返回结果
                return coro
            return await asyncio.wait_for(coro, timeout=timeout)
            
        except asyncio.TimeoutError:
            if attempt < max_retries:
                logger.warning(f"查询超时，正在进行第 {attempt} 次重试（共 {max_retries} 次）")
                await asyncio.sleep(attempt * 0.5)
            else:
                logger.warning(f"查询超时，已重试 {max_retries} 次，返回空列表")
                return []
                
        except Exception as e:
            if attempt < max_retries:
                logger.warning(f"查询失败：{str(e)}，正在进行第 {attempt} 次重试")
                await asyncio.sleep(attempt * 0.5)
            else:
                logger.warning(f"查询失败：{str(e)}，已重试 {max_retries} 次，返回空列表")
                return []
    
    return []  # 理论上不会执行到这里


async def read_sql(sql_code):
    load_dotenv()
    # 数据库连接信息
    db_config = {
        'host': os.getenv("DB_HOST"),
        'port': int(os.getenv("DB_PORT")),
        'user': os.getenv("DB_USER"),
        'password': os.getenv("DB_PASSWORD"),  # 请替换为实际密码
        'database': os.getenv("DB_DATABASE"),
        'charset': os.getenv("DB_CHARSET")
    }
    
    try:
        # 建立数据库连接
        connection = pymysql.connect(**db_config)
        
        # 执行SQL查询
        query = "SELECT id, name, intro FROM wzb_product"

        # 使用pandas读取数据
        result_data = await safe_query(pd.read_sql,query, connection)

    finally:
        # 确保关闭数据库连接
        if 'connection' in locals() and connection.open:
            connection.close()
    
    return result_data



def main():
    result_list = asyncio.run(read_sql("SELECT id, name, price, gui_ge, gui_ge_unit, stock, minimum_order FROM wzb_product WHERE category_id = 568 AND audit_status IN (0, 2) AND is_del = 0 AND is_recycle = 0 AND is_show = 1 AND stock >= minimum_order LIMIT 20;"))
    print(result_list)

if __name__ == "__main__":
    main()