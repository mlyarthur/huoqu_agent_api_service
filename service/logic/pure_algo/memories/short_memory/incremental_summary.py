import os
import json
from service.logic.config.load_config import load_config
from typing import List, Dict, Any, Optional, Tuple
from openai import AsyncOpenAI
from service.logic.pure_algo.prompts import SystemPrompts
from utils.logger import logger
import portalocker
from service.logic.pure_algo.utils.safe_deal_json import safe_read_json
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


# async def incremental_summary(salesman_id, session_id):
#     #salesman_id = "191000223"
#     #补全信息
#     try:
#         context_path = CONFIG["context_path"] + f"/context_data_hq_{salesman_id}_{session_id}.json"
#         if os.path.exists(context_path):
#             with open(context_path, 'r', encoding='utf-8') as f:
#                 context = json.load(f)
#             #context = [item for item in context if item["position"] in ["response","query","summary"]]

#             k_nearest_of_short_memory = CONFIG['k_nearest_of_short_memory']
#             k_wait_for_summary_of_short_memory = CONFIG['k_wait_for_summary_of_short_memory']

#             # 校准两个k值保证以"assistant"的回答作为结尾
#             role_list = [item['role'] for item in context]
#             user_indices = [i for i, role in enumerate(role_list) if role == 'user']
#             if len(user_indices) >= k_nearest_of_short_memory + k_wait_for_summary_of_short_memory:
#                 logger.info('触发短期上下文总结')
#                 user_indice_of_k_nearest = user_indices[len(user_indices) - k_nearest_of_short_memory]
#                 # if context[0]['position'] == "summary":
#                 #     messages = context[:user_indice_of_k_nearest]
#                 #进行总结
#                 messages = context[:user_indice_of_k_nearest]
#                 messages = [item for item in messages if item['position'] in ['query','response','summary']]
#                 messages.append({'role':'system','content':SystemPrompts.system_prompt_incremental_summary})
#                 summary = await _call_openai_api(messages)
#                 summary = "以下为对话历史信息：\n" + summary
#                 with open(context_path, 'r', encoding='utf-8') as f:
#                     context = json.load(f)
#                 context[:user_indice_of_k_nearest] = [{'role':'user','content':summary,'position':'summary','tool_use':None,'tool_use_success':None,"longitude":None,"latitude":None},{'role':'assistant','content':'好的，我将记住这些历史信息。','position':'response','tool_use':None,'tool_use_success':None,"longitude":None,"latitude":None}]         
#                 with open(context_path, 'w', encoding='utf-8') as f:
#                     json.dump(context, f, indent=4, ensure_ascii=False)
#     except:
#         logger.warning('短期记忆总结出错，执行备用方案')
#         context_path = CONFIG["context_path"] + f"/context_data_hq_{salesman_id}_{session_id}.json"
#         if os.path.exists(context_path):
#             with open(context_path, 'r', encoding='utf-8') as f:
#                 context = json.load(f)
#         k_nearest_of_short_memory = CONFIG['k_nearest_of_short_memory']
#         k_wait_for_summary_of_short_memory = CONFIG['k_wait_for_summary_of_short_memory']


#         if len(user_indices) >= k_nearest_of_short_memory + k_wait_for_summary_of_short_memory:
#             logger.warning('自动进行历史信息的截断')
#             with open(context_path, 'w', encoding='utf-8') as f:
#                 json.dump(context[:user_indices[k_nearest_of_short_memory + k_wait_for_summary_of_short_memory-1]], f, indent=4, ensure_ascii=False)


