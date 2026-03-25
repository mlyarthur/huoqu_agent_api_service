from db.async_db_operations import get_product_sale_data_orm
from db.database_async import async_engine
from utils.logger import logger
from typing import List, Dict, Optional
import asyncio

async def rerank_for_product(product_ids: List[int], day_num: int = 7) -> List[int]:
    """
    简化版：根据销售数据进行加权排序
    
    排序规则：
    1. 总销量权重：0.5
    2. 总金额权重：0.5
    3. 没有销售记录的商品得分为0
    """
    # 获取销售数据
    sale_data = await get_product_sale_data_orm(product_ids, day_num)
    
    # 转换为字典
    sale_dict = {}
    for item in sale_data:
        product_id = item['product_id']
        quantity = float(item['total_quantity'] or 0)
        amount = float(item['total_amount'] or 0)
        sale_dict[product_id] = {'quantity': quantity, 'amount': amount}
    
    # 计算每个商品的得分
    product_scores = {}
    for pid in product_ids:
        if pid in sale_dict:
            record = sale_dict[pid]
            # 简单加权：销量 * 0.6 + 金额 * 0.4
            # 注意：金额单位是元，如果金额远大于销量，需要归一化
            score = record['quantity'] * 0.5 + record['amount'] * 0.5
        else:
            score = 0
        product_scores[pid] = score
    
    # 按得分从高到低排序
    sorted_ids = sorted(product_ids, key=lambda x: product_scores[x], reverse=True)

    return sorted_ids

def main():
    from db.database_async import async_engine

    async def run():
        result = await rerank_for_product([306,309,446,447],7)
        print(result)
        await async_engine.dispose()

    asyncio.run(run())


if __name__ == "__main__":
    main()