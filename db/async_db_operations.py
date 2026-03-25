import asyncio
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any, Union
from sqlalchemy import update, text
from sqlalchemy.ext.asyncio import AsyncSession
# 初始化数据库（首次运行时调用）
from sqlalchemy.future import select

from model.models import (
    SupplierTargetGmv, PoiInfo
)
from utils.logger import logger
from db.database_async import AsyncSessionLocal, async_engine  # 导入异步会话工厂和引擎

from sqlalchemy import text, tuple_
# 1、获取该售货员最近几天的浏览记录）
async def get_browse_data_orm(salesman_id: str, day_num: int, db_session: Optional[AsyncSession] = None):
    """
    获取浏览记录
    :param salesman_id: 业务员ID
    :param day_num: 天数
    :param db_session: 可选的数据库会话，如果提供则使用共享会话，否则创建新会话
    """

    async with AsyncSessionLocal() as db:
        days_ago = datetime.now() - timedelta(days=day_num)
        raw_sql = text("""
                        select *
                        from eb_browse_record
                        where date(create_time) > :days_ago_value
                       """)
        result = await db.execute(
            raw_sql,
            {"salesman_id_value": salesman_id,
             "days_ago_value": days_ago.date()
             }

        )
        browse_list = [dict(row) for row in result.mappings()]
        return browse_list


# 2、获取该售货员最近几天的收藏记录
async def get_collect_data_orm(salesman_id: str, day_num: int, db_session: Optional[AsyncSession] = None):

    async with AsyncSessionLocal() as db:
        days_ago = datetime.now() - timedelta(days=day_num)
        raw_sql = text("""
                        select uid as salesman_id,
                        product_id
                        from eb_product_relation
                        where date(create_time) > :days_ago_value
                       """)
        result = await db.execute(
            raw_sql,
            {"salesman_id_value": salesman_id,
             "days_ago_value": days_ago.date()
             }

        )
        browse_list = [dict(row) for row in result.mappings()]
        return browse_list


# 3、获取某一业务员的订单记录 todo 可优化点添加每一个的订单的统计数量
async def get_salesman_order_data_orm(salesman_id: str, day_num: int, db_session: Optional[AsyncSession] = None):
    async with AsyncSessionLocal() as db:
        days_ago = datetime.now() - timedelta(days=day_num)
        raw_sql = text("""
                        select eb_order.uid as salesman_id , eb_order_detail.product_id as product_id, eb_order_detail.product_name
                        from eb_order
                        left join eb_order_detail on eb_order.order_no = eb_order_detail.order_no
                        where eb_order.uid = :salesman_id_value and date(eb_order.create_time) > :days_ago_value
                       """)
        result = await db.execute(
            raw_sql,
            {"salesman_id_value": salesman_id,
             "days_ago_value": days_ago.date()
             }

        )
        gmv_list = [dict(row) for row in result.mappings()]
        return gmv_list


# 根据类别id 获取该类别的详情数据
async def get_category_detail_data_orm(category_ids: List[str], db_session: Optional[AsyncSession] = None):
    if db_session:
        db = db_session
        should_close = False
    else:
        db = AsyncSessionLocal()
        should_close = True

    try:
        raw_sql = text("""
                        
                            select id, pid as parents_id, name as category_name, level
                            from eb_product_category
                            where id in :category_ids_value

                              """)
        result = await db.execute(
            raw_sql,
             {"category_ids_value": category_ids}
        )
        category_records = [dict(row) for row in result.mappings()]
        return category_records
    finally:
        if should_close:
            await db.close()


# 6、获取过去x天所有的退款订单记录
async def get_recent_refund_data_orm(day_num: int, db_session: Optional[AsyncSession] = None):
    if db_session:
        db = db_session
        should_close = False
    else:
        db = AsyncSessionLocal()
        should_close = True

    try:
        days_ago = datetime.now() - timedelta(days=day_num)
        raw_sql = text("""
                          select o.refund_order_no as refund_order_no,
                               o.mer_id          as supplier_id,
                               o.uid             as salesman_id,
                               info.product_id   as product_id,
                               sum(info.apply_refund_num) as apply_refund_num ,
                               sum(info.refund_price) as refund_price
                        from eb_refund_order as o
                                 left join eb_refund_order_info as info
                                           on o.refund_order_no = info.refund_order_no
                        
                        where date(o.create_time) > :days_ago_value
                            and refund_status = '1'                      
                        group by o.refund_order_no, o.mer_id, o.uid, info.product_id

                              """)
        result = await db.execute(
            raw_sql,
            {
                "days_ago_value": days_ago.date()
            }
        )
        refund_records = [dict(row) for row in result.mappings()]
        return refund_records
    finally:
        if should_close:
            await db.close()


