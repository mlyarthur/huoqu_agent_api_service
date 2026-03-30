import pandas as pd
import pymysql
import asyncio
from utils.logger import logger
from typing import Callable, Any, Optional
from dotenv import load_dotenv
import os
from service.logic.pure_algo.utils.get_product_data import get_product_data_use_ids_comprehensive_with_commision
from service.logic.config.load_config import load_config
from db.async_db_operations import get_salesman_region_orm,get_products_data_orm_region_info
from db.database_async import async_engine
from service.logic.pure_algo.utils.rerank_product import rerank_for_product
CONFIG = load_config()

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

def format_product_info_simple(df):
    """简洁格式显示商品信息"""
    lines = ["=== 商品信息汇总 ==="]
    lines.append(f"商品总数: {len(df)}")
    lines.append(f"供货商: {df['供货商ID'].unique()[0]}")
    lines.append(f"分类: {df['二级分类'].unique()[0]}")
    lines.append("")
    
    lines.append("商品详情:")
    for idx, row in df.iterrows():
        # 计算商品总价
        total_price = row['进价'] * row['起送件数']
        lines.append(f"{idx+1}. {row['商品名称']}")
        lines.append(f"   ID: {row['商品id']} | 规格: {row['规格']} | 进价: ¥{row['进价']}")
        lines.append(f"   起送: {row['起送件数']}件 | 库存: {row['库存']} | 最低货值: ¥{total_price}")
        lines.append(f"   佣金: 用户佣金¥{row['用户佣金']}")
        lines.append("")
    
    return "\n".join(lines)

def format_product_info_by_supplier(df):
    """按供货商分组的CSV格式，供应商标题显示最低发货货值，表格中不重复"""
    if df.empty:
        return "商品信息为空"
    
    lines = []
    
    # 按供货商分组
    grouped = df.groupby('供货商ID')
    
    for supplier_id, group_df in grouped:
        # 计算该供应商的最低发货货值
        supplier_min_order_value = 0
        if '供货商最小发货货值' in group_df.columns:
            # 如果数据中有此列，取第一个值（同一供货商应相同）
            supplier_min_order_value = group_df['供货商最小发货货值'].iloc[0]
        else:
            # 如果没有此列，可以通过起送件数和进价计算最大值
            supplier_min_order_value = (group_df['进价'] * group_df['起送件数']).max()
        
        # 供应商标题行，包含最低发货货值
        lines.append(f"=== 供货商 {supplier_id}（供货商最小发货货值¥{supplier_min_order_value:.2f}）===")
        
        # CSV表头（移除了商品最低货值列）
        lines.append("商品ID,商品名称,规格,进价,起送件数,库存,用户佣金,二级分类")
        
        # 该供货商的商品行
        for _, row in group_df.iterrows():
            line = f"{row['商品id']},{row['商品名称']},{row['规格']},{row['进价']},{row['起送件数']},{row['库存']},{row['用户佣金']},{row['二级分类']}"
            lines.append(line)
        
        # 该供货商汇总
        lines.append(f"#SUPPLIER_SUMMARY#商品数:{len(group_df)},分类:{group_df['二级分类'].unique().tolist()}")
        lines.append("")  # 空行分隔
    
    # 全局汇总
    total_min_value = sum((group_df['进价'] * group_df['起送件数']).max() for _, group_df in grouped)
    lines.append(f"#GLOBAL_SUMMARY#总商品数:{len(df)},供货商数:{len(grouped)},分类数:{len(df['二级分类'].unique())},总最低发货货值:{total_min_value:.2f}")
    
    return "\n".join(lines)

