from db.async_db_operations import get_all_category_orm, get_products_data_orm_available, get_all_brand_orm, get_supplier_of_salesman_orm, get_supplier_third_party_shipping_amount_orm
from db.database_async import async_engine
from service.logic.pure_algo.utils.cal_commision import calculate_commission
from service.logic.pure_algo.utils.search_keyword_from_database import search_keyword_from_database
from service.logic.pure_algo.utils.categroy_search_from_database import category_search_from_database
from service.logic.pure_algo.error_class.error_class import DatabaseNetworkError
from collections import defaultdict
import pandas as pd
from utils.logger import logger
from typing import Callable, Any, Optional
import asyncio
import inspect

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

async def get_product_data_use_ids_comprehensive(ids:list, para_main:dict):
    """
    根据商品ID列表查询完整商品信息（不含佣金）。

    并发查询全量分类、品牌、供应商起送货值及指定商品数据，合并后返回包含
    商品基础信息、规格、进价、分类、供货商起送货值、起送件数、库存的 DataFrame。
    若调用方为业务员（para_main["type"] == "salesperson"），其一方供应商的起送货值置为 0。

    Args:
        ids: 商品ID列表
        para_main: 调用方信息，包含 salesman_id、type 等字段

    Returns:
        pd.DataFrame，列：商品id、商品名称、品牌、规格、进价、二级分类、
                         供货商ID、供货商最小发货货值、起送件数、库存

    Raises:
        DatabaseNetworkError: 网络超时或商品ID不存在时抛出
    """
    all_categories, all_brands, minimum_order_supplier, product_data = await asyncio.gather(
          safe_query(get_all_category_orm),
          safe_query(get_all_brand_orm),
          safe_query(get_supplier_third_party_shipping_amount_orm),
          safe_query(get_products_data_orm_available, ids),
      )
    
    #all_categories = await safe_query(get_all_category_orm)# 这里不应该为空，为空代表网络差
    if len(all_categories) == 0:
        raise DatabaseNetworkError(message="网络延迟过高，请重试")
    all_categories = pd.DataFrame(all_categories)

    #all_brands = await safe_query(get_all_brand_orm)# 这里不应该为空，为空代表网络差
    if len(all_brands) == 0:
        raise DatabaseNetworkError(message="网络延迟过高，请重试")
    all_brands = pd.DataFrame(all_brands)
    all_brands = all_brands.rename(columns={'id': 'brand_id', "name": "brand_name"})

    #minimum_order_supplier = await safe_query(get_supplier_third_party_shipping_amount_orm)# 这里不应该为空，为空代表网络差
    if len(minimum_order_supplier) == 0:
        raise DatabaseNetworkError(message="网络延迟过高，请重试")
    minimum_order_supplier = pd.DataFrame(minimum_order_supplier)
    minimum_order_supplier["third_party_shipping_amount"] = minimum_order_supplier["third_party_shipping_amount"].astype(float)

    # 传入函数和参数
    #product_data = await safe_query(get_products_data_orm, ids)# 这里不应该为空，为空代表id错误或者网络差
    if len(product_data) == 0:
        raise DatabaseNetworkError(message="网络错误或商品id不正确，请修改后重试")
    
    product_data = pd.DataFrame(product_data)
    product_data["product_price"] = product_data["product_price"].astype(float)

    if para_main["type"] == "salesperson":
        # 传入函数和参数
        belonging_supplier_id = await safe_query(get_supplier_of_salesman_orm, para_main["salesman_id"])# 这里为空需要识别一下，是报错还是真的为空
        belonging_supplier_id = [item["mer_id"] for item in belonging_supplier_id]
    else:
        belonging_supplier_id = []

    # 数据合并和处理...
    product_data = pd.merge(product_data, all_categories, left_on='category_id', right_on='id', how='left')
    product_data = pd.merge(product_data, all_brands, left_on='brand_id', right_on='brand_id', how='left')
    product_data = pd.merge(product_data, minimum_order_supplier, left_on='supplier_id', right_on='supplier_id', how='left')

    # 补缺
    product_data['brand_name'] = product_data['brand_name'].fillna('未知品牌')

    # 合并
    product_data['spec'] = product_data["gui_ge"].astype(str) + product_data["gui_ge_unit"].astype(str) 

    # 一方业务员无起送费用的限制
    mask = product_data['supplier_id'].isin(belonging_supplier_id)
    product_data.loc[mask, 'third_party_shipping_amount'] = 0

    # 重命名列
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

    product_data = product_data[["商品id", "商品名称", "品牌", "规格", "进价", "二级分类",
                                 "供货商ID", "供货商最小发货货值", "起送件数", "库存"]]

    await async_engine.dispose()
    return product_data