# 7、获取某一业务员的购物车记录
async def get_salesman_cart_data_orm(salesman_id: str, day_num, db_session: Optional[AsyncSession] = None):
    if db_session:
        db = db_session
        should_close = False
    else:
        db = AsyncSessionLocal()
        should_close = True

    try:
        days_ago = datetime.now() - timedelta(days=day_num)
        raw_sql = text("""
                                  select product_id,
                                        cart_num,
                                        mer_id as supplier_id
    
                                from eb_cart 
                                where date(create_time) > :days_ago_value
                                    and status = 1  
                                    and uid = :salesman_id_value                    
                                      """)
        result = await db.execute(
            raw_sql,
            {
                "days_ago_value": days_ago.date(),
                "salesman_id_value": salesman_id
            }

        )
        cart_records = [dict(row) for row in result.mappings()]
        return cart_records
    finally:
        if should_close:
            await db.close()

# 8、获取所有的商品信息
async def get_all_goods_data_orm(db_session: Optional[AsyncSession] = None):
    if db_session:
        db = db_session
        should_close = False
    else:
        db = AsyncSessionLocal()
        should_close = True

    try:
        raw_sql = text("""
                              -- 查询所有展示中且审核状态为1或3的商品
                            select
                              id,
                              mer_id as supplier_id,  -- 供应商ID（原商户ID别名）
                              name as product_name,   -- 商品名称
                              price as product_price,
                              IFNULL(commission_cap / 100, 0) as top_commission,
                              category_id             -- 商品分类ID
                            from eb_product
                            where
                              is_show = 1  -- 只查询展示状态的商品（1=展示，0=隐藏）
                              and audit_status in (0, 2)
                              and is_del != 1;
                                
                                      """)
        result = await db.execute(
            raw_sql
        )
        goods = [dict(row) for row in result.mappings()]
        return goods
    finally:
        if should_close:
            await db.close()


# 9、获取某一预设poi数据
async def get_poi_record_orm(poi_id):
    async with AsyncSessionLocal() as db:
        result = await db.scalars(
            select(PoiInfo)
            .filter(PoiInfo.id == poi_id)
        )
        poi_record = result.all()
        return poi_record


# 10、获取所有供应商在过去的多少天总共产生的退款总金额
async def get_all_supplier_total_refund_data_orm(day_num: int):
    days_ago = datetime.now() - timedelta(days=day_num)
    async with AsyncSessionLocal() as db:
        raw_sql = text("""
                        select mer_id as supplier_id, sum(o.merchant_refund_price) as total_refund
                            from eb_refund_order o
                        where date(create_time) > :days_ago_value
                        group by mer_id
                       """)
        result = await db.execute(
            raw_sql,
            {
                "days_ago_value": days_ago.date()
            }
        )
        gmv_list = [dict(row) for row in result.mappings()]
        return gmv_list


# 11、获取所有供应商在过去的多少天总共产生订单总金额
async def get_all_supplier_order_total_data_orm(day_num: int):
    days_ago = datetime.now() - timedelta(days=day_num)

    async with AsyncSessionLocal() as db:
        raw_sql = text("""
                           SELECT 
                               mer_id as supplier_id,
                               SUM(total_price) AS total_order_amout
                           FROM eb_order
                            where date(create_time) > :days_ago_value
                           GROUP BY supplier_id;
                       """)
        result = await db.execute(
            raw_sql,
            {
                "days_ago_value": days_ago.date()
            }
        )
        gmv_list = [dict(row) for row in result.mappings()]
        return gmv_list


# 12 获取所有业务员ID
async def get_all_salesman_ids_orm():
    async with AsyncSessionLocal() as db:
        raw_sql = text("""
                           SELECT 
                                id as supplier_id
                           FROM eb_user
                           where is_logoff != 1
                       """)
        result = await db.execute(
            raw_sql
        )
        supplier_id_list = [dict(row) for row in result.mappings()]
        return supplier_id_list