async def incremental_summary(salesman_id, session_id):
    try:
        context_path = CONFIG["context_path"] + f"/context_data_hq_{salesman_id}_{session_id}.json"
        
        if os.path.exists(context_path):
            # 使用portalocker对文件进行加锁读取
            with open(context_path, 'r', encoding='utf-8') as f:
                # 获取共享锁（读锁），允许其他进程读取但阻止写入[6](@ref)
                portalocker.lock(f, portalocker.LOCK_SH)
                try:
                    context = json.load(f)
                finally:
                    portalocker.unlock(f)  # 读取完成后立即释放锁
            context = safe_read_json(context_path)
            main_system_prompt = [item for item in context if item["role"] == "system" and item["position"] == "main"][0]
            k_nearest_of_short_memory = CONFIG['k_nearest_of_short_memory']
            k_wait_for_summary_of_short_memory = CONFIG['k_wait_for_summary_of_short_memory']

            role_list = [item['role'] for item in context]
            user_indices = [i for i, role in enumerate(role_list) if role == 'user']
            
            if len(user_indices) >= k_nearest_of_short_memory + k_wait_for_summary_of_short_memory:
                logger.info('触发短期上下文总结')
                user_indice_of_k_nearest = user_indices[len(user_indices) - k_nearest_of_short_memory]
                
                messages = context[:user_indice_of_k_nearest]
                messages = [item for item in messages if item['position'] in ['query','response','summary']]
                messages.append({'role':'system','content':SystemPrompts.system_prompt_incremental_summary})
                
                summary = await _call_openai_api(messages)
                summary = "以下为对话历史信息：\n" + summary
                
                # 重新读取文件并获取排他锁进行写入
                with open(context_path, 'r+', encoding='utf-8') as f:
                    # 获取排他锁（写锁），阻塞直到获得锁[7](@ref)
                    portalocker.lock(f, portalocker.LOCK_EX)
                    try:
                        context = json.load(f)
                        context[:user_indice_of_k_nearest] = [
                            {'role':'user','content':summary,'position':'summary','tool_use':None,
                             'tool_use_success':None,"longitude":None,"latitude":None},
                            {'role':'assistant','content':'好的，我将记住这些历史信息。','position':'response',
                             'tool_use':None,'tool_use_success':None,"longitude":None,"latitude":None}
                        ]
                        context=[main_system_prompt] + context#确保系统提示词开头

                        f.seek(0)  # 回到文件开头
                        f.truncate()  # 清空文件内容
                        json.dump(context, f, indent=4, ensure_ascii=False)
                        f.flush()  # 确保数据写入磁盘
                    finally:
                        portalocker.unlock(f)  # 写入完成后释放锁
                        
    except Exception as e:
        logger.warning(f'短期记忆总结出错，执行备用方案: {e}')
        context_path = CONFIG["context_path"] + f"/context_data_hq_{salesman_id}_{session_id}.json"
        
        if os.path.exists(context_path):
            # 在异常处理中也使用文件锁
            with open(context_path, 'r', encoding='utf-8') as f:
                portalocker.lock(f, portalocker.LOCK_SH)
                try:
                    context = json.load(f)
                finally:
                    portalocker.unlock(f)
            main_system_prompt = [item for item in context if item["role"] == "system" and item["position"] == "main"][0]
            k_nearest_of_short_memory = CONFIG['k_nearest_of_short_memory']
            k_wait_for_summary_of_short_memory = CONFIG['k_wait_for_summary_of_short_memory']
            
            role_list = [item['role'] for item in context]
            user_indices = [i for i, role in enumerate(role_list) if role == 'user']
            
            if len(user_indices) >= k_nearest_of_short_memory + k_wait_for_summary_of_short_memory:
                logger.warning('自动进行历史信息的截断')
                
                # 使用排他锁进行文件截断操作
                with open(context_path, 'w', encoding='utf-8') as f:
                    portalocker.lock(f, portalocker.LOCK_EX)
                    try:
                        context = [main_system_prompt] + context[user_indices[k_nearest_of_short_memory]:]
                        json.dump(context, f, indent=4, ensure_ascii=False)
                        f.flush()
                    finally:
                        portalocker.unlock(f)


async def main(salesman_id,session_id):
    await incremental_summary(salesman_id,session_id)

if __name__ == "__main__":
    import asyncio
    asyncio.run(main('191000255',"1"))