async def get_product_data_use_category_comprehensive(category_level:str,category:str,para_main:dict):
    """
    根据商品分类查询完整商品信息（不含佣金）。

    先将分类名转换为分类ID，再通过分类搜索接口获取该分类下的商品列表，
    并发查询品牌、供应商起送货值后合并，返回含商品基础信息的 DataFrame。
    若调用方为业务员，其一方供应商的起送货值置为 0。
    最终结果按分类接口返回的排序保留（以 category_data 为主表做 left join）。

    Args:
        category_level: 分类层级，"1" 表示一级分类，"2" 表示二级分类，空值表示不限分类
        category: 分类名称，与 category_level 对应；为空时不限分类
        para_main: 调用方信息，包含 salesman_id、longitude、latitude、type 等字段

    Returns:
        pd.DataFrame，列：商品id、商品名称、品牌、规格、进价、二级分类、
                         供货商ID、供货商最小发货货值、起送件数、库存

    Raises:
        DatabaseNetworkError: 网络超时、分类下无商品或数据库异常时抛出
    """
    all_categories,all_brands,minimum_order_supplier = await asyncio.gather(
          safe_query(get_all_category_orm),
          safe_query(get_all_brand_orm),
          safe_query(get_supplier_third_party_shipping_amount_orm),
      )

    #all_categories = await safe_query(get_all_category_orm)# 这里不应该为空，为空代表网络差
    if len(all_categories) == 0:
        raise DatabaseNetworkError(message="网络延迟过高，请重试（all_categories）")
    all_categories = pd.DataFrame(all_categories)


    # 先确定作者想要检索的类被id
    if category_level is None or category_level == "":
        first_category_id = ""
        second_category_id = ""
    
    if category_level is not None and category_level != "":
        if category == "" or category is None:
            first_category_id = ""
            second_category_id = ""
        else:
            if category_level == "1":
                first_category_id = all_categories.loc[(all_categories["category_name"] == category) & (all_categories["level"] == 1), "id"].values[0].item()
                second_category_id = ""
            if category_level == "2":
                second_category_id = all_categories.loc[(all_categories["category_name"] == category) & (all_categories["level"] == 2), "id"].values[0].item()
                first_category_id = ""

    category_data = await safe_query(category_search_from_database,para_main["salesman_id"],para_main["longitude"],para_main["longitude"],first_category_id,second_category_id)

    if category_data != []:
        if category_data["code"] != 200 and category_data["data"] is None:
            raise DatabaseNetworkError(message="数据库中暂不存在商品，不要继续查询其它页面了，也是一样的")
        else: #说明该类别下的商品一件都没有，直接返回空的数据框即可
            if category_data == []:
                raise DatabaseNetworkError(message="网络延迟过高，请重试（category_data）")
            
    # assert category_data["code"] == 200
    category_data = pd.DataFrame(category_data["data"]["products"])
    category_data["product_id"] = category_data["product_id"].astype(int)


    #all_brands = await safe_query(get_all_brand_orm)# 这里不应该为空，为空代表网络差
    if len(all_brands) == 0:
        raise DatabaseNetworkError(message="网络延迟过高，请重试（all_brands）")
    all_brands = pd.DataFrame(all_brands)
    all_brands = all_brands.rename(columns={'id': 'brand_id', "name": "brand_name"})

    # 注意：这个函数不需要参数
    #minimum_order_supplier = await safe_query(get_supplier_third_party_shipping_amount_orm)# 这里不应该为空，为空代表网络差
    if len(minimum_order_supplier) == 0:
        raise DatabaseNetworkError(message="网络延迟过高，请重试（minimum_order_supplier）")
    minimum_order_supplier = pd.DataFrame(minimum_order_supplier)
    minimum_order_supplier["third_party_shipping_amount"] = minimum_order_supplier["third_party_shipping_amount"].astype(float)

    # 传入函数和参数
    product_data = await safe_query(get_products_data_orm_available, category_data["product_id"].tolist())# 这里不应该为空，为空代表网络差
    if len(product_data) == 0:
        raise DatabaseNetworkError(message="网络延迟过高，请重试（product_data）")
    product_data = pd.DataFrame(product_data)
    product_data["product_price"] = product_data["product_price"].astype(float)

    if para_main["type"] == "salesperson":
        # 传入函数和参数
        belonging_supplier_id = await safe_query(get_supplier_of_salesman_orm, para_main["salesman_id"])
        belonging_supplier_id = [item["mer_id"] for item in belonging_supplier_id]
    else:
        belonging_supplier_id = []

    # 数据合并和处理...
    product_data = pd.merge(product_data, all_categories, left_on='category_id', right_on='id', how='left')
    product_data = pd.merge(product_data, all_brands, left_on='brand_id', right_on='brand_id', how='left')
    product_data = pd.merge(product_data, minimum_order_supplier, left_on='supplier_id', right_on='supplier_id', how='left')
    # 注意，最后一次反过来
    product_data = pd.merge(category_data, product_data, left_on='product_id', right_on='product_id', how='left')

    # 补缺
    product_data['brand_name'] = product_data['brand_name'].fillna('未知品牌')

    # 合并
    product_data['spec'] = product_data["gui_ge"].astype(str) + product_data["gui_ge_unit"].astype(str) 

    # 一方业务员无起送费用的限制
    mask = product_data['supplier_id'].isin(belonging_supplier_id)
    product_data.loc[mask, 'third_party_shipping_amount'] = 0

    # 重命名列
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

    product_data = product_data[["商品id", "商品名称", "品牌", "规格", "进价", "二级分类",
                                 "供货商ID", "供货商最小发货货值", "起送件数", "库存"]]

    await async_engine.dispose()
    return product_data