# 13、获取所有商品所属类别
async def get_all_category_orm() -> List[int]:
    async with AsyncSessionLocal() as db:
        raw_sql = text("""
                           SELECT id, pid as parent_id,
                                level,
                                name as category_name
                           FROM wzb_product_category
                           where is_del != 1
                           and is_show = 1 
                           and app_is_show = 1
                       """)
        result = await db.execute(
            raw_sql
        )
        supplier_id_list = [dict(row) for row in result.mappings()]
        return supplier_id_list




# 14 获取所有聚类分类ID（cluster_num）
async def get_all_cluster_ids_orm() -> List[int]:
    """
    从数据库中查询所有的聚类分类ID（cluster_num）
    从 product_cluster 表中查询当天启用的分类ID作为 cluster_num
    （如果后续有专门的聚类表，可以修改此函数）
    """
    async with AsyncSessionLocal() as db:
        try:
            raw_sql = text("""
                       SELECT 
                        product_id,
                           cluster_num
                       FROM product_cluster
                       GROUP BY product_id, cluster_num;  -- 去重，确保每个cluster_num只返回一次
                   """)

            # 执行SQL：传入当前日期参数
            result = await db.execute(
                raw_sql,
                {"today": datetime.now().date()}  # 日期格式自动适配SQL的DATE类型
            )

            result_data = [dict(row) for row in result.mappings()]
            # 关键：解析结果（SQLAlchemy异步执行后返回 Result 对象）
            # 方式1：使用 scalars() 获取单个字段的所有值（推荐，因为只查询了cluster_num一个字段）
            # cluster_ids = result.scalars().all()  # 返回 list[int]，自动过滤NULL值

            # 方式2：如果需要兼容旧版本或多字段场景，可使用 fetchall()（等价效果）
            # cluster_ids = [row[0] for row in result.fetchall() if row[0] is not None]
            # logger.info(f"查询到当天有效聚类分类ID共 {len(cluster_ids)} 个")

            return result_data  # 直接返回int列表

        except Exception as e:
            logger.error(f"查询聚类分类ID失败：{str(e)}")
            return []


# 15 获取所有商品过去七天所有的销量以及金额
async def get_product_sale_data_orm(day_num: int):
    days_ago = datetime.now() - timedelta(days=day_num)
    async with AsyncSessionLocal() as db:
        try:
            raw_sql = text("""
                          SELECT
                                product_id,
                                SUM(pay_num) AS total_quantity,
                                SUM(pay_price) AS total_amount
                            FROM eb_order_detail
                            WHERE create_time > :today_value
                            GROUP BY product_id;
                   """)

            result = await db.execute(
                raw_sql,
                {"today_value": days_ago.date()}  # 日期格式自动适配SQL的DATE类型
            )
            product_sale_record = [dict(row) for row in result.mappings()]
            return product_sale_record

        except Exception as e:
            logger.error(f"数据查询失败: {str(e)}")
            return []


# 16 获取最近七天所有商品的退货量
async def get_good_refund_record_orm(day_num: int):
    days_ago = datetime.now() - timedelta(days=day_num)
    async with AsyncSessionLocal() as db:
        try:
            raw_sql = text("""
                             SELECT
                                   product_id,
                                   SUM(pay_num) AS total_quantity,
                                   SUM(pay_price) AS total_amount
                               FROM eb_refund_order_info

                               WHERE create_time > :today_value
                               GROUP BY product_id;
                      """)

            result = await db.execute(
                raw_sql,
                {"today_value": days_ago.date()}  # 日期格式自动适配SQL的DATE类型
            )
            product_refund_record = [dict(row) for row in result.mappings()]
            return product_refund_record

        except Exception as e:
            logger.error(f"数据查询失败: {str(e)}")
            return []


# 17、todo 获取新增的商品信息update_time 还是 created_time 还是 update_time
async def get_product_record_orm():
    """
    获取新增的商品信息
    从 product_info 表中查询新增的商品信息
    """
    async with AsyncSessionLocal() as db:
        try:
            raw_sql = text("""
                            SELECT 
                                id as product_id,
                                 price as product_price,
                                 IFNULL(commission_cap / 100, 0) as top_commission,
                                name as product_name
                            FROM eb_product
                            -- 前一日的完整时间范围：前一日00:00:00 ~ 当日00:00:00（左闭右开）
                            WHERE update_time >= CURDATE() - INTERVAL 1 DAY  -- 前一日00:00:00
                              AND update_time < CURDATE()                   -- 当日00:00:00（不含）
                              and is_del != 1;
                              

                     """)

            # 执行SQL：传入当前日期参数
            result = await db.execute(
                raw_sql
            )
            result_data = [dict(row) for row in result.mappings()]
            return result_data
        except Exception as e:
            logger.error(f"查询新增商品信息失败：{str(e)}")
            return []


