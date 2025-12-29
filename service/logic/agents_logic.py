from db.async_db_operations import get_recent_refund_data_orm, get_all_poi_data_orm
from utils.logger import logger


# 货呀智能体
async def huoya_generate_products_agent(salesman_id, salesman_longitude, salesman_latitude, keyword):
    return None


# 货渠智能体
async def huoqu_generate_products_agent(salesman_id, salesman_longitude, salesman_latitude, keyword):

    data = await get_all_poi_data_orm()
    logger.info(data)

    return data