async def read_sql_script(sql_code,para_main):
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

    try:
        # 建立数据库连接
        connection = pymysql.connect(**db_config)
        # 使用pandas读取数据，单独捕获SQL语法错误
        try:
            result_data = pd.read_sql(sql_code, connection)
            
        except Exception as sql_e:
            return f"SQL语句执行报错，请检查sql语句的语法：{str(sql_e)}"
        # 确认id被返回了
        if "id" not in result_data.columns:
            return "SQL语句并未返回商品id信息，请重新输入sql语句保障商品id被返回"
        else:
            pass
        # 进行初步截断
        if len(result_data) == 0:
            return "未找到满足条件的商品"
        if len(result_data) > CONFIG["cutoff_sql"]:
            result_data = result_data[:CONFIG["cutoff_sql"]]
        else:
            pass
        # 除去不予展示的商品
        result_data = await get_products_data_orm_region_info(result_data["id"].tolist())
        result_data = pd.DataFrame(result_data)
        
        if len(result_data) == 0:
            return "未找到满足条件的商品"
        else:
            pass
        # 除去非业务员区域的商品
        target_region = await safe_query(get_salesman_region_orm,para_main["salesman_id"])

        result_data = result_data[
            result_data['region_name'].apply(
                lambda x: target_region in eval(x) if isinstance(eval(x), list) else False
            )
        ]
        if len(result_data) == 0:
            return "未找到满足条件的商品"
        
        
        # 除去测试商品
        result_data = result_data[~result_data['name'].str.contains('测试', na=False)]
        if len(result_data) == 0:
            return "未找到满足条件的商品"
        else:
            pass
        # 对剩下的商品执行排序
        sorted_product_ids = await safe_query(rerank_for_product,result_data["id"])
        
        # 根据id补全商品信息
        result_data = await safe_query(get_product_data_use_ids_comprehensive_with_commision,sorted_product_ids,para_main)
        
        result_data = pd.DataFrame(result_data)

        # 进行二次截断
        if len(result_data) > CONFIG["cutoff_recon"]:
            result_data = result_data[:CONFIG["cutoff_recon"]]
        else:
            result_data = result_data

        if len(result_data) > 0:
            return_text = format_product_info_by_supplier(result_data)
            return_text += '\n\n注意，每个供货商的商品排序为热销程度排序，排名越靠前的越受商品欢迎，在形成订单的时候可以有所倾向。'
            return return_text
        else:
            return "未发现满足条件的商品"

    except Exception as e:
        error_msg = str(e)
        logger.error(f"read_sql_script 执行失败：{error_msg}")
        return error_msg
    finally:
        # 确保关闭数据库连接
        if 'connection' in locals() and connection.open:
            connection.close()


def main():
    para_main = {"salesman_id":"145",
                    "session_id":"1",
                    "longitude":"117.227",
                    "latitude":"31.820",
                    "type":"salesperson"}
    
#     result_list = asyncio.run(read_sql_script('''SELECT 
#     id,
#     name
# FROM wzb_product
# WHERE category_id = 568
#   AND name LIKE '%可口可乐%'
#   AND audit_status IN (0, 2)
#   AND is_del = 0
#   AND is_recycle = 0
#   AND is_show = 1
#   AND stock >= minimum_order
# ORDER BY 
#     CASE 
#         WHEN name = '可口可乐' THEN 1
#         WHEN name LIKE '可口可乐%' THEN 2
#         WHEN name LIKE '%可口可乐%' THEN 3
#         ELSE 4
#     END,
#     id
# LIMIT 10;''',para_main))
#     print(result_list)

#     result_list = asyncio.run(read_sql_script('''SELECT 
#     id,
#     name
# FROM wzb_product
# WHERE category_id = 568
#   AND name LIKE '%可口可乐%'
#   AND is_del != 1
#   AND is_show = 1
# ORDER BY 
#     CASE 
#         WHEN name = '可口可乐' THEN 1
#         WHEN name LIKE '可口可乐%' THEN 2
#         WHEN name LIKE '%可口可乐%' THEN 3
#         ELSE 4
#     END,
#     id
# LIMIT 10;''',para_main))
#     print(result_list)

    # 测试报错情况：查询一张不存在的表
    # result_list = asyncio.run(read_sql_script("SELECT id, name, price, gui_ge, gui_ge_unit FROM wzb_product WHERE category_id = 568 AND audit_status IN (0, 2) AND is_del = 0 AND is_recycle = 0 AND is_show = 1 AND stock >= minimum_order ORDER BY price ASC LIMIT 20;",para_main))
    # print(result_list)

    result_list = asyncio.run(read_sql_script("SELECT id, name, price, gui_ge, gui_ge_unit, stock, minimum_order FROM wzb_product WHERE category_id = 568 AND audit_status IN (0, 2) AND is_del = 0 AND is_recycle = 0 AND is_show = 1 AND stock >= minimum_order LIMIT 20;",para_main))
    print(result_list)
    
if __name__ == "__main__":
    main()