# 18、根据关键词列表搜索对应的商品
async def get_products_by_keywords_orm(keywords: List[str]) -> List[Dict[str, Any]]:
    """
    安全的关键词模糊匹配查询（无SQL注入风险）
    使用LIKE模糊匹配，匹配name包含任一关键词的商品
    """
    if not keywords:
        return []

    async with AsyncSessionLocal() as db:
        try:
            # 1. 构建参数占位符和条件（仅占位符，不拼接实际值）
            placeholders = [f":kw_{i}" for i in range(len(keywords))]
            where_clause = " OR ".join([f"name LIKE {p}" for p in placeholders])

            # 2. 构建SQL（仅包含占位符，无任何用户输入拼接）
            raw_sql = text(f"""
                SELECT id as product_id, name AS product_name, price as product_price,IFNULL(commission_cap / 100, 0) as top_commission,mer_id As supplier_id
                FROM eb_product
                WHERE {where_clause}
                              and is_del != 1
                              and is_show = 1 ;
                
            """)

            # 3. 构建参数字典（关键词+通配符，由驱动安全转义）
            params = {f"kw_{i}": f"%{kw}%" for i, kw in enumerate(keywords)}

            # 4. 执行查询（参数与SQL分离，驱动自动转义）
            result = await db.execute(raw_sql, params)
            return [dict(row) for row in result.mappings()]

        except Exception as e:
            print(f"查询失败: {str(e)}")
            return []


# 19、 获取预排序结果
async def get_pre_sort_keyword_orm(obj_id, tag):
    """
        获取新增的商品信息
        从 product_info 表中查询新增的商品信息
        """
    async with AsyncSessionLocal() as db:
        try:
            raw_sql = text("""
                                SELECT 
                                    saleman_or_category_id, pre_sort_result,tag,stat_day
                                FROM saleman_category_pre_sort
                                -- 前一日的完整时间范围：前一日00:00:00 ~ 当日00:00:00（左闭右开）
                                WHERE 
                                       DATE(stat_day) = CURDATE() - INTERVAL 1 DAY  -- 前一日00:00:00
                                        And saleman_or_category_id= :saleman_or_category_id_value
                                        And tag = :tag_value
                         """)

            # 执行SQL：传入当前日期参数
            result = await db.execute(
                raw_sql,
                {
                    "saleman_or_category_id_value": obj_id,
                    "tag_value": tag
                }
            )
            result_data = [dict(row) for row in result.mappings()]
            return result_data
        except Exception as e:
            logger.error(f"查询新增商品信息失败：{str(e)}")
            return []

#20. 获取品牌表
async def get_all_brand_orm() -> List[int]:
    async with AsyncSessionLocal() as db:
        raw_sql = text("""
                           SELECT id as id,
                                name as name
                           FROM wzb_product_brand
                           where is_del != 1
                           and is_show = 1 
                       """)
        result = await db.execute(
            raw_sql
        )
        brand_id_list = [dict(row) for row in result.mappings()]
        return brand_id_list

# 21 传入一个业务员id获取其所归属的供货商id
async def get_supplier_of_salesman_orm(salesman_id, db_session: Optional[AsyncSession] = None):
    async with AsyncSessionLocal() as db:
        try:
            raw_sql = text("""
                SELECT 
                    bind_mer_id as mer_id  -- 或者 supplier_id，根据你的实际字段名
                FROM wzb_user  -- 或其他员工表
                WHERE 
                    id = :salesman_id  -- 如果是单个ID用 = ，多个用 IN
                    AND register_type = 'salesperson'  -- 单引号
            """)
            
            result = await db.execute(
                raw_sql,
                {
                    "salesman_id": salesman_id
                }
            )
            supplier_data = [dict(row) for row in result.mappings()]
            return supplier_data
        except Exception as e:
            logger.error(f"查询供货商信息失败：{str(e)}")
            return []

# 22 获取各供应商的三方起运额
async def get_supplier_third_party_shipping_amount_orm(db_session: Optional[AsyncSession] = None):
    async with AsyncSessionLocal() as db:
        try:
            raw_sql = text("""
                SELECT 
                    id as supplier_id,
                    shipment_amount_three as third_party_shipping_amount
                FROM wzb_merchant
                WHERE shipment_amount_three IS NOT NULL  -- 可选：过滤空值
            """)
            
            result = await db.execute(raw_sql)
            supplier_data = [dict(row) for row in result.mappings()]
            return supplier_data
        except Exception as e:
            logger.error(f"查询供货商三方起运额失败：{str(e)}")
            return []

