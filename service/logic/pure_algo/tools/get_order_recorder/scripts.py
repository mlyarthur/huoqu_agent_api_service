import asyncio
from db.async_db_operations import get_recent_orders_of_salesman,get_recent_orders_detail_of_salesman
from db.database_async import async_engine
from utils.logger import logger
from typing import Callable, Any, Optional
import pandas as pd
from fuzzywuzzy import fuzz
import difflib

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

def fuzzy_search_orders(df, keyword, threshold=70, use_difflib=False, score_column='match_score'):
    """
    通过模糊匹配product_name搜索商品，返回包含匹配商品的所有完整订单
    
    Args:
        df: 订单数据DataFrame
        keyword: 搜索关键词
        threshold: 模糊匹配得分阈值(0-100)
        use_difflib: 是否使用内置difflib（True）或fuzzywuzzy（False）
        score_column: 存储匹配得分的列名
        
    Returns:
        包含匹配商品的所有完整订单DataFrame
    """
    # 复制数据以避免修改原数据
    result_df = df.copy()
    
    # 计算每个product_name与关键词的模糊匹配得分
    scores = []
    keyword_lower = str(keyword).lower()
    
    for product in result_df['product_name']:
        product_str = str(product)
        
        if use_difflib:
            # 使用difflib计算相似度
            similarity = difflib.SequenceMatcher(
                None, 
                product_str.lower(), 
                keyword_lower
            ).ratio()
            score = similarity * 100
        else:
            # 使用fuzzywuzzy计算匹配得分
            score = fuzz.partial_ratio(product_str, str(keyword))
        
        scores.append(score)
    
    # 添加匹配得分列
    result_df[score_column] = scores
    
    # 找出匹配得分大于阈值的行
    matched_rows = result_df[result_df[score_column] >= threshold]
    
    if len(matched_rows) == 0:
        print(f"未找到匹配得分的商品（阈值: {threshold}）")
        return pd.DataFrame(columns=result_df.columns)
    
    # 获取包含匹配商品的所有订单号
    matched_order_nos = matched_rows['order_no'].unique()
    
    # 筛选出这些订单的所有商品（完整订单）
    all_matched_orders = result_df[result_df['order_no'].isin(matched_order_nos)].copy()
    
    # 为方便查看，添加标记列指示哪些行是直接匹配的
    all_matched_orders['is_direct_match'] = all_matched_orders[score_column] >= threshold
    
    # 按订单号和时间排序
    all_matched_orders = all_matched_orders.sort_values(['order_no', 'create_time', 'is_direct_match'], 
                                                       ascending=[True, True, False])
    
    return all_matched_orders.reset_index(drop=True)

