import asyncio
from service.logic.config.load_config import load_config
from utils.logger import logger
from openai import AsyncOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

CONFIG = load_config()

# 定义需要重试的异常类型（网络超时、连接错误等）
RETRYABLE_EXCEPTIONS = (
    asyncio.TimeoutError,
    ConnectionError,
    TimeoutError,
    # 可以根据需要添加更多网络相关的异常
)

@retry(
    stop=stop_after_attempt(3),  # 最多重试3次
    wait=wait_exponential(multiplier=1, min=1, max=10),  # 指数退避：1s, 2s, 4s
    retry=retry_if_exception_type(RETRYABLE_EXCEPTIONS),  # 仅对特定异常重试
    reraise=True,  # 重试耗尽后重新抛出异常
)
async def _call_llm_with_retry(async_client, messages):
    """带重试机制的LLM调用核心函数"""
    # 设置30秒超时，防止请求无限挂起
    return await asyncio.wait_for(
        async_client.chat.completions.create(
            messages=messages,
            model="deepseek-v3",
            max_tokens=4096,
            top_p=1.0,
            temperature=1,
            extra_body={"enable_search": True}
        ),
        timeout=30.0  # 30秒超时
    )

async def search_news(query):
    system_prompt = '''你是一个新闻检索专家，你的任务是根据用户的问题为其检索新闻

    新闻时效性：
    新闻越新越好！

    核心要求：
    所有新闻必须符合中华人民共和国法律
    新闻可以综合重要程度和时间（即时性）进行排序
    简要描述新闻事件的核心内容，不要描述冗余内容
    总字数控制在400字以内
    当没有符合用户需求的新闻内容时，字数可以缩到最简
    '''
    
    async_client = AsyncOpenAI(
        api_key=CONFIG["api_key_for_txcloud"],
        base_url=CONFIG["base_url_for_txcloud"],
    )
    
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": query}
    ]
    
    try:
        api_object = await _call_llm_with_retry(async_client, messages)
        output = api_object.choices[0].message.content
        return output
        
    except Exception as e:
        # 记录详细的错误日志，便于排查
        logger.error(f"新闻提取失败: {str(e)}", exc_info=True)
        # 最终兜底：返回用户友好的提示信息
        return "新闻提取出现错误"


async def main():
    output_search = await search_news("杭州市西湖大学新闻")
    print(output_search)

if __name__ == "__main__":
    asyncio.run(main())