# 23 获取指定天数内的指定业务员的订单的粗略信息
async def get_recent_orders_of_salesman(
    days_limit: int, 
    salesman_id: int,
    db_session: Optional[AsyncSession] = None
) -> List[Dict[str, Any]]:
    """
    获取指定天数内指定业务员的订单信息
    
    Args:
        days_limit: 天数限制，获取最近多少天的数据
        salesman_id: 业务员ID
        db_session: 可选的数据库会话，如果不提供则创建新会话
    
    Returns:
        包含粗略信息的字典列表
    """
    # 计算开始日期
    end_date = datetime.now()
    start_date = end_date - timedelta(days=days_limit)
    
    async def _execute_query(session: AsyncSession):
        try:
            raw_sql = text("""
                SELECT 
                    order_no as order_no,
                    create_time as create_time,
                    status as status,
                    cancel_status as cancel_status,
                    after_sales_status as after_sales_status,
                    uid as uid
                FROM wzb_order
                WHERE create_time >= :start_date_param
                  AND create_time <= :end_date_param
                  AND uid = :salesman_id_param
            """)
            
            result = await session.execute(
                raw_sql,
                {
                    "start_date_param": start_date,
                    "end_date_param": end_date,
                    "salesman_id_param": salesman_id
                }
            )
            
            order_data = [dict(row) for row in result.mappings()]
            return order_data
            
        except Exception as e:
            logger.error(f"查询业务员订单位置信息失败：{str(e)}")
            return []
    

    if db_session:
        return await _execute_query(db_session)
    else:
        async with AsyncSessionLocal() as session:
            return await _execute_query(session)

# 23.1 获取指定天数内的指定业务员的订单细节
async def get_recent_orders_detail_of_salesman(
    days_limit: int, 
    salesman_id: int,
    db_session: Optional[AsyncSession] = None
) -> List[Dict[str, Any]]:
    """
    获取指定天数内指定业务员的订单详细信息
    
    Args:
        days_limit: 天数限制，获取最近多少天的数据
        salesman_id: 业务员ID
        db_session: 可选的数据库会话，如果不提供则创建新会话
    
    Returns:
        包含订单详细信息的字典列表
    """
    # 计算开始日期
    end_date = datetime.now()
    start_date = end_date - timedelta(days=days_limit)
    
    async def _execute_query(session: AsyncSession):
        try:
            raw_sql = text("""
                SELECT 
                    order_no as order_no,
                    product_name as product_name,
                    price as price,
                    pay_num as pay_num,
                    pay_price as pay_price,
                    uid as uid
                FROM wzb_order_detail
                WHERE create_time >= :start_date_param
                  AND create_time <= :end_date_param
                  AND uid = :salesman_id_param
            """)
            
            result = await session.execute(
                raw_sql,
                {
                    "start_date_param": start_date,
                    "end_date_param": end_date,
                    "salesman_id_param": salesman_id
                }
            )
            
            order_data = [dict(row) for row in result.mappings()]
            return order_data
            
        except Exception as e:
            logger.error(f"查询业务员订单详细信息失败：{str(e)}")
            return []
    

    if db_session:
        return await _execute_query(db_session)
    else:
        async with AsyncSessionLocal() as session:
            return await _execute_query(session)

# 24.1 获取业务员信息
async def get_salesman_info_orm(salesman_id):
    async with AsyncSessionLocal() as db:
        try:
            raw_sql = text("""
                               SELECT 
                                id as salesman_id,
                                real_name as salesman_name,
                                phone as salesman_phone,
                                province as province,
                                city as city,
                                district as distract
                            FROM wzb_user
                            WHERE 
                                id = :salesman_id_value
                        """)
            result = await db.execute(
                raw_sql,
                {
                    "salesman_id_value": salesman_id
                }
            )
            result_data = [dict(row) for row in result.mappings()]
            return result_data
        except Exception as e:
            logger.error(f"查询业务员信息失败：{str(e)}")
            return []

