import os
import json
from service.logic.config.load_config import load_config
from typing import List, Dict, Any, Optional, Tuple
from openai import AsyncOpenAI
from service.logic.pure_algo.prompts import SystemPrompts
from utils.logger import logger

CONFIG = load_config()

async def _call_openai_api(messages: List[Dict[str, str]]) -> str:
    """
    调用OpenAI API[8](@ref)
    
    Args:
        messages: 消息列表
        
    Returns:
        API响应内容
    """

    try:
        client = AsyncOpenAI(
            api_key=CONFIG['api_key'],
            base_url=CONFIG['base_url']
        )
        response = await client.chat.completions.create(
            model=CONFIG['model'],
            messages=messages,
            max_tokens=10000
        )
        return response.choices[0].message.content
    except Exception as e:
        return f"API调用错误: {str(e)}"


async def incremental_summary(salesman_id, session_id):
    #salesman_id = "191000223"
    #补全信息
    try:
        context_path = CONFIG["context_path"] + f"/context_data_hq_{salesman_id}_{session_id}.json"
        if os.path.exists(context_path):
            with open(context_path, 'r', encoding='utf-8') as f:
                context = json.load(f)
            #context = [item for item in context if item["position"] in ["response","query","summary"]]

            k_nearest_of_short_memory = CONFIG['k_nearest_of_short_memory']
            k_wait_for_summary_of_short_memory = CONFIG['k_wait_for_summary_of_short_memory']

            # 校准两个k值保证以"assistant"的回答作为结尾
            role_list = [item['role'] for item in context]
            user_indices = [i for i, role in enumerate(role_list) if role == 'user']
            if len(user_indices) >= k_nearest_of_short_memory + k_wait_for_summary_of_short_memory:
                logger.info('触发短期上下文总结')
                user_indice_of_k_nearest = user_indices[len(user_indices) - k_nearest_of_short_memory]
                # if context[0]['position'] == "summary":
                #     messages = context[:user_indice_of_k_nearest]
                #进行总结
                messages = context[:user_indice_of_k_nearest]
                messages = [item for item in messages if item['position'] in ['query','response','summary']]
                messages.append({'role':'system','content':SystemPrompts.system_prompt_incremental_summary})
                summary = await _call_openai_api(messages)
                summary = "以下为对话历史信息：\n" + summary
                with open(context_path, 'r', encoding='utf-8') as f:
                    context = json.load(f)
                context[:user_indice_of_k_nearest] = [{'role':'user','content':summary,'position':'summary','tool_use':None,'tool_use_success':None,"longitude":None,"latitude":None},{'role':'assistant','content':'好的，我将记住这些历史信息。','position':'response','tool_use':None,'tool_use_success':None,"longitude":None,"latitude":None}]         
                with open(context_path, 'w', encoding='utf-8') as f:
                    json.dump(context, f, indent=4, ensure_ascii=False)
    except:
        logger.warning('短期记忆总结出错，执行备用方案')
        context_path = CONFIG["context_path"] + f"/context_data_hq_{salesman_id}_{session_id}.json"
        if os.path.exists(context_path):
            with open(context_path, 'r', encoding='utf-8') as f:
                context = json.load(f)
        k_nearest_of_short_memory = CONFIG['k_nearest_of_short_memory']
        k_wait_for_summary_of_short_memory = CONFIG['k_wait_for_summary_of_short_memory']


        if len(user_indices) >= k_nearest_of_short_memory + k_wait_for_summary_of_short_memory:
            logger.warning('自动进行历史信息的截断')
            with open(context_path, 'w', encoding='utf-8') as f:
                json.dump(context[:user_indices[k_nearest_of_short_memory + k_wait_for_summary_of_short_memory-1]], f, indent=4, ensure_ascii=False)





async def main(salesman_id):
    await incremental_summary(salesman_id)

if __name__ == "__main__":
    import asyncio
    asyncio.run(main('191000223'))





