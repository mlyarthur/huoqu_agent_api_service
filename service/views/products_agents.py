from fastapi import HTTPException

from fastapi import Request  # 导入Request（新增）

from db.async_db_operations import get_browse_data_orm
from dto.schemas import HuoQuAgentsRequest
from service.logic import agents_logic, agents_logic_stream
from service.logic.stream_out_demo import llm_stream_generator
from utils.error_code import ErrorCode
from utils.logger import logger
from utils.reply import reply

from fastapi.responses import StreamingResponse

# route
async def huoqu_recomment_products(request: Request, req: HuoQuAgentsRequest):
    """处理商品排序请求"""
    try:
        logger.info("======按照 分类 进行商品排序=======")
        # 1. 从请求参数中获取数据（已自动校验类型）
        salesman_id = req.salesman_id
        # 搜索提示词
        keyword = req.keyword

        # 2. 调用排序逻辑（将参数传递给业务层）
        result = await agents_logic.huoqu_generate_products_agent(
            salesman_id=salesman_id,
            keyword=keyword
        )
        # 如果result为空那么就返回错误
        if not result:
            return reply(ErrorCode.INTERNAL_ERROR,"暂无返回数据，请走默认逻辑",data={"agent_result": []})
        # 3. 返回结果
        return reply(data={"agent_result": result})

    except Exception as e:
        logger.error(f"排序失败：{str(e)}")
        raise HTTPException(status_code=500, detail=f"排序失败：{str(e)}")


# 流式输出
async def huoya_recommend_products_stream(req: HuoQuAgentsRequest):
    try:
        # 1. 从请求参数中获取数据（已自动校验类型）
        salesman_id = req.salesman_id
        # 搜索关键词
        keyword = req.keyword
        return StreamingResponse(
            agents_logic_stream.huoya_generate_products_agent(
                keyword=keyword,
                salesman_id=salesman_id
            ),
            media_type="text/plain; charset=utf-8",  # 解决中文乱码
            headers={"Cache-Control": "no-cache"}  # 禁用缓存，确保流式实时传输
        )

    except Exception as e:
        logger.error(f"排序失败：{str(e)}")
        raise HTTPException(status_code=500, detail=f"排序失败：{str(e)}")

async def huoqu_recommend_products_stream(req: HuoQuAgentsRequest):
    """
    ===================== 货渠智能推荐接口（流式输出） =====================
    路由: POST /agents/huoqu_product_recommend

    整体流程:
      1. 接收前端请求参数（业务员ID + 用户输入关键词）
      2. 调用 agents_logic_stream.huoqu_generate_products_agent() 异步生成器
         -> 内部流程: 位置变动检测 -> Agent初始化 -> 意图识别 -> 工具调用循环(查数据库) -> 方案生成
         -> 每个阶段通过 yield 返回 JSON 字符串，前端可实时展示进度
      3. 以 StreamingResponse 包装，实现 SSE 风格的流式推送

    返回格式: 每次 yield 一个 JSON 字符串，结构为:
      {"code":200, "msg":"ok", "data":{"reasoning":{"role":"1","result":"...","stage":"1-4"}, "product":[...]}}
      stage: 1=思考中, 2=工具调用中, 3=订单方案生成完成, 4=文本回答完成
    =====================================================================
    """
    try:
        # ---- 模块1: 参数提取 ----
        # 从 Pydantic 校验后的请求体中取出业务员ID和用户输入的关键词/需求描述
        salesman_id = req.salesman_id
        keyword = req.keyword

        # ---- 模块2: 构建流式响应 ----
        # agents_logic_stream.huoqu_generate_products_agent() 是一个 async generator，
        # 内部会经历: 意图识别 -> 多轮工具调用(查询商品数据库) -> 生成推荐方案
        # 每个阶段 yield 一个 JSON 字符串，StreamingResponse 会逐条推送给前端
        return StreamingResponse(
            agents_logic_stream.huoqu_generate_products_agent(
                keyword=keyword,
                salesman_id=salesman_id
            ),
            media_type="text/plain; charset=utf-8",  # 解决中文乱码
            headers={"Cache-Control": "no-cache"}  # 禁用缓存，确保流式实时传输
        )

    except Exception as e:
        logger.error(f"排序失败：{str(e)}")
        raise HTTPException(status_code=500, detail=f"排序失败：{str(e)}")





# 测试接口
async def huoya_recomment_products_stream(req: HuoQuAgentsRequest):
    """
    改造后的商品推荐接口（支持流式输出）
    """
    try:
        # 1. 提取请求参数（与你的原有逻辑一致）
        salesman_id = req.salesman_id
        keyword = req.keyword
        # 2. 调用封装的流式生成函数
        # 直接返回 StreamingResponse，无需再用普通 reply 函数
        return StreamingResponse(
            llm_stream_generator(
                keyword=keyword,
                salesman_id=salesman_id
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
        # 搜索关键词
        keyword = req.keyword
        result = await agents_logic.huoya_generate_products_agent(
            salesman_id=salesman_id,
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