# 24.2 将获取的业务员信息的地理位置拼接起来
async def get_salesman_region_orm(salesman_id):
    # get_salesman_info_orm
    target_region_json = []
    salesman_info = await get_salesman_info_orm(salesman_id)
    # salesman_info 中的province city distract 只要不是空就将其拼接成一个list
    if salesman_info[0]['province'] != '':
        target_region_json.append(salesman_info[0]['province'])
    if salesman_info[0]['city'] != '':
        target_region_json.append(salesman_info[0]['city'])
    if salesman_info[0]['distract'] != '':
        target_region_json.append(salesman_info[0]['distract'])
    return target_region_json


# 25 获取指定商品过去指定天数的销量以及金额
async def get_product_sale_data_orm(
    product_ids: Optional[Union[List[int], int]] = None,
    day_num: int = 7
):
    """
    获取指定商品过去指定天数的销量以及金额
    
    Parameters:
    -----------
    product_ids : Optional[Union[List[int], int]]
        商品ID列表或单个商品ID，如果为None则获取所有商品
    day_num : int
        查询过去多少天的数据，默认为7天
    
    Returns:
    --------
    List[Dict]: 包含商品销售数据的字典列表
    """
    days_ago = datetime.now() - timedelta(days=day_num)
    
    async with AsyncSessionLocal() as db:
        try:
            # 基础SQL
            sql_template = """
                SELECT
                    product_id,
                    SUM(pay_num) AS total_quantity,
                    SUM(pay_price) AS total_amount
                FROM wzb_order_detail
                WHERE create_time > :today_value
                {product_filter}
                GROUP BY product_id
            """
            
            # 构建查询参数
            params = {"today_value": days_ago.date()}
            
            # 根据是否传入product_ids构建不同的查询条件
            if product_ids is None:
                # 获取所有商品
                sql = sql_template.format(product_filter="")
            else:
                # 处理单个ID或多个ID
                if isinstance(product_ids, int):
                    product_ids = [product_ids]
                
                # 构建IN条件
                placeholders = ", ".join([f":product_id_{i}" for i in range(len(product_ids))])
                product_filter = f"AND product_id IN ({placeholders})"
                
                # 添加商品ID参数
                for i, pid in enumerate(product_ids):
                    params[f"product_id_{i}"] = pid
                
                sql = sql_template.format(product_filter=product_filter)
            
            raw_sql = text(sql)
            
            result = await db.execute(raw_sql, params)
            product_sale_record = [dict(row) for row in result.mappings()]
            return product_sale_record

        except Exception as e:
            logger.error(f"get_product_sale_data_orm error: {str(e)}")
            return []

##########################################################################################################

# 计算佣金专用的函数
# 1.1 传入一个商品id的列表获取对应的商品信息
async def get_products_data_orm(product_ids, db_session: Optional[AsyncSession] = None):
    async with AsyncSessionLocal() as db:
        try:
            raw_sql = text("""
                                SELECT 
                                    id as product_id,
                                    name as product_name,
                                     price as product_price,
                                     IFNULL(commission_cap / 100, 0) as top_commission,
                                    mer_id as supplier_id,
                                    category_id as category_id,
                                    brand_id as brand_id,
                                    gui_ge as gui_ge,
                                    gui_ge_unit as gui_ge_unit,
                                    stock as stock,
                                    minimum_order as minimum_order
                                FROM wzb_product
                                WHERE 
                                       id in :product_ids_value
                                       and is_show = 1 
                              and is_del != 1;
                                       
                         """)
            # 执行SQL：传入当前日期参数

            result = await db.execute(
                raw_sql,
                {
                    "product_ids_value": product_ids
                }
            )
            product_data = [dict(row) for row in result.mappings()]

            return product_data
        except Exception as e:
            logger.error(f"查询商品信息失败：{str(e)}")
            return []




# 1.2 传入商品id，传出真正可以售卖的商品
async def get_products_data_orm_available(product_ids, db_session: Optional[AsyncSession] = None):
    async with AsyncSessionLocal() as db:
        try:
            raw_sql = text("""
                                SELECT 
    id as product_id,
    name as product_name,
    price as product_price,
    IFNULL(commission_cap / 100, 0) as top_commission,
    mer_id as supplier_id,
    category_id as category_id,
    brand_id as brand_id,
    gui_ge as gui_ge,
    gui_ge_unit as gui_ge_unit,
    stock as stock,
    minimum_order as minimum_order
FROM wzb_product
WHERE 
    id in :product_ids_value
    AND audit_status IN (0, 2)
    AND is_del = 0
    AND is_recycle = 0
    AND is_show = 1
    AND stock >= minimum_order   
                         """)
            # 执行SQL：传入当前日期参数

            result = await db.execute(
                raw_sql,
                {
                    "product_ids_value": product_ids
                }
            )
            product_data = [dict(row) for row in result.mappings()]

            return product_data
        except Exception as e:
            logger.error(f"查询商品信息失败：{str(e)}")
            return []
        

