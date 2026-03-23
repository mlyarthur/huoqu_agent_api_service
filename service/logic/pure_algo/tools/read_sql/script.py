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
                logger.warning(f"查询超时，已重试 {max_retries} 次")
                raise

        except Exception as e:
            if attempt < max_retries:
                logger.warning(f"查询失败：{str(e)}，正在进行第 {attempt} 次重试")
                await asyncio.sleep(attempt * 0.5)
            else:
                logger.warning(f"查询失败：{str(e)}，已重试 {max_retries} 次")
                raise

    raise RuntimeError("safe_query: 超出最大重试次数")  # 理论上不会执行到这里


async def read_sql_script(sql_code):
    load_dotenv()
    # 数据库连接信息
    db_config = {
        'host': os.getenv("DB_HOST"),
        'port': int(os.getenv("DB_PORT")),
        'user': os.getenv("DB_USER_READ_PRODUCT_ONLY"),
        'password': os.getenv("DB_PASSWORD_READ_PRODUCT_ONLY"),  # 请替换为实际密码
        'database': os.getenv("DB_DATABASE"),
        'charset': os.getenv("DB_CHARSET")
    }
    # 首先确认sql语句只指向wzb_product表格，否则返回报错，告知其超出查看权限
    print("在这里写")


    try:
        # 建立数据库连接
        connection = pymysql.connect(**db_config)
        # 使用pandas读取数据
        result_data = await safe_query(pd.read_sql, sql_code, connection)
        # 确认id被返回了

        # 进行初步截断

        # 根据id补全商品信息
        print("在这里写")
        # 除去非业务员区域的商品
        print("在这里写")
        # 除去不予展示的商品
        print("在这里写")
        # 对剩下的商品执行排序
        print("在这里写")
        # 进行二次截断

    except Exception as e:
        error_msg = str(e)
        logger.error(f"read_sql_script 执行失败：{error_msg}")
        return error_msg
    finally:
        # 确保关闭数据库连接
        if 'connection' in locals() and connection.open:
            connection.close()

    return result_data








def main():
    result_list = asyncio.run(read_sql_script("SELECT id, name, intro FROM wzb_product"))
    print(result_list)

    result_list = asyncio.run(read_sql_script('''SELECT 
    id,
    name
FROM wzb_product
WHERE category_id = 568
  AND name LIKE '%可口可乐%'
ORDER BY 
    CASE 
        WHEN name = '可口可乐' THEN 1
        WHEN name LIKE '可口可乐%' THEN 2
        WHEN name LIKE '%可口可乐%' THEN 3
        ELSE 4
    END,
    id
LIMIT 10;'''))
    print(result_list)

    # 测试报错情况：查询一张不存在的表
    result_list = asyncio.run(read_sql_script("SELECT * FROM non_existent_table_xyz"))
    print(result_list)  # 预期输出报错字符串，而非表格

if __name__ == "__main__":
    main()