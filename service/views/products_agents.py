from fastapi import HTTPException

from fastapi import Request  # 导入Request（新增）

from db.async_db_operations import get_browse_data_orm
from dto.schemas import HuoQuAgentsRequest
from service.logic import agents_logic
from service.logic.stream_out_demo import llm_stream_generator
from utils.error_code import ErrorCode
from utils.logger import logger
from utils.reply import reply

from fastapi.responses import StreamingResponse

# route
# 分类排序
async def huoqu_recomment_products(request: Request, req: HuoQuAgentsRequest):
    """处理商品排序请求"""
    try:
        logger.info("======按照 分类 进行商品排序=======")
        # 1. 从请求参数中获取数据（已自动校验类型）
        salesman_id = req.salesman_id
        # 业务员经纬度-经度
        salesman_longitude = req.salesman_longitude
        # 业务员经纬度-纬度
        salesman_latitude = req.salesman_latitude
        # 搜索提示词
        keyword = req.keyword

        # 2. 调用排序逻辑（将参数传递给业务层）
        result = await agents_logic.huoqu_generate_products_agent(
            salesman_id=salesman_id,
            salesman_longitude=salesman_longitude,
            salesman_latitude=salesman_latitude,
            keyword=keyword
        )
        # 如果result为空那么就返回错误
        if not result:
            return reply(ErrorCode.INTERNAL_ERROR,"暂无返回数据，请走默认逻辑",data={"products": []})
        # 3. 返回结果
        return reply(data={"products": result})

    except Exception as e:
        logger.error(f"排序失败：{str(e)}")
        raise HTTPException(status_code=500, detail=f"排序失败：{str(e)}")

async def huoya_recomment_products_stream(req: HuoQuAgentsRequest):
    """
    改造后的商品推荐接口（支持流式输出）
    """
    try:
        # 1. 提取请求参数（与你的原有逻辑一致）
        salesman_id = req.salesman_id
        salesman_longitude = req.salesman_longitude
        salesman_latitude = req.salesman_latitude
        keyword = req.keyword

        # 2. 调用封装的流式生成函数
        # 直接返回 StreamingResponse，无需再用普通 reply 函数
        return StreamingResponse(
            llm_stream_generator(
                keyword="介绍下java",
                salesman_id=salesman_id,
                salesman_longitude=salesman_longitude,
                salesman_latitude=salesman_latitude
            ),
            media_type="text/plain; charset=utf-8",  # 解决中文乱码
            headers={"Cache-Control": "no-cache"}  # 禁用缓存，确保流式实时传输
        )

    except Exception as e:
        logger.error(f"商品推荐接口流式调用失败：{str(e)}")
        raise HTTPException(status_code=500, detail=f"排序失败：{str(e)}")
# 根据关键词排序
async def huoya_recomment_products(req: HuoQuAgentsRequest):
    """处理商品排序请求"""
    try:
        # 1. 从请求参数中获取数据（已自动校验类型）
        salesman_id = req.salesman_id
        # 业务员的位置数据
        salesman_longitude = req.salesman_longitude
        salesman_latitude = req.salesman_latitude
        # 搜索关键词
        keyword = req.keyword
        # 对参数进行校验：如果keyword里面有有特殊字符，则返回错误
        # final_response = await huoya_generate_products_agent(keyword="我需要进2000元的日常用品，包含尽可能广泛的商品",
        #                                                      salesman_id=None, salesman_latitude=None,
        #                                                      salesman_longitude=None)

        result = await agents_logic.huoya_generate_products_agent(
            salesman_id=salesman_id,
            salesman_longitude=salesman_longitude,
            salesman_latitude=salesman_latitude,
            keyword=keyword
        )
        # 如果result为空那么就返回错误
        if not result:
            return reply(ErrorCode.INTERNAL_ERROR, "暂无返回数据，请走默认逻辑", data={"products": []})
        # 3. 返回结果
        return reply(data={"products": result})

    except Exception as e:
        logger.error(f"排序失败：{str(e)}")
        raise HTTPException(status_code=500, detail=f"排序失败：{str(e)}")


# 测试接口
async def test(req: HuoQuAgentsRequest):
    """处理商品佣金请求"""
    logger.info("测试接口")
    try:
        # 1. 从请求参数中获取数据（已自动校验类型）
        salesman_id = req.salesman_id
        result = await get_browse_data_orm(salesman_id, 30)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取商品佣金失败：{str(e)}")
    return reply(data={"测试结果": result})