# 1.3 传入商品id，传出真正可以售卖的商品的地理位置信息
async def get_products_data_orm_region_info(product_ids, db_session: Optional[AsyncSession] = None):
    async with AsyncSessionLocal() as db:
        try:
            raw_sql = text("""
                SELECT 
    id as id, 
    name as name, 
    region_name as region_name
FROM wzb_product
WHERE 
    id in :product_ids_value
    AND audit_status IN (0, 2)
    AND is_del = 0
    AND is_recycle = 0
    AND is_show = 1
    AND stock >= minimum_order
    AND (parent_id = 0 OR parent_id IS NULL)
            """)
            
            result = await db.execute(
                raw_sql,
                {"product_ids_value": product_ids}
            )
            return [dict(row) for row in result.mappings()]
        except Exception as e:
            logger.error(f"get_products_data_orm_simple error: {str(e)}")
            return []


# 2、获取所有供应商当日的期望gmv和目前已完成的GMV信息
async def get_supplier_today_gmv_data_orm(db_session: Optional[AsyncSession] = None):
    if db_session:
        db = db_session
        should_close = False
    else:
        db = AsyncSessionLocal()
        should_close = True

    try:
        # 获取当天的日期
        today = datetime.now().date()
        result = await db.scalars(
            select(SupplierTargetGmv)
            .filter(
                SupplierTargetGmv.target_date == today
            )
        )
        supplier_today_gmv_record = result.all()
        gmv_data = [item.to_dict() for item in supplier_today_gmv_record]
        return gmv_data
    finally:
        if should_close:
            await db.close()


# 3、获取供应商当日任意一个POI的GMV
async def get_supplier_today_poi_gmv_data_orm(db_session: Optional[AsyncSession] = None):
    """
    执行原生SQL，获取供应商当日（区域+供应商）维度的GMV汇总
    SQL逻辑：按所属区域+供应商分组，统计当天支付订单的金额总和
    """
    if db_session:
        db = db_session
        should_close = False
    else:
        db = AsyncSessionLocal()
        should_close = True

    try:
        # 1. 定义原生SQL（直接复用之前的SQL，用 :today 作为参数占位符，避免SQL注入）
        raw_sql = text("""
          
                SELECT
                order_belong_area.belong_region as belong_region,
                mer_id              as supplier_id,
                SUM(pay_price) AS total_order_amount
            FROM eb_order
            JOIN order_belong_area on eb_order.order_no = order_belong_area.order_no
            WHERE DATE(eb_order.create_time)  = :today  -- 占位符:today，后续传参替换
            GROUP BY order_belong_area.belong_region, eb_order.mer_id;
        """)

        # 2. 执行SQL：传入参数（today为当前日期），fetchall()获取所有结果
        result = await db.execute(
            raw_sql,
            {"today": datetime.now().date()}  # 传参：用当前日期替换占位符，自动适配日期格式
        )

        # 3. 处理结果：转换为字典列表（方便后续使用，key对应字段名）
        gmv_list = [dict(row) for row in result.mappings()]

        return gmv_list
    finally:
        if should_close:
            await db.close()


# 4、获取所有预设的poi点
async def get_all_poi_data_orm():
    async with AsyncSessionLocal() as db:
        result = await db.scalars(select(PoiInfo))
        parsed_list = [record.to_dict() for record in result]
        return parsed_list



#################################### 定时维护的数据

# 1、获取所有需要待分类的商品id(昨天全天新增的商品)
async def get_cluster_product_ids_orm():
    async with AsyncSessionLocal() as db:
        try:
            raw_sql = text("""
                                  SELECT 
                                      id as product_id,
                                      name as product_name
                                  FROM eb_product
                                  WHERE  create_time >= CURDATE() - INTERVAL 1 DAY  -- 前一日00:00:00
                                AND create_time < CURDATE()    
                                and is_show = 1  -- 只查询展示状态的商品（1=展示，0=隐藏）
                                and audit_status in (0, 2)
                              and is_del != 1;
                                
                                         
                           """)

            # 执行SQL：传入当前日期参数
            result = await db.execute(
                raw_sql
            )
            product_data = [dict(row) for row in result.mappings()]
            return product_data
        except Exception as e:
            logger.error(f"查询商品信息失败：{str(e)}")
            return []


