from db.async_db_operations import get_all_category_orm,get_products_data_orm,get_all_brand_orm,get_supplier_of_salesman_orm,get_supplier_third_party_shipping_amount_orm
from service.logic.pure_algo.utils.cal_commision import calculate_commission
from service.logic.pure_algo.utils.search_keyword_from_database import search_keyword_from_database
from collections import defaultdict
import pandas as pd
from utils.logger import logger
from typing import Callable, Any, Optional

async def safe_query(
    coro_func: Callable,  # 改为接收函数
    *args,
    timeout: int = 10,
    max_retries: int = 3,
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


async def get_product_data_use_ids_comprehensive(ids:list,para_main:dict):

    all_categories = await safe_query(get_all_category_orm())
    all_categories = pd.DataFrame(all_categories)

    all_brands = await safe_query(get_all_brand_orm())
    all_brands = pd.DataFrame(all_brands)
    all_brands = all_brands.rename(columns={'id': 'brand_id',"name":"brand_name"})

    minimum_order_suppiler = await safe_query(get_supplier_third_party_shipping_amount_orm())
    minimum_order_suppiler = pd.DataFrame(minimum_order_suppiler)
    minimum_order_suppiler["third_party_shipping_amount"] = minimum_order_suppiler["third_party_shipping_amount"].astype(float)

    product_data = await safe_query(get_products_data_orm(ids))
    product_data = pd.DataFrame(product_data)
    product_data["product_price"] = product_data["product_price"].astype(float)

    if para_main["type"] == "salesperson":
        belonging_supplier_id = await safe_query(get_supplier_of_salesman_orm(para_main["salesman_id"]))
        belonging_supplier_id = [item["mer_id"] for item in belonging_supplier_id]
    else:
        belonging_supplier_id = []


    # 需要构建商品名称，商品id，品牌，规格，进价，二级分类，供货商ID，供货商最小发货货值，起送件数等信息
    product_data = pd.merge(product_data, all_categories, left_on='category_id', right_on='id', how='left')
    product_data = pd.merge(product_data, all_brands, left_on='brand_id', right_on='brand_id', how='left')
    product_data = pd.merge(product_data, minimum_order_suppiler, left_on='supplier_id', right_on='supplier_id', how='left')

    #补缺
    product_data['brand_name'] = product_data['brand_name'].fillna('未知品牌')

    #合并
    product_data['spec'] = product_data["gui_ge"] + product_data["gui_ge_unit"]

    #一方业务员无起送费用的限制
    mask = product_data['supplier_id'].isin(belonging_supplier_id)
    product_data.loc[mask, 'third_party_shipping_amount'] = 0

    product_data["商品id"] = product_data["product_id"]
    product_data["商品名称"] = product_data["product_name"]
    product_data["品牌"] = product_data["brand_name"]
    product_data["规格"] = product_data["spec"]
    product_data["进价"] = product_data["product_price"]
    product_data["二级分类"] = product_data["category_name"]
    product_data["供货商ID"] = product_data["supplier_id"]
    product_data["供货商最小发货货值"] = product_data["third_party_shipping_amount"]
    product_data["起送件数"] = product_data["minimum_order"]
    product_data["库存"] = product_data["stock"]

    product_data = product_data[["商品id", "商品名称", "品牌", "规格", "进价", "二级分类", "供货商ID", "供货商最小发货货值","起送件数", "库存"]]

    return product_data


async def get_product_data_use_ids_comprehensive_with_commision(ids:list,para_main:dict):

    all_categories = await safe_query(get_all_category_orm())
    all_categories = pd.DataFrame(all_categories)

    all_brands = await safe_query(get_all_brand_orm())
    all_brands = pd.DataFrame(all_brands)
    all_brands = all_brands.rename(columns={'id': 'brand_id',"name":"brand_name"})

    minimum_order_suppiler = await get_supplier_third_party_shipping_amount_orm()
    minimum_order_suppiler = pd.DataFrame(minimum_order_suppiler)
    minimum_order_suppiler["third_party_shipping_amount"] = minimum_order_suppiler["third_party_shipping_amount"].astype(float)

    product_data = await safe_query(get_products_data_orm(ids))
    product_data = pd.DataFrame(product_data)
    product_data["product_price"] = product_data["product_price"].astype(float)

    if para_main["type"] == "salesperson":
        belonging_supplier_id = await safe_query(get_supplier_of_salesman_orm(para_main["salesman_id"]))
        belonging_supplier_id = [item["mer_id"] for item in belonging_supplier_id]
    else:
        belonging_supplier_id = []

    # 获取每个商品的佣金
    commission_data = await safe_query(calculate_commission(products_id = ids,
                                                            salesman_id=para_main["salesman_id"],
                                                            salesman_longitude=para_main["longitude"],
                                                            salesman_latitude=para_main["latitude"]
                                                            ))
    assert commission_data["code"] == 200 # 确保结果正常返回
    commission_data = pd.DataFrame(commission_data['data']['products'])
    commission_data["product_id"] = commission_data["product_id"].astype(int)


    # 需要构建商品名称，商品id，品牌，规格，进价，二级分类，供货商ID，供货商最小发货货值，起送件数等信息
    product_data = pd.merge(product_data, all_categories, left_on='category_id', right_on='id', how='left')
    product_data = pd.merge(product_data, all_brands, left_on='brand_id', right_on='brand_id', how='left')
    product_data = pd.merge(product_data, minimum_order_suppiler, left_on='supplier_id', right_on='supplier_id', how='left')
    product_data = pd.merge(product_data, commission_data, left_on='product_id', right_on='product_id', how='left')
    
    #补缺
    product_data['brand_name'] = product_data['brand_name'].fillna('未知品牌')

    #合并
    product_data['spec'] = product_data["gui_ge"] + product_data["gui_ge_unit"]

    #一方业务员无起送费用的限制
    mask = product_data['supplier_id'].isin(belonging_supplier_id)
    product_data.loc[mask, 'third_party_shipping_amount'] = 0

    product_data["商品id"] = product_data["product_id"]
    product_data["商品名称"] = product_data["product_name"]
    product_data["品牌"] = product_data["brand_name"]
    product_data["规格"] = product_data["spec"]
    product_data["进价"] = product_data["product_price"]
    product_data["二级分类"] = product_data["category_name"]
    product_data["供货商ID"] = product_data["supplier_id"]
    product_data["供货商最小发货货值"] = product_data["third_party_shipping_amount"]
    product_data["起送件数"] = product_data["minimum_order"]
    product_data["库存"] = product_data["stock"]
    product_data["用户佣金"] = product_data["commission"]
    product_data["平台佣金"] = product_data["platform_commission"]

    product_data = product_data[["商品id", "商品名称", "品牌", "规格", "进价", "二级分类", "供货商ID", "供货商最小发货货值","起送件数", "库存","用户佣金","平台佣金"]]

    return product_data


async def get_product_data_use_keyword_comprehensive_with_commision(keyword:str,para_main:dict):

    all_categories = await safe_query(get_all_category_orm())
    all_categories = pd.DataFrame(all_categories)

    all_brands = await safe_query(get_all_brand_orm())
    all_brands = pd.DataFrame(all_brands)
    all_brands = all_brands.rename(columns={'id': 'brand_id',"name":"brand_name"})

    minimum_order_suppiler = await get_supplier_third_party_shipping_amount_orm()
    minimum_order_suppiler = pd.DataFrame(minimum_order_suppiler)
    minimum_order_suppiler["third_party_shipping_amount"] = minimum_order_suppiler["third_party_shipping_amount"].astype(float)

    product_data_keyword = await search_keyword_from_database(keyword=keyword,salesman_id=para_main["salesman_id"], salesman_longitude=para_main["longitude"], salesman_latitude=para_main["latitude"])
    assert product_data_keyword["code"] == 200
    product_data_keyword = pd.DataFrame(product_data_keyword["data"]["products"])
    product_data_keyword["product_id"] = product_data_keyword["product_id"].astype(int)
    # 注意，这里很可能返回的列表为空，如果为空，则需要raise一些报错信息

    product_data = await safe_query(get_products_data_orm(product_data_keyword["product_id"].tolist()))
    product_data = pd.DataFrame(product_data)
    product_data["product_price"] = product_data["product_price"].astype(float)

    if para_main["type"] == "salesperson":
        belonging_supplier_id = await safe_query(get_supplier_of_salesman_orm(para_main["salesman_id"]))
        belonging_supplier_id = [item["mer_id"] for item in belonging_supplier_id]
    else:
        belonging_supplier_id = []



    # 需要构建商品名称，商品id，品牌，规格，进价，二级分类，供货商ID，供货商最小发货货值，起送件数等信息
    product_data = pd.merge(product_data, all_categories, left_on='category_id', right_on='id', how='left')
    product_data = pd.merge(product_data, all_brands, left_on='brand_id', right_on='brand_id', how='left')
    product_data = pd.merge(product_data, minimum_order_suppiler, left_on='supplier_id', right_on='supplier_id', how='left')
    product_data = pd.merge(product_data, product_data_keyword, left_on='product_id', right_on='product_id', how='left')

    #补缺
    product_data['brand_name'] = product_data['brand_name'].fillna('未知品牌')

    #合并
    product_data['spec'] = product_data["gui_ge"] + product_data["gui_ge_unit"]

    #一方业务员无起送费用的限制
    mask = product_data['supplier_id'].isin(belonging_supplier_id)
    product_data.loc[mask, 'third_party_shipping_amount'] = 0

    product_data["商品id"] = product_data["product_id"]
    product_data["商品名称"] = product_data["product_name"]
    product_data["品牌"] = product_data["brand_name"]
    product_data["规格"] = product_data["spec"]
    product_data["进价"] = product_data["product_price"]
    product_data["二级分类"] = product_data["category_name"]
    product_data["供货商ID"] = product_data["supplier_id"]
    product_data["供货商最小发货货值"] = product_data["third_party_shipping_amount"]
    product_data["起送件数"] = product_data["minimum_order"]
    product_data["库存"] = product_data["stock"]
    product_data["用户佣金"] = product_data["commission"]
    product_data["平台佣金"] = product_data["platform_commission"]

    product_data = product_data[["商品id", "商品名称", "品牌", "规格", "进价", "二级分类", "供货商ID", "供货商最小发货货值","起送件数", "库存","用户佣金","平台佣金"]]

    return product_data


async def get_product_data_use_ids_rough(ids:list):

    all_categories = await safe_query(get_all_category_orm())
    all_categories = pd.DataFrame(all_categories)

    product_data = await safe_query(get_products_data_orm(ids))
    product_data = pd.DataFrame(product_data)
    product_data["product_price"] = product_data["product_price"].astype(float)

    # 需要构建商品名称，商品id，品牌，规格，进价，二级分类，供货商ID，供货商最小发货货值，起送件数等信息
    product_data = pd.merge(product_data, all_categories, left_on='category_id', right_on='id', how='left')

    #合并
    product_data['spec'] = product_data["gui_ge"] + product_data["gui_ge_unit"]

    product_data["商品id"] = product_data["product_id"]
    product_data["商品名称"] = product_data["product_name"]
    product_data["规格"] = product_data["spec"]
    product_data["进价"] = product_data["product_price"]
    # product_data["二级分类"] = product_data["category_name"]
    product_data["供货商ID"] = product_data["supplier_id"]
    # #product_data["供货商最小发货货值"] = 
    # product_data["起送件数"] = product_data["minimum_order"]
    # product_data["库存"] = product_data["stock"]
    product_data = product_data[["商品id", "商品名称", "规格", "进价","供货商ID"]]
    #import pdb;pdb.set_trace()
    return product_data


async def main():

    para_main = {"salesman_id":"127",
                "session_id":"1",
                "longitude":"117.227",
                "latitude":"31.820",
                "type":"salesperson"}

    product_data = await get_product_data_use_ids_comprehensive([197,198,199],para_main)
    print(product_data)

    product_data = await get_product_data_use_ids_comprehensive_with_commision([197,198,199],para_main)
    print(product_data)

    product_data = await get_product_data_use_keyword_comprehensive_with_commision("水",para_main)
    print(product_data)

    product_data = await get_product_data_use_ids_rough([197,198,199])
    print(product_data)


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
    
