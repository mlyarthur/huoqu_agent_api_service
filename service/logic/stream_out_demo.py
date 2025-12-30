import openai
from fastapi.responses import StreamingResponse
from fastapi import HTTPException
import logging

# 配置日志（与你的项目日志保持一致）
logger = logging.getLogger(__name__)

# 全局初始化大模型客户端（可放到项目配置文件中）
llm_client = openai.AsyncOpenAI(
    base_url="https://api.kuai.host/v1/",
    api_key="sk-7ueziZWK7rSO8eg80AbFdZmLUJVTE18c1uxvgGFQJYPozeFW",
)

async def llm_stream_generator(
    keyword: str,
    salesman_id: any = None,
    salesman_longitude: any = None,
    salesman_latitude: any = None
):
    """
    封装的大模型流式生成器函数（适配你的接口参数）
    :param keyword: 用户搜索关键词/问题（必填）
    :param salesman_id: 业务员ID（可选，暂未使用，保留兼容你的接口）
    :param salesman_longitude: 业务员经度（可选，暂未使用）
    :param salesman_latitude: 业务员纬度（可选，暂未使用）
    :return: 异步生成器，逐段产出大模型回答内容
    """
    # 先校验关键词（与你的接口原有校验逻辑保持一致）
    if not keyword.strip():
        yield "关键词不能为空"
        return

    try:
        # 构造大模型对话消息（可按需加入业务员相关信息，这里先保留核心逻辑）
        messages = [
            {"role": "system", "content": "你是一个专业的商品推荐助手，回答简洁、准确、易懂，基于用户关键词提供商品推荐方案。"},
            {"role": "user", "content": keyword.strip()}
        ]

        # 调用大模型，开启流式输出
        stream_response = await llm_client.chat.completions.create(
            model="kimi-k2",
            messages=messages,
            temperature=0.7,
            stream=True
        )

        # 迭代流式分片，逐段产出有效内容
        async for chunk in stream_response:
            chunk_content = chunk.choices[0].delta.content
            if chunk_content:  # 过滤空分片，避免无效输出
                print(chunk_content)
                yield chunk_content  # 逐段返回内容

    except Exception as e:
        error_msg = f"大模型流式调用失败：{str(e)}"
        logger.error(error_msg)
        yield error_msg  # 异常信息也通过流式返回