def generate_order_summary(df):
    """
    按订单为单位生成描述性文本
    
    Args:
        df: 包含订单数据的DataFrame
        
    Returns:
        按订单组织的描述性文本
    """
    # 确保时间列为datetime类型
    if not pd.api.types.is_datetime64_any_dtype(df['create_time']):
        df['create_time'] = pd.to_datetime(df['create_time'])
    
    # 1. 总体统计
    total_orders = df['order_no'].nunique()
    total_items = len(df)
    total_amount = df['pay_price'].sum()
    start_date = df['create_time'].min().strftime('%Y-%m-%d')
    end_date = df['create_time'].max().strftime('%Y-%m-%d')
    
    # 按订单分组
    orders = df.groupby('order_no')
    
    # 订单状态映射
    status_map = {
        1: "待发货",
        4: "待收款", 
        6: "已完成",
        9: "已取消"
    }
    
    # 售后状态映射
    after_sales_map = {
        0: "正常",
        1: "退款待审核",
        2: "同意退款",
        3: "拒绝退款",
        4: "取消待审核",
        5: "同意取消",
        6: "拒绝取消"
    }
    
    # 2. 构建输出文本
    output = []
    
    # 总体统计
    output.append("=" * 50)
    output.append(f"订单总体统计 ({start_date} 至 {end_date})")
    output.append("=" * 50)
    output.append(f"• 总订单数: {total_orders} 个")
    output.append(f"• 总商品数: {total_items} 件")
    output.append(f"• 订单总额: ¥{total_amount:.2f}")
    output.append("")
    
    # 按订单创建时间排序
    sorted_orders = df.sort_values('create_time')
    
    # 按订单号分组并处理每个订单
    for order_no, order_df in sorted_orders.groupby('order_no'):
        # 订单基本信息（取第一条记录，因为同一订单的这些信息相同）
        first_row = order_df.iloc[0]
        create_time = first_row['create_time'].strftime('%Y-%m-%d %H:%M')
        status = status_map.get(first_row['status'], f"状态不明({first_row['status']})")
        cancel_status = "已发起取消" if first_row['cancel_status'] != 0 else "未取消"
        after_sales = after_sales_map.get(first_row['after_sales_status'], f"未知({first_row['after_sales_status']})")
        
        # 计算订单总额
        order_total = order_df['pay_price'].sum()
        order_items_count = len(order_df)
        
        # 订单标题
        output.append(f"订单: {order_no}")
        output.append(f"时间: {create_time}")
        output.append(f"状态: {status} | 取消状态: {cancel_status} | 售后状态: {after_sales}")
        output.append(f"总额: ¥{order_total:.2f} (共{order_items_count}件商品)")
        
        # 订单内商品详情
        for _, item in order_df.iterrows():
            product_info = f"  • {item['product_name']} - 单价:¥{item['price']:.2f} × {item['pay_num']}件 = ¥{item['pay_price']:.2f}"
            output.append(product_info)
        
        output.append("")  # 空行分隔
    
    # 3. 统计各状态订单数量
    output.append("=" * 50)
    output.append("订单状态统计")
    output.append("=" * 50)
    
    status_counts = {}
    for order_no, order_df in df.groupby('order_no'):
        status_val = order_df.iloc[0]['status']
        status_desc = status_map.get(status_val, f"状态{status_val}")
        status_counts[status_desc] = status_counts.get(status_desc, 0) + 1
    
    for status_desc, count in status_counts.items():
        output.append(f"• {status_desc}: {count} 单")
    
    return "\n".join(output)


# 使用示例
# 注意：需要确保create_time是datetime类型，如果不是需要先转换
# merge_order['create_time'] = pd.to_datetime(merge_order['create_time'])
# summary_text = generate_order_summary(merge_order)
# print(summary_text)


async def get_order_information(days_limit:int,keyword:str,para_main:dict):
    if days_limit is None:
        days_limit = 999
    order_information = await safe_query(get_recent_orders_of_salesman,days_limit,para_main["salesman_id"])
    order_detail = await safe_query(get_recent_orders_detail_of_salesman,days_limit,para_main["salesman_id"])

    if len(order_information) != 0  and len(order_detail) != 0:
        order_information = pd.DataFrame(order_information)
        order_detail = pd.DataFrame(order_detail)
        common_orders = set(order_detail['order_no']) & set(order_information['order_no'])
        if len(common_orders) > 0:
            order_information = order_information[order_information['order_no'].isin(common_orders)]
            order_detail = order_detail[order_detail['order_no'].isin(common_orders)]
            merge_order = order_detail.merge(order_information, on='order_no', how='left', suffixes=('', '_info'))
            if keyword == "" or keyword is None:
                order_description = generate_order_summary(merge_order)
                await async_engine.dispose()
                return order_description
            else:
                merge_order = fuzzy_search_orders(merge_order, keyword, threshold=30, score_column='match_score')
                if len(merge_order) > 0:
                    order_description = generate_order_summary(merge_order)
                    await async_engine.dispose()
                    return order_description
                else:
                    await async_engine.dispose()
                    return "没有找到匹配关键词的订单"

        else:
            await async_engine.dispose()
            return "未发现订单"
    else:
        await async_engine.dispose()
        return "未发现订单"


def main():
    para_main = {"salesman_id":60}
    result = asyncio.run(get_order_information(999,"可乐",para_main))
    print(result)

if __name__ == "__main__":
    main() 