async def get_product_data_use_ids_comprehensive_with_commision(ids:list, para_main:dict):
    """
    根据商品ID列表查询完整商品信息，包含佣金数据。

    在 get_product_data_use_ids_comprehensive 的基础上，额外并发请求佣金接口
    （calculate_commission），将用户佣金与平台佣金合并进结果。

    Args:
        ids: 商品ID列表
        para_main: 调用方信息，包含 salesman_id、longitude、latitude、type 等字段

    Returns:
        pd.DataFrame，列：商品id、商品名称、品牌、规格、进价、二级分类、
                         供货商ID、供货商最小发货货值、起送件数、库存、用户佣金、平台佣金

    Raises:
        DatabaseNetworkError: 网络超时、商品ID不存在或佣金接口异常时抛出
    """
    all_categories,all_brands,minimum_order_supplier,product_data,commission_data = await asyncio.gather(
          safe_query(get_all_category_orm),
          safe_query(get_all_brand_orm),
          safe_query(get_supplier_third_party_shipping_amount_orm),
          safe_query(get_products_data_orm_available, ids),
          calculate_commission(
                products_id=ids,
                salesman_id=para_main["salesman_id"],
                salesman_longitude=para_main["longitude"],
                salesman_latitude=para_main["latitude"]
            ),
      
    )
    
    # 传入函数本身
    #all_categories = await safe_query(get_all_category_orm)# 这里不应该为空，为空代表网络差
    if len(all_categories) == 0:
        raise DatabaseNetworkError(message="网络延迟过高，请重试")
    all_categories = pd.DataFrame(all_categories)

    #all_brands = await safe_query(get_all_brand_orm)# 这里不应该为空，为空代表网络差
    if len(all_brands) == 0:
        raise DatabaseNetworkError(message="网络延迟过高，请重试")
    all_brands = pd.DataFrame(all_brands)
    all_brands = all_brands.rename(columns={'id': 'brand_id', "name": "brand_name"})

    # 这个函数不需要 safe_query，因为它是同步的？
    #minimum_order_supplier = await safe_query(get_supplier_third_party_shipping_amount_orm)# 这里不应该为空，为空代表网络差
    if len(minimum_order_supplier) == 0:
        raise DatabaseNetworkError(message="网络延迟过高，请重试")
    minimum_order_supplier = pd.DataFrame(minimum_order_supplier)
    minimum_order_supplier["third_party_shipping_amount"] = minimum_order_supplier["third_party_shipping_amount"].astype(float)

    # 传入函数和参数
    #product_data = await safe_query(get_products_data_orm, ids)# 这里不应该为空，为空代表网络差或者输入的id错误
    if len(product_data) == 0:
        raise DatabaseNetworkError(message="网络错误或商品id不正确，请修改后重试")
    product_data = pd.DataFrame(product_data)
    product_data["product_price"] = product_data["product_price"].astype(float)

    if para_main["type"] == "salesperson":
        # 传入函数和参数
        belonging_supplier_id = await safe_query(get_supplier_of_salesman_orm, para_main["salesman_id"])
        belonging_supplier_id = [item["mer_id"] for item in belonging_supplier_id]
    else:
        belonging_supplier_id = []

    # 获取每个商品的佣金
    # 使用 lambda 包装，因为 calculate_commission 是异步函数
    # commission_data = await safe_query(
    #     lambda: calculate_commission(
    #         products_id=ids,
    #         salesman_id=para_main["salesman_id"],
    #         salesman_longitude=para_main["longitude"],
    #         salesman_latitude=para_main["latitude"]
    #     )
    # )
    if commission_data == []:
        raise DatabaseNetworkError(message="网络延迟过高，请重试")
    else:
        if commission_data["code"] != 200:
            raise DatabaseNetworkError(message="网络延迟过高，请重试")
        
    commission_data = pd.DataFrame(commission_data['data']['products'])
    commission_data["product_id"] = commission_data["product_id"].astype(int)

    # 数据合并...
    product_data = pd.merge(product_data, all_categories, left_on='category_id', right_on='id', how='left')
    product_data = pd.merge(product_data, all_brands, left_on='brand_id', right_on='brand_id', how='left')
    product_data = pd.merge(product_data, minimum_order_supplier, left_on='supplier_id', right_on='supplier_id', how='left')
    product_data = pd.merge(product_data, commission_data, left_on='product_id', right_on='product_id', how='left')
    
    # 补缺
    product_data['brand_name'] = product_data['brand_name'].fillna('未知品牌')

    # 合并
    product_data['spec'] = product_data['spec'] = product_data["gui_ge"].astype(str) + product_data["gui_ge_unit"].astype(str) 

    # 一方业务员无起送费用的限制
    mask = product_data['supplier_id'].isin(belonging_supplier_id)
    product_data.loc[mask, 'third_party_shipping_amount'] = 0

    # 重命名列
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

    product_data = product_data[["商品id", "商品名称", "品牌", "规格", "进价", "二级分类",
                                 "供货商ID", "供货商最小发货货值", "起送件数", "库存",
                                 "用户佣金", "平台佣金"]]

    await async_engine.dispose()
    return product_data