# 额外：异步更新供应商目标 GMV（对应原同步的 update_supplier_target_gmv_orm）
async def update_supplier_target_gmv_async(supplier_id: str, amount: float, today: datetime.date):
    async with AsyncSessionLocal() as db:
        try:
            # 异步更新：使用 update() 构造器（而非 select().update()）
            update_stmt = update(SupplierTargetGmv).where(
                SupplierTargetGmv.supplier_id == supplier_id,
                SupplierTargetGmv.target_date == today
            ).values(
                # 自增逻辑：finished_gmv = finished_gmv + amount
                finished_gmv=SupplierTargetGmv.finished_gmv + amount
            )

            # 执行更新语句
            result = await db.execute(update_stmt)
            await db.commit()  # 异步提交事务

            if result.rowcount > 0:
                return True, f"更新成功，共更新 {result.rowcount} 条记录"
            else:
                warning_msg = f"未找到匹配记录来更新供应商 {supplier_id} 在 {today} 的GMV，金额 {amount}"
                logger.warning(warning_msg)
                return False, "未找到匹配的记录，更新失败"
        except Exception as e:
            await db.rollback()  # 异步回滚
            error_msg = f"更新供应商 {supplier_id} 在 {today} 的GMV失败，金额 {amount}。错误: {str(e)}"
            logger.error(error_msg, exc_info=True)
            return False, f"更新失败：{str(e)}"


# 2、获取所有供应商的最小起运金额
async def get_all_supplier_min_gmv_orm():
    async with AsyncSessionLocal() as db:
        try:
            raw_sql = text("""
                                  SELECT 
                                      id as supplier_id,
                                      shipment_amount,
                                      shipment_amount_three
                                  FROM eb_merchant
                                  WHERE is_del != 1  
                               ;


                           """)

            # 执行SQL：传入当前日期参数
            result = await db.execute(
                raw_sql
            )
            supplier_data = [dict(row) for row in result.mappings()]
            return supplier_data
        except Exception as e:
            logger.error(f"查询商品信息失败：{str(e)}")
            return []


if __name__ == '__main__':
    async def main():
        # 3、获取某一业务员的订单记录 todo 可优化点添加每一个的订单的统计数量
        gmv_list = await get_salesman_order_data_orm("1", 1117)
        logger.info(gmv_list)
        # 6、获取过去x天所有的退款订单记录
        refund_list = await get_recent_refund_data_orm(1111, None)
        logger.info(refund_list)
        # 7、获取某一业务员的购物车记录
        cart_list = await get_salesman_cart_data_orm(58, 1111, None)
        logger.info(cart_list)
        # 8、查询所有可以展示出来的商品
        all_product = await get_all_goods_data_orm()
        logger.info(all_product)

        #  10、获取所有供应商在过去的多少天总共产生的退款总金额
        all_supplier_refund = await get_all_supplier_total_refund_data_orm(100)
        logger.info(all_supplier_refund)
        # 11、 获取所有供应商在过去的多少天总共产生订单总金额
        all_supplier_order = await get_all_supplier_order_total_data_orm(100)
        logger.info(all_supplier_order)
        # 12 获取所有业务员ID
        all_salesman_id = await get_all_salesman_ids_orm()
        logger.info(all_salesman_id)
        # 13、获取所有商品所属类别的分类id
        all_category_id = await get_all_category_orm()
        logger.info(all_category_id)

        # 15 获取所有商品过去七天所有的销量以及金额
        product_sale_record = await get_product_sale_data_orm(800)
        logger.info(product_sale_record)

        # ////////////////////////////
        # 1 根据商品id获取商品数据
        product_ids = [177, '178', 179, 180]
        all_product = await get_products_data_orm(product_ids)
        logger.info(all_product)

        # 3、获取供应商当日任意一个POI的GMV
        poi_gmv = await get_supplier_today_poi_gmv_data_orm()
        logger.info(poi_gmv)
        # ##########################
        # 获取所有需要预先设置分类的且created_at 时间大于昨天的 所有商品i

        will_cluster_product_data = await get_cluster_product_ids_orm()
        logger.info("待分类的商品")
        logger.info(will_cluster_product_data)

        # 在脚本结束前显式关闭引擎，避免事件循环关闭后连接析构时报错
        await async_engine.dispose()


    asyncio.run(main())