async def get_product_data_use_keyword_comprehensive_with_commission(keyword:str, para_main:dict):
    """
    根据关键词搜索商品，并返回含佣金的完整商品信息。

    先通过关键词搜索接口（search_keyword_from_database）获取匹配商品列表，
    再并发查询分类、品牌、供应商起送货值，最后查询商品详情与佣金数据并合并。
    结果保留关键词搜索接口返回的排序。

    Args:
        keyword: 搜索关键词
        para_main: 调用方信息，包含 salesman_id、longitude、latitude、type 等字段

    Returns:
        pd.DataFrame，列：商品id、商品名称、品牌、规格、进价、二级分类、
                         供货商ID、供货商最小发货货值、起送件数、库存、用户佣金、平台佣金

    Raises:
        DatabaseNetworkError: 网络超时或接口异常时抛出
        ValueError: 关键词未匹配到任何商品时抛出
    """
    all_categories,all_brands,minimum_order_supplier,product_data_keyword = await asyncio.gather(
          safe_query(get_all_category_orm),
          safe_query(get_all_brand_orm),
          safe_query(get_supplier_third_party_shipping_amount_orm),
          safe_query(search_keyword_from_database,keyword,para_main["salesman_id"], para_main["longitude"], para_main["latitude"])
      )
    
    # 传入函数本身
    #all_categories = await safe_query(get_all_category_orm)# 这里不应该为空，为空代表网络差
    if len(all_categories) == 0:
        raise DatabaseNetworkError(message="网络延迟过高，请重试（all_categories）")
    all_categories = pd.DataFrame(all_categories)

    #all_brands = await safe_query(get_all_brand_orm)# 这里不应该为空，为空代表网络差
    if len(all_brands) == 0:
        raise DatabaseNetworkError(message="网络延迟过高，请重试 （all_brands）")
    all_brands = pd.DataFrame(all_brands)
    all_brands = all_brands.rename(columns={'id': 'brand_id', "name": "brand_name"})

    #minimum_order_supplier = await safe_query(get_supplier_third_party_shipping_amount_orm)# 这里不应该为空，为空代表网络差
    if len(minimum_order_supplier) == 0:
        raise DatabaseNetworkError(message="网络延迟过高，请重试（minimum_order_supplier）")
    minimum_order_supplier = pd.DataFrame(minimum_order_supplier)
    minimum_order_supplier["third_party_shipping_amount"] = minimum_order_supplier["third_party_shipping_amount"].astype(float)


    #product_data_keyword = await safe_query(search_keyword_from_database,keyword,para_main["salesman_id"], para_main["longitude"], para_main["latitude"])# 这里允许为空，但是要判断是没有搜索到关键词为空还是超时等报错导致的为空，如果是前者，则需要包含有行名列名的dataframe，直接返回最终结果
    if product_data_keyword == []:
        raise DatabaseNetworkError(message="网络延迟过高，请重试（product_data_keyword）")
    else:
        if product_data_keyword["code"] != 200 and product_data_keyword["data"]["products"]:
            raise DatabaseNetworkError(message=f"关键词 '{keyword}' 未找到相关商品")
    if len(product_data_keyword["data"]["products"]) == 0:
        raise ValueError(f"关键词 '{keyword}' 未找到相关商品")
    product_data_keyword = pd.DataFrame(product_data_keyword["data"]["products"])
    product_data_keyword["product_id"] = product_data_keyword["product_id"].astype(int)
    

    # 传入函数和参数
    product_data = await safe_query(get_products_data_orm_available, product_data_keyword["product_id"].tolist())# 这里不应该为空，为空代表网络差
    if len(product_data) == 0:
        raise DatabaseNetworkError(message="网络延迟过高，请重试（product_data）")
    product_data = pd.DataFrame(product_data)
    product_data["product_price"] = product_data["product_price"].astype(float)

    if para_main["type"] == "salesperson":
        # 传入函数和参数
        belonging_supplier_id = await safe_query(get_supplier_of_salesman_orm, para_main["salesman_id"])# 这里不应该为空，为空代表网络差
        belonging_supplier_id = [item["mer_id"] for item in belonging_supplier_id]
    else:
        belonging_supplier_id = []

    # 数据合并...
    product_data = pd.merge(product_data, all_categories, left_on='category_id', right_on='id', how='left')
    product_data = pd.merge(product_data, all_brands, left_on='brand_id', right_on='brand_id', how='left')
    product_data = pd.merge(product_data, minimum_order_supplier, left_on='supplier_id', right_on='supplier_id', how='left')
    product_data = pd.merge(product_data, product_data_keyword, left_on='product_id', right_on='product_id', how='left')

    # 补缺
    product_data['brand_name'] = product_data['brand_name'].fillna('未知品牌')

    # 合并
    product_data['spec'] = product_data['spec'] = product_data["gui_ge"].astype(str) + product_data["gui_ge_unit"].astype(str) 

    # 一方业务员无起送费用的限制
    mask = product_data['supplier_id'].isin(belonging_supplier_id)
    product_data.loc[mask, 'third_party_shipping_amount'] = 0

    # 重命名列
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

    product_data = product_data[["商品id", "商品名称", "品牌", "规格", "进价", "二级分类",
                                 "供货商ID", "供货商最小发货货值", "起送件数", "库存",
                                 "用户佣金", "平台佣金"]]

    await async_engine.dispose()
    return product_data



async def get_product_data_use_ids_rough(ids:list):
    """
    根据商品ID列表查询精简商品信息（不含品牌、起送货值、库存、佣金）。

    仅查询分类和商品基础数据，适用于只需要商品名称、规格、进价和供货商ID的轻量场景。

    Args:
        ids: 商品ID列表

    Returns:
        pd.DataFrame，列：商品id、商品名称、规格、进价、供货商ID

    Raises:
        DatabaseNetworkError: 网络超时或商品ID不存在时抛出
    """
    all_categories,product_data = await asyncio.gather(
          safe_query(get_all_category_orm),
          safe_query(get_products_data_orm_available, ids),
      )
    
    # 传入函数本身
    #all_categories = await safe_query(get_all_category_orm)# 这里不应该为空，为空代表网络差
    if len(all_categories) == 0:
        raise DatabaseNetworkError(message="网络延迟过高，请重试")
    all_categories = pd.DataFrame(all_categories)

    # 传入函数和参数
    #product_data = await safe_query(get_products_data_orm, ids)# 这里不应该为空，为空代表网络差或者输入的id错误
    if len(product_data) == 0:
        raise DatabaseNetworkError(message="网络错误或商品id不正确，请修改后重试")
    product_data = pd.DataFrame(product_data)
    product_data["product_price"] = product_data["product_price"].astype(float)

    # 需要构建商品名称，商品id，品牌，规格，进价，二级分类，供货商ID，供货商最小发货货值，起送件数等信息
    product_data = pd.merge(product_data, all_categories, left_on='category_id', right_on='id', how='left')

    # 合并
    product_data['spec'] = product_data["gui_ge"].astype(str) + product_data["gui_ge_unit"].astype(str) 

    product_data["商品id"] = product_data["product_id"]
    product_data["商品名称"] = product_data["product_name"]
    product_data["规格"] = product_data["spec"]
    product_data["进价"] = product_data["product_price"]
    product_data["供货商ID"] = product_data["supplier_id"]
    
    product_data = product_data[["商品id", "商品名称", "规格", "进价", "供货商ID"]]

    await async_engine.dispose()
    return product_data

async def main():
    try:
        para_main = {"salesman_id":"145",
                    "session_id":"1",
                    "longitude":"117.227",
                    "latitude":"31.820",
                    "type":"salesperson"}

        print("================1=================")
        product_data = await get_product_data_use_ids_comprehensive([847,796],para_main)
        print(product_data)
        print("================1=================")

        print("================2=================")
        product_data = await get_product_data_use_ids_comprehensive_with_commision([847,796],para_main)
        print(product_data)
        print("================2=================")

        print("================3=================")
        product_data = await get_product_data_use_keyword_comprehensive_with_commission("水",para_main)
        print(product_data)
        print("================3=================")

        print("================4=================")
        product_data = await get_product_data_use_ids_rough([847,796])
        print(product_data)
        print("================4=================")

        print("================5=================")
        product_data = await get_product_data_use_category_comprehensive(category_level="2",category="碳酸饮料",para_main=para_main)
        print(product_data)
        print("================5=================")

    except Exception as e:
        print(f'发生错误：{e}')

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
    
