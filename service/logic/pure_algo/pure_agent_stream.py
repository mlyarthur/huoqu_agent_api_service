import mcp.shared
import mcp.shared.exceptions
from utils.logger import logger
import openai
from typing import List, Dict, Any, Optional, Tuple
import json
import pandas as pd
import re
from fuzzywuzzy import fuzz, process
import numpy as np
from datetime import datetime
import random
import os
from service.logic.config.load_config import load_config
import json
import re
import traceback
from openai import AsyncOpenAI
from utils.logger import logger
from collections import defaultdict
import asyncio
import math
import requests
import mcp
from fastmcp import Client
from fastmcp.client.transports import SSETransport
from service.logic.pure_algo.prompts import SystemPrompts
import httpx
from datetime import datetime
import portalocker
import uuid
from service.logic.pure_algo.utils.safe_deal_json import safe_read_json
import httpcore
from service.logic.pure_algo.memories.memory_retrieve_requests import send_memory_retrieve_requessts
import time
CONFIG = load_config()


class OpenAIAgent_HQ:
    """
    基于OpenAI API的智能Agent类，具备完整的对话历史记录功能
    """
    
    def __init__(self, base_url: str, api_key: str, salesman_id:str,session_id:str,longitude:str,latitude:str,model: str = "gpt-3.5-turbo",):
        """
        初始化Agent
        
        Args:
            base_url: OpenAI API基础URL
            api_key: OpenAI API密钥
            model: 使用的模型名称，默认为gpt-3.5-turbo
        """
        self.base_url = base_url
        self.api_key = api_key
        self.model = model
        self.detailed_requirements = ''
        self.optimal_plan = '暂无方案。'
        self.function_map = {}
        self.para_main = {"salesman_id":salesman_id,
                          "session_id":session_id,
                          "longitude":longitude,
                          "latitude":latitude}
        # self.function_map = {"find_products_in_second_category":find_products_in_second_category,
        #             "search_key_word_in_products":search_key_word_in_products,
        #             "search_event":search_event}
        
        # 初始化OpenAI客户端[8](@ref)
        self.client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url
        )
        
        # 历史记录存储[5](@ref)
        self.history: List[Dict[str, str]] = []
        self.product_pool: List = []
        
        # 可用工具列表[1](@ref)
        self.tools = []
        # 添加工具[1](@ref)
        # 添加非mcp工具
        self.add_tool("complete_task_and_directly_tell", complete_task_and_directly_tell, '''这是一个结束任务的函数，调用这个函数的两种情形：
        （1）目前无法整理出切实可行的方案，需要使用此工具告知用户情况；
        （2）需要返回给用户的并不是一个订单方案，而是一些文本内容。比如用户询问商品有哪些，这个时候就可以调用改函数直接把需要告知用户的文本提交给用户，并将商品id放入。
        该工具需要的关键参数为一个包含"content"、"products"和"question"为键的字典，"content"的值对应的为一个具体需要告知用户的内容的字符串，以用户可能进一步关心的三个问题作为结束。需要保证其为markdown格式，该字符串的内容不得包含任何商品id、供应商相关信息，"products"的值为一个字典的列表，每个字典中包含需要返回给用户进行参考的商品名称及其id的键值对，其中商品id元素的数据类型为int，商品名称的数据类型为str。当不需要返回商品信息，只是单纯的告知用户内容的时候，"products"对应的列表为空即可。用户可能关心的问题请从客户接下来可能提问的角度去写，主体为客户，询问的对象为你，不要从你的角度写。"question"为用户可能额外关心的三个问题的列表，具体格式例如：["1.了解更多酸奶分类下的商品"，"2.尝试进一步搜索更具性价比的矿泉水",...]。
        非常注意：如果用户需要生成订单方案，不得调用此工具！当调用complete_task_with_order方案无多次失败时，只能使用此工具告知用户原因，并要求用户调整方案需求或者预算！ 
        额外提问的三个问题需要从用户的角度提问，提问的对象是你，不要从你的角度提问，正确的提问角度如下（仅作示例）：我需要你为我提供更多的此类方案、我需要获取更具性价比的方案......
        以下为调用示例：
        历史上下文：经过多次努力，仍然无法给出解决方案
        工具调用范例：<|tool_call_begin|>functions.complete_task_and_directly_tell:num<|tool_call_argument_begin|>{"content":"**查询结果**  
很抱歉，经过查询数据库，...（告知无法给出方案的原因）。","products":[],"question":[客户可能进一步了解的问题的列表]}<|tool_call_end|>
        历史上下文：用户询问数据库隐私信息，或者提出一些不符合社会主义核心价值观的诉求。此时需要调用该工具婉拒客户的请求。
        工具调用范例：<|tool_call_begin|>functions.complete_task_and_directly_tell:num<|tool_call_argument_begin|>{"content":"**查询结果**  
很抱歉，...（婉拒）。","products":[],"question":[客户可能进一步了解的问题的列表]}<|tool_call_end|>)
        历史上下文：用户询问数据库中是否有类似于可口可乐一类的产品。
        工具调用范例：<|tool_call_begin|>functions.complete_task_and_directly_tell:num<|tool_call_argument_begin|>{"content":"**查询结果**  
经过查询，本平台拥有以下类似于可口可乐的产品，比如：......","products":[{"product_id":商品id(int),"product_name":商品名称(str)},...（不能超过10个）],"question":[客户可能进一步了解的问题的列表]}<|tool_call_end|>)''',False)
        self.add_tool("complete_task_with_order", complete_task_with_order, '''这是一个将订单方案返回给用户的函数，调用这个函数意味着目前掌握的信息可以直接整理出切实可行的订单方案返回给用户，需要使用此工具返回你的订单方案并结束对话。该工具需要的关键参数为一个包含"content"、"introduction"和"question"为键的字典，"content"的值对应的为一个具体方案的json格式数据。"question"为用户可能额外关心的三个问题的列表，具体格式例如：["1.了解更多..."，"2.尝试进一步搜索...",...]。"introduction"为方案的总的开头索引，2-3句话即可，可以总结所有方案，也可以解释为什么使用当下方案，比如出于商品多样化考虑，比如因为某件商品搜索不到，所以处于替代考虑。json文件的格式要求为：[{"product_plan":商品方案名称一,"user_budget":用户期待的本方案的预算,"advantage":此方案的优点,"product":[{"product_id":商品id,"product_name":商品名称,"product_qty":购买数目,"product_cost":此商品的单价},...]},{"product_plan":商品方案名称二,"user_budget":用户期待的本方案的预算,"advantage":此方案的优点,"product":[{"product_id":商品id,"product_name":商品名称,"product_qty":购买数目,"product_cost":此商品的单价},...]},...（其它方案，如果有的话）]，这个列表中每一个字典为一个方案、字典中的"product_plan"为方案名称（str格式），"user_budget"为用户的预算（int格式），而不是你的这个方案实际花了多少钱，如果用户只给了粗略的预算并给出多个方案，则视作用户对每个方案的预算是一样的，如果用户没有明确预算，则你自己定一个合适的预算就可以，"advantage"为这个方案的优点（str格式），"product"为方案中的商品信息列表，列表中每一个元素则包含商品id、商品名称、商品购买数目信息，其中商品id、商品购买数目和商品单价为int格式，商品名称为字符串格式。不要忘记顶层的content键和"question"哦！"question"中用户可能额外关心的问题需要使用用户的视角询问，询问的对象是你，而不是以你的角度询问。注意，如果方案经过多轮调整才得到，并且并不符合用户最初的需求，那么"introduction"里要说明原因，比如客户要求三个方案，结果你就给了一个方案，你要解释为什么。
以下为调用示例：
        历史上下文：从目前检索到的信息已经可以直接得到最终的方案了
        工具调用范例：<|tool_call_begin|>functions.complete_task_and_directly_tell:num<|tool_call_argument_begin|>{"content":"最终方案的json","introduction":方案的开头引文（2-3句话即可），如果有需要特别解释的内容，请放在这里，比如某某商品难以达到要求,但是仍然给出参考方案",question":三个用户可能关心的额外的问题的列表}<|tool_call_end|>''',False)
        # self.add_tool("find_products_in_second_category", find_products_in_second_category, '''这是一个用于帮你提取属于特定二级类别id的所有商品信息的函数。如果需要调用此函数，需要使用特定的工具调用格式。请注意，该工具需要一个包含"categories_id"为键的字典，其值对应的为一个包含多个类别id的python列表，考虑到运行成本，可以最多填写10个id。如果有更大的需求，需要等下一轮对话的时候调用。以下为调用示例：
        # 用户：请查询食品类别的商品
        # 工具调用范例：<|tool_calls_section_begin|><|tool_call_begin|>functions.find_products_in_second_category:num<|tool_call_argument_begin|>{"category_ids":[73,45,66,77,78]}<|tool_call_end|><|tool_calls_section_end|>''')
        # self.add_tool("search_key_word_in_products", search_key_word_in_products, '''这是一个用于帮你匹配包含特定关键词的商品的函数，帮助你精准定位具体的商品，其会将你所输入的关键词和商品库中所有商品的名称、品牌、规格进行匹配，并返回匹配到的商品。如果需要调用此函数，需要准备一个字典，字典中包含"keyword"和"category_ids"两个键，其中"keyword"对应的值为你需要查询的关键词的字符串，"category_ids"对应的值为你想搜索的二级分类范围（列表形式），如果你想在全局进行搜索，则输入空列表即可。以下为调用示例：
        # 用户：我需要你为我寻找肥皂相关产品
        # 工具调用范例：<|tool_calls_section_begin|><|tool_call_begin|>functions.search_key_word_in_products:num<|tool_call_argument_begin|>{"keyword":"肥皂", "category_ids":[1]}<|tool_call_end|><|tool_calls_section_end|>
        # 用户：我需要你为我寻找所有康师傅的产品
        # 工具调用范例：<|tool_calls_section_begin|><|tool_call_begin|>functions.search_key_word_in_products:num<|tool_call_argument_begin|>{"keyword":"康师傅", "category_ids":[]}<|tool_call_end|><|tool_calls_section_end|>)''')
        # self.add_tool("search_event", search_event, '''这是一个业务员所处位置即将发生的重大事件的查询器，可以为你提取周边即将发生的重大事件信息，以辅助你进行决策。比如，周边即将举办音乐节，那么矿泉水的需求量就会很大，这个信息可以在必要的节点帮助你决策。以下为调用示例：
        # 历史上下文：从目前检索到的信息已经可以直接得到最终的方案了
        # 工具调用范例：<|tool_calls_section_begin|><|tool_call_begin|>functions.complete_task_and_directly_tell:num<|tool_call_argument_begin|>{"content":"业务员想知道附近的重大事件"}<|tool_call_end|><|tool_calls_section_end|>''')

        
        #if CONFIG["simulation_data"]:
        # product_data = pd.read_csv(CONFIG["database_path"])
        # all_second_category_ids = product_data["二级分类ID"].tolist()
        # all_second_category_names = product_data["二级分类"].tolist()
        # all_second_category_ids_set = list(set(all_second_category_ids))
        # all_second_category_names_set = [all_second_category_names[all_second_category_ids.index(item)] for item in all_second_category_ids_set]
        # all_second_category_formatted_parts = [f"类别id：{cid}，类别名称：{cname}" for cid, cname in zip(all_second_category_ids_set, all_second_category_names_set)]
        # all_second_category_result_string = "；".join(all_second_category_formatted_parts) + "；"
        # all_second_category_result_string = all_second_category_result_string[:-1]
        #if not CONFIG["simulation_data"]:
        
        self.system_prompt_of_intent_recognization = SystemPrompts.system_prompt_of_intent_recognization

        self.system_prompt_hq = SystemPrompts.system_prompt_hq
        self.system_prompt_round_out = SystemPrompts.system_prompt_round_out
        self.system_prompt_enforce_summary = SystemPrompts.system_prompt_enforce_summary

        self.server_url = CONFIG['url_server']
        self.n_try_to_give_order = 0

        self.prompt_tokens = 0
        self.completion_tokens = 0

        self.session_id = session_id
        self.salesman_id = salesman_id

        self.role = "货渠"
        
    async def add_mcp_tool(self):
        max_try = 5
        n_try = 0
        
        try:
            while n_try < max_try:
                n_try += 1
                try:
                    async with Client(self.server_url) as client:
                        tools = await client.list_tools()
                        resources_result = await client.list_resources()
                        tool_roles = await client.read_resource(uri="config://tool_roles")
                        role_mapping = json.loads(tool_roles[0].text)
                        for tool in tools:
                            if self.role in role_mapping[tool.name]['role']:
                                tool_name = tool.name
                                description_of_this_tool = f'''{tool.description}\n参数描述：\n{tool.inputSchema}'''
                                self.add_tool(tool_name, None, description_of_this_tool, True)

                    break
                except httpx.ConnectTimeout as e:  # 专门捕获连接超时
                    print(f"第 {n_try} 次连接超时: {e}")
                    if n_try >= max_try:
                        raise RuntimeError(f"重试超限：在 {max_try} 次尝试后连接仍然超时。请检查服务器地址: {self.server_url}")
                    continue
                except Exception as e:  # 捕获其他异常
                    print(f"第 {n_try} 次尝试失败: {e}")
                    if n_try >= max_try:
                        raise RuntimeError(f"重试超限：在 {max_try} 次尝试后仍未成功。错误: {e}")
                    continue
                
        except RuntimeError as e:
            logger.error(f"MCP工具添加操作最终失败: {e}")
            raise
        except httpx.ConnectTimeout as e:  # 直接捕获连接超时
            logger.error(f"MCP工具连接超时: {e}")
            raise RuntimeError(f"无法连接到MCP服务器 {self.server_url}，请检查网络连接和服务器状态")
            
    def add_tool(self, tool_name: str, tool_function: callable, description: str,mcp_indicator:bool):
        """
        添加工具到Agent
        
        Args:
            tool_name: 工具名称
            tool_function: 工具函数
            description: 工具描述
            mcp_indicator: 是否来自于mcp服务
        """
        self.tools.append({
            "name": tool_name,
            "function": tool_function,
            "description": description,
            "mcp_indicator":mcp_indicator
        })
    
    def _record_action(self, action: str, content: str):
        """
        记录Action到历史
        
        Args:
            action: 动作类型 (user, assistant, tool_call, observation)
            content: 内容字符串
        """
        record = {
            "action": action,
            "content": content,
            "timestamp": len(self.history) + 1
        }
        self.history.append(record)
    
    async def _call_openai_api(self, messages: List[Dict[str, str]]) -> str:
        """
        调用OpenAI API[8](@ref)
        
        Args:
            messages: 消息列表
            
        Returns:
            API响应内容
        """
        try:
            if "doubao" in self.model:
                response = await asyncio.wait_for(
                self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    max_tokens=30000,
                    extra_body={"thinking":{"type":"disabled"}} 
                ),
                timeout=120.0  # 超时时间，单位是秒（浮点数）
                )

            elif "qwen" in self.model:
                
                # print("到达response")
                response = await self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    max_tokens=8000,
                    extra_body={"enable_thinking":False},
                    timeout=120
                )
                # print(response)
                #import pdb;pdb.set_trace()
                # import pdb;pdb.set_trace()
                # response = await asyncio.wait_for(
                # self.client.chat.completions.create(
                #     model=self.model,
                #     messages=messages,
                #     max_tokens=8000,
                #     extra_body={"enable_thinking":False}
                # ),
                # timeout=3  # 超时时间，单位是秒（浮点数）
                # )
                # import pdb;pdb.set_trace()
                #logger.info(response.id)

            else:
                response = await asyncio.wait_for(
                self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    max_tokens=10000
                ),
                timeout=120.0  # 超时时间，单位是秒（浮点数）
                )
            #time.sleep(0.5)
            prompt_tokens = response.usage.prompt_tokens
            completion_tokens = response.usage.completion_tokens
            self.prompt_tokens += prompt_tokens
            self.completion_tokens += completion_tokens

            return response.choices[0].message.content
        
        except Exception as e:
            return f"API调用错误: {str(e)}"
    
    def _build_conversation_messages(self) -> List[Dict[str, str]]:
        """
        从历史记录构建对话消息[5](@ref)
        
        Returns:
            格式化后的消息列表
        """
        messages = []
        
        for record in self.history:
            if record["action"] == "user":
                messages.append({"role": "user", "content": record["content"]})
            elif record["action"] == "assistant":
                messages.append({"role": "assistant", "content": record["content"]})
            elif record["action"] == "tool_call":
                messages.append({"role": "assistant", "content": f"调用工具: {record['content']}"})
            elif record["action"] == "observation":
                messages.append({"role": "assistant", "content": f"观察结果: {record['content']}"})
        
        return messages
    # async def call_mcp_tool(self,tool_name,para):
    #     try:
    #         try:
                
    #             para["para_main"] = self.para_main
    #             async with Client(self.server_url) as client:
    #                 observation = await client.call_tool(
    #                     tool_name, 
    #                     para,
    #                     timeout=120
    #                 )

    #             assert observation.content[0].text is not None
    #             observation = f"调用工具 {tool_name} 观察到结果：\n{observation.content[0].text}"
    #         # 首先尝试捕获你已知的特定异常
    #         except (TimeoutError, ConnectionError,httpx.ConnectTimeout,httpx.TimeoutException, httpcore.ConnectTimeout) as e: 
    #             print(f"网络相关错误: {e}")
    #             observation = '网络连接问题，请重试'
    #     # 然后使用 Exception 作为最后的保障，捕获其他未预料到的错误
    #     except Exception as e: 
    #         print(f"工具调用出错: {e}")
    #         observation = '工具调用出错，请重试，请注意输入的参数需要为字典的形式，并按照系统提示词中的要求填写'
    #     return observation
    async def call_mcp_tool(self, tool_name, para):
        if not isinstance(para,dict):
            observation = '工具调用出错，参数需要以字典的形式组织'
        else:
            observation = None
            max_retries = 3
            # 预创建配置对象
            timeout = httpx.Timeout(connect=30.0, read=120.0, write=30.0, pool=10.0)
            limits = httpx.Limits(max_keepalive_connections=10, max_connections=20)
            
            # 关键修正：接受所有参数，但只传递 httpx.AsyncClient 支持的参数
            def httpx_client_factory(**kwargs):
                # 提取 httpx.AsyncClient 支持的参数
                client_kwargs = {
                    'timeout': timeout,
                    'limits': limits,
                }
                # 只传递 httpx 支持的参数（headers, auth 等）
                for key in ['headers', 'auth', 'cookies', 'verify', 'cert', 'http1', 'http2', 'proxies']:
                    if key in kwargs:
                        client_kwargs[key] = kwargs[key]
                
                return httpx.AsyncClient(**client_kwargs)
            
            for attempt in range(max_retries):
                try:
                    para["para_main"] = self.para_main
                    
                    transport = SSETransport(
                        url=self.server_url,
                        sse_read_timeout=120.0,
                        httpx_client_factory=httpx_client_factory
                    )
                    
                    async with Client(transport) as client:
                        observation = await client.call_tool(tool_name, para, timeout=120)

                    if observation.content and len(observation.content) > 0:
                        observation = f"调用工具 {tool_name} 观察到结果：\n{observation.content[0].text}"
                    else:
                        observation = f"调用工具 {tool_name} 返回空结果"
                    break
                    
                except (httpx.ConnectTimeout, httpx.ReadTimeout, 
                        httpx.TimeoutException, ConnectionError,
                        asyncio.TimeoutError) as e:
                    print(f"网络连接问题 (尝试 {attempt + 1}/{max_retries}): {type(e).__name__} - {e}")
                    if attempt < max_retries - 1:
                        await asyncio.sleep(2 ** attempt)
                    else:
                        observation = '网络连接问题，请重试'
                
                except Exception as e: 
                    print(f"工具调用出错 (尝试 {attempt + 1}/{max_retries}): {type(e).__name__} - {e}")
                    import traceback
                    traceback.print_exc()
                    if attempt < max_retries - 1:
                        await asyncio.sleep(1)
                    else:
                        observation = '工具调用出错，请重试'
    
        return observation
    async def chat(self,response, context_path:str,salesman_id:str,session_id:str) -> str:
        """
        主要聊天方法，处理用户输入并返回响应
        
        Args:
            user_input: 用户输入文本
            
        Returns:
            Agent的响应文本
        """

        #logger.info(response)
        messages = read_json(context_path,salesman_id,session_id)
        if self.tools and "functions" in response:
            #首先检查是否调用了多个工具
            if response.count("functions") > 1:
                logger.info("一次只允许调用单个工具，检测到多工具调用，重新生成响应")
                save_to_json(context_path,{"role":"assistant","content":"一次只允许调用单个工具，检测到多工具调用，重新生成响应","position":"think","tool_use":None,"tool_use_success":None},salesman_id,session_id)
                return {
                                    "code": 200,
                                    "msg": "ok",
                                    "data":{
                                        "reasoning":{"role":"1",
                                                    "result":"工具校准中",
                                                    "stage":"1"},
                                        "product": []
                                        }
                                    }

            #首先判断是否存在结束标志
            if "functions.complete_task_with_order" in response:
                try:
                    # pattern = r'<\|tool_call_argument_begin\|>(.*?)<\|tool_call_end\|>'
                    # match = re.search(pattern, response.strip(), re.DOTALL)
                    
                    match = self.extract_tool_parameters(response)
                    para = match["parameters"]
                    
                    #assert comprehensive_json_validation(str(para))[0]#首先确保json格式的字符串是正确的
                    json_data = await complete_task_with_order(para,context_path)
                    if json_data["data"]["reasoning"]["stage"] != "3":
                        save_to_json(context_path,{"role":"assistant","content":json_data["data"]["reasoning"]["result"],"position":"think","tool_use":"complete_task_with_order","tool_use_success":False},salesman_id,session_id)
                        tool_used = True
                        self.n_try_to_give_order += 1
                        json_data["data"]["reasoning"]["result"] = "发现订单方案未满足供货商需求，已将信息反馈给智能体"
                        return json_data# 关键：执行后直接返回
                    else:
                        save_to_json(context_path,{"role":"assistant","content":response,"position":"response","tool_use":"complete_task_with_order","tool_use_success":True},salesman_id,session_id)
                        
                        tool_used = True
                        self.n_try_to_give_order += 1
                        return json_data# 关键：执行后直接返回

                except Exception as e:

                    observation = f'''工具 complete_task_with_order 执行错误: 注意调用工具的格式和json格式的正确性！complete_task_with_order的调用指南如下：'''
                    observation += '''\n这是一个结束任务的函数，调用这个函数意味着目前掌握的信息可以直接整理出切实可行的方案，需要使用此工具返回你的方案。该工具需要的关键参数为一个包含"content"为键的字典，其值对应的为一个具体方案的json格式数据。json文件的格式要求为：[{"product_plan":商品方案名称一,"user_budget":用户期待的本方案的预算,"advantage":此方案的优点,"product":[{"product_id":商品id,"product_name":商品名称,"product_qty":购买数目,"product_cost":此商品的单价},...]},{"product_plan":商品方案名称二,"user_budget":用户期待的本方案的预算,"advantage":此方案的优点,"product":[{"product_id":商品id,"product_name":商品名称,"product_qty":购买数目,"product_cost":此商品的单价},...]},...（其它方案，如果有的话）]，这个列表中每一个字典为一个方案、字典中的"product_plan"为方案名称（str格式），"user_budget"为用户的预算（int格式），而不是你的这个方案实际花了多少钱，如果用户只给了粗略的预算并给出多个方案，则视作用户对每个方案的预算是一样的，"advantage"为这个方案的优点（str格式），"product"为方案中的商品信息列表，列表中每一个元素则包含商品id、商品名称、商品购买数目信息，其中商品id、商品购买数目和商品单价为int格式，商品名称为字符串格式。
                    工具调用范例：<|tool_call_begin|>functions.complete_task_and_directly_tell:num<|tool_call_argument_begin|>{"content":"最终方案的json","question":三个用户可能关心的额外的问题的列表}<|tool_call_end|>'''
                    logger.info(observation)
                    save_to_json(json_path=context_path,
                                    save_dict={"role": "assistant", "content": observation,"position":"think","tool_use":"complete_task_with_order","tool_use_success":False},salesman_id=salesman_id,session_id=session_id)
                    messages = read_json(context_path,salesman_id,session_id)
                    response = await self._call_openai_api(messages)
                    save_to_json(json_path=context_path,
                                    save_dict={"role": "assistant", "content": response,"position":"think","tool_use":None,"tool_use_success":None},salesman_id=salesman_id,session_id=session_id)
                    tool_used = True
                    return {
                                "code": 200,
                                "msg": "ok",
                                "data":{
                                    "reasoning":{"role":"1",
                                                "result":"工具校准中",
                                                "stage":"1"},
                                    "product": []
                                    }
                                }

            
            if "functions.complete_task_and_directly_tell" in response:
                try:
                    match = self.extract_tool_parameters(response)
                    para = match["parameters"]
                    
                    json_data = await complete_task_and_directly_tell(para)
                    logger.info(para)
                    tool_used = True

                    if json_data['data']['reasoning']['stage'] == '4':
                        save_to_json(json_path=context_path,
                                    save_dict={"role": "assistant", "content": response,"position":"response","tool_use":"complete_task_and_directly_tell","tool_use_success":True},salesman_id=salesman_id,session_id=session_id)
                        
                        return json_data

                    else:
                        save_to_json(context_path,{"role":"assistant","content":json_data["data"]["reasoning"]["result"],"position":"think","tool_use":"complete_task_and_directly_tell","tool_use_success":False},salesman_id=salesman_id,session_id=session_id)
                        json_data["data"]["reasoning"]["result"] = "发现反馈信息中出现商品信息错误，已将信息反馈给智能体"
                        return json_data

                    
                except Exception as e:
                    observation = f"工具 complete_task_and_directly_tell 执行错误: 注意调用工具的格式。"
                    observation += '''\n这是一个结束任务的函数，调用这个函数意味着目前掌握的信息可以直接整理出切实可行的方案，需要使用此工具返回你的方案。该工具需要的关键参数为一个包含"content"为键的字典，其值对应的为一个需要告知客户的内容的字符串。以下为调用示例：
                    历史上下文：从目前检索到的信息已经可以直接得到最终的方案了
                    工具调用范例：<|tool_call_begin|>functions.complete_task_and_directly_tell:num<|tool_call_argument_begin|>{"content":"最终方案的json","introduction":方案的开头引文（2-3句话即可）,"question":三个用户可能关心的额外的问题的列表}<|tool_call_end|>'''
                    logger.info(observation)
                    save_to_json(json_path=context_path,
                                    save_dict={"role": "assistant", "content": observation,"position":"think","tool_use":"complete_task_and_directly_tell","tool_use_success":False},salesman_id=salesman_id,session_id=session_id)
                    messages = read_json(context_path,salesman_id,session_id)
                    response  = await self._call_openai_api(messages)
                    save_to_json(json_path=context_path,
                                    save_dict={"role": "assistant", "content": response,"position":"think","tool_use":None,"tool_use_success":None},salesman_id=salesman_id,session_id=session_id)
                    tool_used = True
                    return {
                                "code": 200,
                                "msg": "ok",
                                "data":{
                                    "reasoning":{"role":"1",
                                                "result":"工具校准中",
                                                "stage":"1"},
                                    "product": []
                                    }
                                }


            tool_used = False
            tools_no_end = [item for item in self.tools if item["name"] not in ["complete_task_with_order","complete_task_and_directly_tell"]]
            for tool in tools_no_end:
                if f'functions.{tool["name"]}' in response:
                    try:
                        if not tool['mcp_indicator']:#非mcp工具
                            #提取参数
                            logger.info("+++++++++++++++++++进入工具调用的try+++++++++++++++++++++")
                            # pattern = r'<\|tool_call_argument_begin\|>(.*?)<\|tool_call_end\|>'
                            # match = re.search(pattern, response, re.DOTALL)
                            match = self.extract_tool_parameters(response)
                            if match is None:
                                observation = f"调用工具 {tool['name']} 的格式出错，注意，工具调用格式中的三个半角括号为<|tool_call_begin|>、<|tool_call_argument_begin|>以及<|tool_call_end|>，不要额外加入任何符号"
                                save_to_json(json_path=context_path,
                                            save_dict={"role": "assistant", "content": observation,"position":"think","tool_use":tool["name"],"tool_use_success":False},salesman_id=salesman_id,session_id=session_id)
                                messages = read_json(context_path,salesman_id,session_id)
                            else:
                                para = match["parameters"]
                                observation = await self.function_map[tool["name"]](para)
                                self.optimal_plan = observation
                                observation = f"调用工具 {tool['name']} 参数 {para} 观察到结果：\n{observation}"
                                logger.info(observation)
                                
                                #self._record_action("observation", observation)
                                save_to_json(json_path=context_path,
                                            save_dict={"role": "assistant", "content": observation,"position":"think","tool_use":tool["name"],"tool_use_success":True},salesman_id=salesman_id,session_id=session_id)
                                messages = read_json(context_path,salesman_id,session_id)
                                tool_used = True
                        else:#mcp工具
                            #提取参数
                            logger.info("+++++++++++++++++++进入工具调用的try+++++++++++++++++++++")
                            pattern = r'<\|tool_call_argument_begin\|>(.*?)<\|tool_call_end\|>'
                            #import pdb;pdb.set_trace()
                            match = self.extract_tool_parameters(response)
                            if match is None:
                                observation = f"调用工具 {tool['name']} 的格式出错，注意，工具调用格式中的三个半角括号为<|tool_call_begin|>、<|tool_call_argument_begin|>以及<|tool_call_end|>，不要额外加入任何符号"
                                save_to_json(json_path=context_path,
                                            save_dict={"role": "assistant", "content": observation,"position":"think","tool_use":tool["name"],"tool_use_success":False},salesman_id=salesman_id,session_id=session_id)
                                messages = read_json(context_path,salesman_id,session_id)
                            else:
                                #import pdb;pdb.set_trace()
                                para = match["parameters"]
                                #import pdb;pdb.set_trace()
                                try:
                                    observation = await self.call_mcp_tool(tool["name"],para)
                                except (httpx.ConnectTimeout, httpcore.ConnectTimeout) as e:
                                    observation = "工具网络异常，请重试"
                                if tool['name'] == "optimal_order_plan":
                                    self.optimal_plan = observation
                                
                                logger.info(observation)
                                
                                
                                #self._record_action("observation", observation)
                                save_to_json(json_path=context_path,
                                            save_dict={"role": "assistant", "content": observation,"position":"think","tool_use":tool["name"],"tool_use_success":True},salesman_id=salesman_id,session_id=session_id)
                                messages = read_json(context_path,salesman_id,session_id)
                                tool_used = True
                    except Exception as e:
                        observation = f"工具 {tool['name']} 执行错误: 注意调用工具的格式。报错如下：{e}，请修改错误并重新调用！"
                        logger.info(observation)
                        save_to_json(json_path=context_path,
                                     save_dict={"role": "assistant", "content": observation,"position":"think","tool_use":tool["name"],"tool_use_success":False},salesman_id=salesman_id,session_id=session_id)
                        messages = read_json(context_path,salesman_id,session_id)
                        tool_used = True
                    

                    if tool_used:
                        messages = read_json(context_path,salesman_id,session_id)

                        response = await self._call_openai_api(messages)
                        
                        save_to_json(json_path=context_path,
                                     save_dict={"role": "assistant", "content": response,"position":"think","tool_use":None,"tool_use_success":None},salesman_id=salesman_id,session_id=session_id)
                        messages = read_json(context_path,salesman_id,session_id)
                        logger.info(response)
                        if "function" not in response and has_json_structure_basic(response):
                            logger.info("本轮思考过程未调用函数但是却存在json结构，不予输出")
                            save_to_json(json_path=context_path,
                                     save_dict={"role": "assistant", "content": '本轮思考过程未调用函数但是却存在json结构，注意规范。json结构只在调用函数时使用',"position":"think","tool_use":None,"tool_use_success":None},salesman_id=salesman_id,session_id=session_id)
                            return {
                                    "code": 200,
                                    "msg": "ok",
                                    "data":{
                                        "reasoning":{"role":"1",
                                                    "result":"工具校准中",
                                                    "stage":"1"},
                                        "product": []
                                        }
                                    }
                        else:
                            return {
                                    "code": 200,
                                    "msg": "ok",
                                    "data":{
                                        "reasoning":{"role":"1",
                                                    "result": clean_agent_response_precise(response),
                                                    "stage":"1"},
                                        "product": []
                                        }
                                    }
                    else:
                        return {
                                    "code": 200,
                                    "msg": "ok",
                                    "data":{
                                        "reasoning":{"role":"1",
                                                    "result": '工具调用校准中',
                                                    "stage":"1"},
                                        "product": []
                                        }
                                    }
                        
                    break
            
        else:
            logger.info("+++++++++++++++++++进入无工具调用页面+++++++++++++++++++++")

            interval_prompt = SystemPrompts.system_prompt_interval_when_tool_not_used
            save_to_json(json_path=context_path,
                                     save_dict={"role": "system", "content": f"{interval_prompt}","position":"think","tool_use":None,"tool_use_success":None},salesman_id=salesman_id,session_id=session_id)
            messages = read_json(context_path,salesman_id,session_id)

            response = await self._call_openai_api(messages)
            
            save_to_json(json_path=context_path,
                                     save_dict={"role": "assistant", "content": response,"position":"think","tool_use":None,"tool_use_success":None},salesman_id=salesman_id,session_id=session_id)
            messages = read_json(context_path,salesman_id,session_id)
            
            if "function" not in response and has_json_structure_basic(response):
                logger.info("本轮思考过程未调用函数但是却存在json结构，不予输出")
                save_to_json(json_path=context_path,
                                     save_dict={"role": "assistant", "content": '本轮思考过程未调用函数但是却存在json结构，注意规范。json结构只在调用函数时使用',"position":"think","tool_use":None,"tool_use_success":None,"position":"think","tool_use":None,"tool_use_success":None},salesman_id=salesman_id,session_id=session_id)
                return {
                        "code": 200,
                        "msg": "ok",
                        "data":{
                            "reasoning":{"role":"1",
                                        "result":"工具校准中",
                                        "stage":"1"},
                            "product": []
                            }
                        }
            else:
                logger.info(response)
                return {
                        "code": 200,
                        "msg": "ok",
                        "data":{
                            "reasoning":{"role":"1",
                                        "result": clean_agent_response_precise(response),
                                        "stage":"1"},
                            "product": []
                            }
                        }
            
    
    async def multi_chat(self, user_input: str, context_path:str,longitude:str,latitude:str,salesman_id:str,session_id:str,max_round=5) -> str:
        try:

            await self.add_mcp_tool()
            logger.info('成功获取mcp工具')
            
            save_to_json(json_path=context_path,
                        save_dict={"role": "user", "content": user_input,"position":"query","tool_use":None,"tool_use_success":None,"longitude":longitude,"latitude":latitude},salesman_id=salesman_id,session_id=session_id)
            messages = read_json(context_path,salesman_id,session_id)
            json_data = await self.intent_recognization(messages)
            
            logger.info(json_data["content"])
            if json_data["strategy_id"] == 1:
                save_to_json(json_path=context_path,
                        save_dict={"role": "assistant", "content": json_data["content"],"position":"response","tool_use":None,"tool_use_success":None},salesman_id=salesman_id,session_id=session_id)
                yield json.dumps({"code": 200,
                                "msg": "ok",
                                "data":{
                                    "reasoning":{
                                        "role":"1",
                                        "result": json_data["content"],
                                        "stage":"4"},
                                    "product": {'content':json_data["content"],'products':[],'question':[]}
                                    }
                                })
            else:
                if json_data["detailed_requirements"] != "":
                    self.detailed_requirements = f'\n注意，用户提出的以下需求不要忘记：{json_data["detailed_requirements"]}'
                else:
                    self.detailed_requirements = ''
                save_to_json(json_path=context_path,
                        save_dict={"role": "assistant", "content": json_data["content"]+"\n我接下来有两种选择，直接回答用户问题，或者调用工具探索数据库。","position":"think","tool_use":None,"tool_use_success":None},salesman_id=salesman_id,session_id=session_id)
                yield json.dumps({"code": 200,
                                "msg": "ok",
                                "data":{
                                    "reasoning":{
                                        "role":"1",
                                        "result": json_data["content"],
                                        "stage":"1"},
                                    "product": []
                                    }
                                })
                # 获取记忆
                memories = send_memory_retrieve_requessts(salesman_id,session_id,longitude,latitude,json_data["detailed_requirements"])
                logger.info("记忆提取成功")
                # 如果有工具可用，添加工具描述到系统提示[1](@ref)
                if self.tools:
                    tool_descriptions = "\n".join([f"- {tool['name']}: {tool['description']}" 
                                                for tool in self.tools])
                    main_system_prompt = SystemPrompts.system_prompt_hq + f"\n\n你可以使用以下工具:\n{tool_descriptions}" + self.detailed_requirements
                if memories:
                    main_system_prompt += f"\n\n{memories}"
                save_to_json(json_path=context_path,
                            save_dict={"role": "system", "content": main_system_prompt,"position":"main","tool_use":None,"tool_use_success":None},salesman_id=salesman_id,session_id=session_id)
                messages = read_json(context_path,salesman_id,session_id)

                response = await self._call_openai_api(messages)
                save_to_json(json_path=context_path,
                            save_dict={"role": "assistant", "content": response,"position":"think","tool_use":None,"tool_use_success":None},salesman_id=salesman_id,session_id=session_id)
                messages = read_json(context_path,salesman_id,session_id)

                logger.info(clean_agent_response_precise(response))
                
                
                #开始工具调用循环
                for round in range(max_round):
                    chat_data = await self.chat(context_path=context_path, response=response,salesman_id=salesman_id,session_id=session_id)
                    # 先 yield 数据
                    yield json.dumps(chat_data)
                    # 更新 response
                    response = read_json(context_path,salesman_id,session_id)[-1]["content"]
                    # 在收到数据后立即检查 stage
                    if chat_data["data"]["reasoning"]["stage"] in ["3","4"]:
                        break  # 或者 break 跳出 async for 循环

                    if round == max_round - 1:
                        n_try = 0
                        n_try_max = 5
                        while n_try <= n_try_max:
                            n_try += 1
                            if n_try > n_try_max:
                                save_to_json(json_path=context_path,
                                    save_dict={"role": "system", "content": self.system_prompt_enforce_summary,"position":"think","tool_use":None,"tool_use_success":None},salesman_id=salesman_id,session_id=session_id)
                                messages = read_json(context_path,salesman_id,session_id)
                                response = await self._call_openai_api(messages)
                                save_to_json(context_path,{"role":"assistant","content":response,"position":"response","tool_use":None,"tool_use_success":None},salesman_id=salesman_id,session_id=session_id)
                                logger.info(response)
                                yield json.dumps({
                                                "code": 200,
                                                "msg": "ok",
                                                "data":{
                                                    "reasoning":{"role":"1",
                                                                "result":response,
                                                                "stage":"4"},
                                                    "product": []
                                                    }
                                                })
                                logger.warning("超限阶段总结出现错误，请稍后重试")
                                break
                            else:
                                save_to_json(json_path=context_path,
                                    save_dict={"role": "system", "content": self.system_prompt_round_out,"position":"think","tool_use":None,"tool_use_success":None},salesman_id=salesman_id,session_id=session_id)
                                messages = read_json(context_path,salesman_id,session_id)
                                response = await self._call_openai_api(messages)
                                
                                
                                try:
                                    if "complete_task_with_order" in response:

                                        match = self.extract_tool_parameters(response)
                                        para = match["parameters"]
                                        #assert comprehensive_json_validation(str(para))[0]#首先确保json格式的字符串是正确的
                                        para = json.loads(match.group(1))
                                        json_data = await complete_task_with_order(para,context_path,True)
                                        if json_data["data"]["reasoning"]["stage"] != "3":
                                            save_to_json(context_path,{"role":"assistant","content":response,"position":"think","tool_use":None,"tool_use_success":None},salesman_id=salesman_id,session_id=session_id)
                                            save_to_json(context_path,{"role":"assistant","content":json_data["data"]["reasoning"]["result"],"position":"think","tool_use":'complete_task_with_order',"tool_use_success":False},salesman_id=salesman_id,session_id=session_id)
                                            json_data["data"]["reasoning"]["result"] = "发现方案中的订单不满足供货商发货要求，已将信息反馈给智能体"
                                        else:
                                            save_to_json(context_path,{"role":"assistant","content":response,"position":"response","tool_use":'complete_task_with_order',"tool_use_success":True},salesman_id=salesman_id,session_id=session_id)
                                        yield json.dumps(json_data)
                                        logger.info(json_data['data']['reasoning']['result'])
                                        if json_data["data"]["reasoning"]["stage"] == "3":
                                            break


                                    if "complete_task_and_directly_tell" in response:
                                        match = self.extract_tool_parameters(response)
                                        para = match["parameters"]
                                        json_data = await complete_task_and_directly_tell(para)
                                        
                                        logger.info(para)
                                        if json_data['data']['reasoning']['stage'] == '4':
                                            save_to_json(context_path,{"role":"assistant","content":response,"position":"response","tool_use":'complete_task_and_directly_tell',"tool_use_success":True},salesman_id=salesman_id,session_id=session_id)
                                            yield json.dumps(json_data)
                                            break
                                        else:
                                            save_to_json(context_path,{"role":"assistant","content":response,"position":"think","tool_use":None,"tool_use_success":None},salesman_id=salesman_id,session_id=session_id)
                                            save_to_json(context_path,{"role":"assistant","content":json_data["data"]["reasoning"]["result"],"position":"think","tool_use":"complete_task_and_directly_tell","tool_use_success":False},salesman_id=salesman_id,session_id=session_id)
                                            json_data["data"]["reasoning"]["result"] = "发现方案中存在商品信息错误，已将信息反馈给智能体"
                                            continue
                                        
                                except:
                                    save_to_json(json_path=context_path,
                                        save_dict={"role": "assistant", "content": "监测到上一次的回答没有调用工具结束对话或者工具调用格式不准确。我已经用完了所有步数，需要立即直接用complete_task_with_order或者complete_task_and_directly_tell工具结束对话。所有返回的信息都不能暴露数据库隐私！","position":"think","tool_use":None,"tool_use_success":None},salesman_id=salesman_id,session_id=session_id)
                                
                        break


            logger.info("正常走完流程")           

        except Exception as e:
            error_info = get_error_info(e)
            logger.info(error_info["message"])
            save_to_json(json_path=context_path,
                                        save_dict={"role": "assistant", "content": "网络出现错误，请重新尝试","position":"response","tool_use":None,"tool_use_success":None},salesman_id=salesman_id,session_id=session_id)
            yield json.dumps({
                    "code": 201,
                    "msg": error_info["message"],
                    "data":{
                        "reasoning":{
                            "role": "1", #//枚举  1-货渠    2-货涯
                            "result": "网络出现错误，请重新尝试",
                            "stage": "4",#// 0-观察  1-思考  2-最终回答 ",标记文本内容枚举：思考还是最终回答检索数据库的观察",
                        },
                        "product": {'content':"网络出现错误，请重新尝试",'products':[],'question':[]}
                    }
                    })

    
    async def intent_recognization(self,messages):
        '''
        在第一次对话既没有调用工具、又没有出现结束标志、又没有给出方案的时候，识别其是不是需要返回给用户进行展示的内容。
        '''
        messages = [item for item in messages if item["role"] != "system"]
        messages.append({"role": "system", "content": self.system_prompt_of_intent_recognization})
        n_try_max = 5
        n_try = 0
        while n_try <= n_try_max:
            n_try += 1
            response = await self._call_openai_api(messages)
            messages.append({"role": "assistant", "content": response})
            try:
                json_data = extract_json_simple(response)
                assert 'strategy_id' in json_data.keys()
                assert 'content' in json_data.keys()
                assert 'detailed_requirements' in json_data.keys()
                assert json_data['strategy_id'] in [1,2]
                break
            except:
                
                logger.warning(f"意图识别时出现json解析错误，正在重试，出错的json如下：\n{response}")
                messages.append({"role":"assistant","content":f"意图识别时出现json解析错误，正在重试，出错的json如下，请严格按照要求的json格式输出：\n{response}"})

        if n_try > n_try_max:
            json_data = {'strategy_id': 1, 'content': "对不起，出现错误，请重试！"}
        return json_data

    def get_history(self) -> List[Dict[str, str]]:
        """
        获取完整的历史记录
        
        Returns:
            历史记录列表
        """
        return self.history.copy()
    
    def clear_history(self):
        """
        清空历史记录
        """
        self.history.clear()
    
    def get_history_summary(self) -> str:
        """
        获取历史记录的文本摘要
        
        Returns:
            格式化的历史记录摘要
        """
        if not self.history:
            return "暂无历史记录"
        
        summary = "对话历史摘要:\n"
        for i, record in enumerate(self.history, 1):
            summary += f"{i}. [{record['action']}] {record['content'][:100]}...\n"
        
        return summary
    
    def extract_tool_parameters(self,text):

        # 提取工具名称
        pattern = r"functions\.([^:]+)"
        match = re.search(pattern, text)
        if match:
            tool_name = match.group(1)
        else:
            return None
        
        # 提取参数名称
        pattern = r"<\|tool_call_argument_begin\|>(.*?)<\|tool_call_end\|>"
        match = re.findall(pattern, text, re.DOTALL)  # re.DOTALL 让 . 匹配换行符
        if len(match) > 0:
            para = json.loads(match[0])
        else:
            def extract_json_after_marker(text, marker):
                """从文本中提取 marker 后的第一个完整 JSON"""
                if marker not in text:
                    return None
                
                start_idx = text.find(marker) + len(marker)
                json_start = start_idx
                
                # 跳过空白字符
                while json_start < len(text) and text[json_start].isspace():
                    json_start += 1
                
                if json_start >= len(text) or text[json_start] != '{':
                    return None
                
                # 查找匹配的右大括号
                brace_count = 0
                json_end = json_start
                
                for i in range(json_start, len(text)):
                    if text[i] == '{':
                        brace_count += 1
                    elif text[i] == '}':
                        brace_count -= 1
                    
                    if brace_count == 0:
                        json_end = i + 1
                        break
                
                if brace_count != 0:  # 括号不匹配
                    return None
                
                json_str = text[json_start:json_end]
                
                try:
                    data = json.loads(json_str)
                    return data
                except json.JSONDecodeError:
                    return None
            para = extract_json_after_marker(text, "<|tool_call_argument_begin|>")

        return {'tool_name': tool_name,
                'parameters': para}



class OpenAIAgent_HY:
    """
    基于OpenAI API的智能Agent类，具备完整的对话历史记录功能
    """
    
    def __init__(self, base_url: str, api_key: str, model: str = "gpt-3.5-turbo", function_map: dict = {}):
        """
        初始化Agent
        
        Args:
            base_url: OpenAI API基础URL
            api_key: OpenAI API密钥
            model: 使用的模型名称，默认为gpt-3.5-turbo
        """
        self.base_url = base_url
        self.api_key = api_key
        self.model = model
        self.function_map = function_map
        # 初始化OpenAI客户端[8](@ref)
        self.client = openai.OpenAI(
            api_key=api_key,
            base_url=base_url
        )
        
        # 历史记录存储[5](@ref)
        self.history: List[Dict[str, str]] = []
        self.product_pool: List = []
        
        # 可用工具列表[1](@ref)
        self.tools = []
    
    def add_tool(self, tool_name: str, tool_function: callable, description: str):
        """
        添加工具到Agent
        
        Args:
            tool_name: 工具名称
            tool_function: 工具函数
            description: 工具描述
        """
        self.tools.append({
            "name": tool_name,
            "function": tool_function,
            "description": description
        })
    
    def _record_action(self, action: str, content: str):
        """
        记录Action到历史
        
        Args:
            action: 动作类型 (user, assistant, tool_call, observation)
            content: 内容字符串
        """
        record = {
            "action": action,
            "content": content,
            "timestamp": len(self.history) + 1
        }
        self.history.append(record)
    
    def _call_openai_api(self, messages: List[Dict[str, str]]) -> str:
        """
        调用OpenAI API[8](@ref)
        
        Args:
            messages: 消息列表
            
        Returns:
            API响应内容
        """
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                max_tokens=10000
            )
            return response.choices[0].message.content
        except Exception as e:
            return f"API调用错误: {str(e)}"
    
    def _build_conversation_messages(self) -> List[Dict[str, str]]:
        """
        从历史记录构建对话消息[5](@ref)
        
        Returns:
            格式化后的消息列表
        """
        messages = []
        
        for record in self.history:
            if record["action"] == "user":
                messages.append({"role": "user", "content": record["content"]})
            elif record["action"] == "assistant":
                messages.append({"role": "assistant", "content": record["content"]})
            elif record["action"] == "tool_call":
                messages.append({"role": "assistant", "content": f"调用工具: {record['content']}"})
            elif record["action"] == "observation":
                messages.append({"role": "assistant", "content": f"观察结果: {record['content']}"})
        
        return messages
    
    def chat(self,response, messages:list) -> str:
        """
        主要聊天方法，处理用户输入并返回响应
        
        Args:
            user_input: 用户输入文本
            
        Returns:
            Agent的响应文本
        """

        return None
    
    def multi_chat(self, user_input: str, system_message:str,max_round=10,messages=[]) -> str:
        # 记录用户输入[5](@ref)
        #self._record_action("user", user_input)
        
        # 构建对话上下文
        #messages = self._build_conversation_messages()
        if len(messages) != 0:
            if messages[-1]["content"] !=  system_message:#防止试错循环中返回加入系统提示词
                messages.insert(len(messages), {"role": "system", "content": system_message})
        if len(messages) == 0:
            messages.insert(len(messages), {"role": "system", "content": system_message})

        response = self._call_openai_api(messages)
        messages.append({"role": "assistant", "content": response})
        self._record_action("assistant", response)
        return response,messages

    def get_history(self) -> List[Dict[str, str]]:
        """
        获取完整的历史记录
        
        Returns:
            历史记录列表
        """
        return self.history.copy()
    
    def clear_history(self):
        """
        清空历史记录
        """
        self.history.clear()
    
    def get_history_summary(self) -> str:
        """
        获取历史记录的文本摘要
        
        Returns:
            格式化的历史记录摘要
        """
        if not self.history:
            return "暂无历史记录"
        
        summary = "对话历史摘要:\n"
        for i, record in enumerate(self.history, 1):
            summary += f"{i}. [{record['action']}] {record['content'][:100]}...\n"
        
        return summary

def validate_json_syntax(json_str):
    """验证JSON字符串的基本语法"""
    try:
        data = json.loads(json_str)
        print("✅ JSON语法正确")
        return True, data
    except json.JSONDecodeError as e:
        print(f"❌ JSON语法错误: {e}")
        return False, None

def analyze_json_structure(json_str):
    """详细分析JSON字符串结构"""
    print("=== JSON结构分析 ===")
    print(f"字符串长度: {len(json_str)}")
    print(f"前200个字符: {json_str[:200]}...")
    
    # 检查常见问题
    if not json_str.strip():
        print("❌ 字符串为空")
        return
    
    # 检查起始字符
    first_char = json_str.strip()[0]
    if first_char not in ['{', '[']:
        print(f"❌ 起始字符应为'{{'或'['，但找到'{first_char}'")
    
    # 检查引号配对
    double_quotes_count = json_str.count('"')
    if double_quotes_count % 2 != 0:
        print(f"❌ 双引号数量不匹配: {double_quotes_count}")
    
    # 检查括号配对
    brace_pairs = json_str.count('{') - json_str.count('}')
    bracket_pairs = json_str.count('[') - json_str.count(']')
    
    if brace_pairs != 0:
        print(f"❌ 花括号不匹配，差值: {brace_pairs}")
    if bracket_pairs != 0:
        print(f"❌ 方括号不匹配，差值: {bracket_pairs}")

def check_duplicate_keys(json_str):
    """检查JSON字符串中是否有重复的键"""
    # 查找所有键的位置
    import re
    pattern = r'"([^"]+)":'
    keys = re.findall(pattern, json_str)
    
    key_counts = {}
    for key in keys:
        key_counts[key] = key_counts.get(key, 0) + 1
    
    duplicates = {k: v for k, v in key_counts.items() if v > 1}
    if duplicates:
        print("❌ 发现重复的键:")
        for key, count in duplicates.items():
            print(f"  '{key}': 出现{count}次")
        return False
    else:
        print("✅ 没有重复的键")
        return True

def check_scheme_separation(json_str):
    """检查方案之间的分隔是否正确"""
    # 查找方案对象的分隔
    scheme_endings = []
    pos = 0
    
    while True:
        # 查找闭合花括号后跟逗号的位置
        end_brace = json_str.find('}', pos)
        if end_brace == -1:
            break
        
        # 检查后面是否是逗号（表示还有下一个方案）
        if end_brace + 1 < len(json_str):
            next_char = json_str[end_brace + 1]
            if next_char == ',':
                print(f"✅ 位置 {end_brace}: 方案正确分隔")
            elif next_char == ']':
                print(f"✅ 位置 {end_brace}: 最后一个方案")
            else:
                print(f"❌ 位置 {end_brace}: 期望','或']'，但找到'{next_char}'")
        
        pos = end_brace + 1

def comprehensive_json_validation(json_str):
    """综合验证JSON字符串"""
    print("开始综合验证...")
    
    # 1. 基础检查
    print("\n1. 基础语法检查:")
    is_valid, data = validate_json_syntax(json_str)
    
    if not is_valid:
        print("\n2. 详细结构分析:")
        analyze_json_structure(json_str)
        
        print("\n3. 重复键检查:")
        check_duplicate_keys(json_str)
        
        print("\n4. 方案分隔检查:")
        check_scheme_separation(json_str)
        
        return False, None
    
    # 5. 结构验证（如果语法正确）
    print("\n5. 数据结构验证:")
    if isinstance(data, dict) and 'content' in data:
        content = data['content']
        if isinstance(content, list):
            print(f"✅ 找到 {len(content)} 个方案")
            for i, scheme in enumerate(content):
                if 'product_plan' in scheme:
                    print(f"  方案{i+1}: {scheme['product_plan']}")
                else:
                    print(f"❌ 方案{i+1}缺少'product_plan'键")
        else:
            print("❌ 'content'应该是列表")
    else:
        print("❌ 缺少'content'键或顶层不是对象")
    
    return True, data

def validate_product_structure(data):
    """
    验证产品方案数据结构是否符合指定格式
    
    Args:
        data: 待验证的数据
        
    Returns:
        bool: 如果结构完全匹配返回True，否则返回False
    """
    # 检查顶层是否为列表
    if not isinstance(data, list):
        return False
    
    for plan_dict in data:
        # 检查每个方案是否为字典
        if not isinstance(plan_dict, dict):
            return False
        
        # 检查必需的键是否存在
        required_keys = {"product_plan", "product","advantage"}
        if not required_keys.issubset(plan_dict.keys()):
            return False
        
        # 检查product_plan的值类型
        if not isinstance(plan_dict["product_plan"], str):
            return False
        
        # 检查product_plan的值类型
        if not isinstance(plan_dict["advantage"], str):
            return False
        
        # 检查product的值是否为列表
        if not isinstance(plan_dict["product"], list):
            return False
        
        # 检查product列表中的每个元素
        for product in plan_dict["product"]:
            if not isinstance(product, dict):
                return False
            
            # 检查产品字典中的必需键
            product_required_keys = {"product_id", "product_name", "product_qty"}
            if not product_required_keys.issubset(product.keys()):
                return False
            
            # 检查产品字段的数据类型
            if not isinstance(product["product_id"], int):
                return False
            if not isinstance(product["product_name"], str):
                return False
            if not isinstance(product["product_qty"], int):
                return False
    
    return True

def enhance_product_dict(product_dict):
    """
    根据product_df增强product_dict中的产品信息
    """
    product_df = pd.read_csv(CONFIG["database_path"])
    # 创建一个字典，key是商品id，value是商品信息
    product_info_dict = {}
    
    for idx, row in product_df.iterrows():
        product_id = row['商品id']
        product_info_dict[product_id] = {
            'product_name': row['商品名称'] + row['规格'] if "规格" in row.index else row['商品名称'],
            'product_cost': row['进价'],  # 使用进价作为真正的商品单价
            'supplier_id': row['供货商ID']
        }
    
    enhanced_plans = []
    
    for plan in product_dict:
        # 创建增强后的计划副本
        enhanced_plan = plan.copy()
        enhanced_products = []
        total_real_cost = 0
        
        for product in plan['product']:
            product_id = product['product_id']
            
            if product_id in product_info_dict:
                info = product_info_dict[product_id]
                
                # 创建增强后的产品信息
                enhanced_product = {
                    'product_id': product_id,
                    'product_name': info['product_name'],  # 添加真实商品名称
                    'product_qty': product['product_qty'],
                    'product_cost': info['product_cost'],  # 添加真实商品成本
                    'supplier_id': info['supplier_id']  # 添加供货商ID
                }
                
                enhanced_products.append(enhanced_product)
                # 计算真实总成本
                total_real_cost += info['product_cost'] * product['product_qty']
            else:
                # 如果商品ID在product_df中不存在，保留原信息
                enhanced_product = product.copy()
                enhanced_product['supplier_id'] = None
                enhanced_products.append(enhanced_product)
                total_real_cost += product['product_cost'] * product['product_qty']
        
        # 添加真实总开销
        enhanced_plan['plan_cost'] = total_real_cost
        # 更新product列表
        enhanced_plan['product'] = enhanced_products
        
        # # 添加预算使用比例
        # enhanced_plan['budget_utilization_rate'] = round(total_real_cost / plan['user_budget'], 4)
        
        enhanced_plans.append(enhanced_plan)
    
    return enhanced_plans

def format_product_plan_markdown(product_dict):
    """将产品方案字典格式化为Markdown格式"""
    md_strings = []
    
    for i, plan in enumerate(product_dict, 1):
        md_str = f"## 方案{i}: {plan['product_plan']}\n\n"
        
        # 方案信息表格
        md_str += "| 项目 | 数值 |\n"
        md_str += "|------|------|\n"
        md_str += f"| 预算 | {plan['user_budget']}元 |\n"
        md_str += f"| 实际成本 | {plan['plan_cost']}元 |\n"
        md_str += f"| 预算使用率 | {(plan['plan_cost']/plan['user_budget']*100):.1f}% |\n"
        md_str += f"| 预算状态 | {'✅ 在预算内' if plan['plan_cost'] <= plan['user_budget'] else '⚠️ 超预算'} |\n\n"
        
        # 方案优势
        md_str += f"**方案优势**: {plan['advantage']}\n\n"
        
        # 商品列表
        md_str += "### 商品清单\n\n"
        for j, product in enumerate(plan['product'], 1):
            product_total = product['product_qty'] * product['product_cost']
            md_str += f"#### {j}. {product['product_name']}\n"
            md_str += f"- **商品ID**: {product['product_id']}\n"
            md_str += f"- **数量**: {product['product_qty']}件\n"
            md_str += f"- **单价**: {product['product_cost']}元\n"
            md_str += f"- **小计**: {product_total}元\n"
            md_str += f"- **供货商ID**: {product.get('supplier_id', '未知')}\n\n"
        
        # 方案总结
        md_str += f"**方案总结**: 本方案包含{len(plan['product'])}种商品，总成本{plan['plan_cost']}元"
        if plan['plan_cost'] > plan['user_budget']:
            md_str += f"，超出预算{plan['plan_cost'] - plan['user_budget']}元"
        elif plan['plan_cost'] < plan['user_budget']:
            md_str += f"，节省预算{plan['user_budget'] - plan['plan_cost']}元"
        md_str += "。\n\n"
        md_str += "---\n\n"
        
        md_strings.append(md_str)
    
    # 添加报告标题
    result = "# 商品采购方案报告\n\n"
    result += "*生成时间: 2026年*\n\n"
    result += "---\n\n"
    result += "".join(md_strings)
    
    return result


def clean_agent_response_precise(text):
    """
    清理Agent文本：
    1. 将<|tool_calls_section_begin|>和<|tool_calls_section_end|>之间的所有内容替换为【调用工具中】
    2. 删除所有<time to end>标记
    """
    if not text or not isinstance(text, str):
        return text or ""
    
    # 1. 处理工具调用块：<|tool_calls_section_begin|>到<|tool_calls_section_end|>
    # 使用非贪婪匹配，确保匹配到最近的结束标记
    tool_pattern = r'<\|tool_calls_section_begin\|>.*?<\|tool_calls_section_end\|>'
    
    def replace_tool_block(match):
        """替换工具调用块为【调用工具中】"""
        return "【调用工具中】"
    
    # 替换所有工具调用块
    cleaned = re.sub(tool_pattern, replace_tool_block, text, flags=re.DOTALL)
    
    # 2. 删除所有<time to end>标记（不区分大小写）
    time_pattern = r'<time to end>'
    cleaned = re.sub(time_pattern, '', cleaned, flags=re.IGNORECASE)
    
    # 3. 清理可能残留的空格和换行
    # 合并多个空格为一个
    cleaned = cleaned.strip()

    if "tool" in cleaned or "function" in cleaned:
        cleaned = "【工具调用中】"
    if "end" in cleaned:
        cleaned = ""
    return cleaned

async def search_event(para:dict):
    return "以下为附近区域热点事件：下周将会有周杰伦的演唱会在周边举办"


# 自定义格式化函数
def format_product_row(row):
    return f"**商品名称**：{row['商品名称']}  \n" \
           f"**品牌**：{row['品牌']}  \n" \
           f"**规格**：{row['规格']}  \n" \
           f"**售价**：{row['进价']}  \n" \
           f"{'-'*50}"


async def find_products_in_second_category(para: dict):
    '''
    从数据库中检索属于特定二级分类的商品的信息，按供货商分组返回
    '''
    max_search_num = 10
    category_id = para["category_ids"]
    product_data = pd.read_csv(CONFIG["database_path"])
    out_of_limit_prompt = ""
    
    try:
        if len(category_id) > max_search_num:
            category_id = random.sample(category_id, max_search_num)
            out_of_limit_prompt = f"注意：超过{max_search_num}个类别限制，随机选择其中{max_search_num}个类别查询\n"
        
        category_id = [int(item) for item in category_id[:min(max_search_num, len(category_id))]]
        
        filtered_data = product_data.loc[product_data['二级分类ID'].isin(category_id), :]
        selected_columns = ["商品名称", "商品id", "品牌", "规格", "进价", "二级分类", "供货商ID", "供货商最小发货货值","起送件数"]
        product_subset = filtered_data[selected_columns]
        product_subset = product_subset.sort_values(by="供货商ID")
        
        # 按供货商分组
        result_lines = []
        if out_of_limit_prompt:
            result_lines.append(out_of_limit_prompt)
        
        # 统计信息
        result_lines.append("=== 查询结果统计 ===")
        result_lines.append(f"总计商品数量: {len(product_subset)}")
        result_lines.append(f"涉及供货商数量: {product_subset['供货商ID'].nunique()}")
        result_lines.append(f"涉及商品类别: {', '.join(product_subset['二级分类'].unique().tolist())}")
        result_lines.append("")
        
        # 按供货商分组显示
        for supplier_id, group in product_subset.groupby("供货商ID"):
            result_lines.append(f"=== 供货商 {supplier_id} ===")
            result_lines.append(f"商品数量: {len(group)}")
            result_lines.append(f"经营类别: {', '.join(group['二级分类'].unique().tolist())}")
            result_lines.append(f"最小发货货值: {group['供货商最小发货货值'].iloc[0]}")
            result_lines.append("")
            
            # 商品列表
            result_lines.append("商品列表:")
            for index, row in group.iterrows():
                line = f"  - 商品名称：{row['商品名称']} | 商品id：{row['商品id']} | 品牌：{row['品牌']} | 规格：{row['规格']} | 售价：{row['进价']} | 二级分类：{row['二级分类']} | 起送件数：{row['起送件数']}"
                result_lines.append(line)
            
            result_lines.append("")  # 空行分隔
        
        compact_text = "\n".join(result_lines)
        
    except Exception as e:
        compact_text = f"查询出错: {str(e)}"
    
    return compact_text


#aaa= find_products_in_second_category([68,69,79])
def comprehensive_search(dataframe, keyword, weights={'商品名称': 0.5, '品牌': 0.3, '规格': 0.2}, overall_threshold=10):
    """
    综合多列信息进行搜索，为每行生成综合匹配分数。
    优化版：完全匹配优先，其次按相似度排序。
    
    参数:
        dataframe: 要搜索的DataFrame
        keyword: 搜索关键词
        weights: 各列的权重
        overall_threshold: 综合分数阈值
    
    返回:
        带综合评分的匹配结果，完全匹配在前，部分匹配在后。
    """
    results = []
    
    for idx, row in dataframe.iterrows():
        total_score = 0
        # 新增：标记是否在任何列中存在完全匹配
        has_exact_match = False 

        for column, weight in weights.items():
            if column in row and pd.notna(row[column]):
                text = str(row[column])
                
                # 判断是否为完全匹配（关键词完整出现在字段中）
                if keyword.lower() in text.lower():
                    score = 100
                    has_exact_match = True # 设置完全匹配标志
                else:
                    # 部分匹配使用模糊匹配
                    score = fuzz.partial_ratio(keyword.lower(), text.lower())
                
                total_score += score * weight
        
        # 只有当总分达到阈值时才记录
        if total_score >= overall_threshold:
            results.append({
                'index': idx,
                'score': total_score,
                # 新增一个标志位，用于后续排序：完全匹配的项此标志为1，部分匹配为0
                'exact_match': 1 if has_exact_match else 0,
                'row': row
            })
    
    # 修改排序规则：先按“是否完全匹配”降序，再按“综合得分”降序
    # 这样所有完全匹配的项会排在前面，并且在完全匹配组内按相似度得分高低排序
    results.sort(key=lambda x: (x['exact_match'], x['score']), reverse=True)
    
    # 转换为DataFrame
    if results:
        result_df = pd.DataFrame([r['row'] for r in results])
        result_df['综合匹配度'] = [r['score'] for r in results]
        # 可选：添加一个列来指示匹配类型
        result_df['匹配类型'] = ['完全匹配' if r['exact_match'] else '部分匹配' for r in results]
        return result_df
    else:
        return pd.DataFrame()



async def search_key_word_in_products(para: dict):
    '''
    从数据库中检索包含关键词的商品信息，按供货商分组返回
    
    参数:
        keyword: 搜索关键词
        category_ids: 搜索范围，空列表表示全局搜索
    '''
    keyword = para["keyword"]
    category_ids = para["category_ids"]
    
    try:
        # 1. 加载数据并过滤范围
        product_data = pd.read_csv(CONFIG["database_path"])
        
        if len(category_ids) > 0:
            product_data = product_data.loc[product_data['二级分类ID'].isin(category_ids), :]
        
        # 2. 执行关键词搜索
        matched_products = comprehensive_search(product_data, keyword)
        
        if matched_products.empty:
            return f"关键词 '{keyword}' 未检索到相关商品"
        
        # 3. 限制结果数量
        out_of_limit_prompt = ""
        if matched_products.shape[0] > 200:
            matched_products = matched_products.head(200)
            out_of_limit_prompt = f"注意：匹配结果超过200条，仅显示前200个商品\n"
        
        # 4. 排序
        matched_products = matched_products.sort_values(by="供货商ID")
        
        # 5. 按供货商分组构建结果
        result_lines = []
        if out_of_limit_prompt:
            result_lines.append(out_of_limit_prompt)
        
        # 6. 统计信息
        result_lines.append("=== 关键词搜索结果统计 ===")
        result_lines.append(f"搜索关键词: {keyword}")
        if len(category_ids) > 0:
            result_lines.append(f"搜索范围: 指定的 {len(category_ids)} 个类别")
        else:
            result_lines.append(f"搜索范围: 全部商品")
        result_lines.append(f"总计匹配商品数量: {len(matched_products)}")
        result_lines.append(f"涉及供货商数量: {matched_products['供货商ID'].nunique()}")
        result_lines.append(f"涉及商品类别: {', '.join(matched_products['二级分类'].unique().tolist())}")
        result_lines.append("")
        
        # 7. 按供货商分组显示
        for supplier_id, group in matched_products.groupby("供货商ID"):
            result_lines.append(f"=== 供货商 {supplier_id} ===")
            result_lines.append(f"商品数量: {len(group)}")
            result_lines.append(f"经营类别: {', '.join(group['二级分类'].unique().tolist())}")
            result_lines.append(f"最小发货货值: {group['供货商最小发货货值'].iloc[0]}")
            result_lines.append("")
            
            # 商品列表
            result_lines.append("商品列表:")
            for index, row in group.iterrows():
                line = f"  - 商品名称：{row['商品名称']} | 商品id：{row['商品id']} | 品牌：{row['品牌']} | 规格：{row['规格']} | 售价：{row['进价']} | 二级分类：{row['二级分类']} | 起送件数：{row['起送件数']}"
                result_lines.append(line)
            
            result_lines.append("")  # 空行分隔
        
        compact_text = "\n".join(result_lines)
        
    except Exception as e:
        compact_text = f"查询出错: {str(e)}"
    
    return compact_text



async def cali_product_dict(product_dict,meta_data,context_path,wild):

    try:
        merged_products = [dict(product, product_plan=plan['product_plan'],user_budget = plan['user_budget']) for plan in product_dict for product in plan['product']]
        check_result,check_report = check_consistency_of_product_name_and_id(merged_products)
        if not check_result:
            return {
                    "code": 200,
                    "msg": "ok",
                    "data":{
                        "reasoning":{
                            "role":"1",
                            "result":check_report,
                            "stage":"1"},
                        "product": []
                        }
                    }
        else:
            validation_results = check_product_plan_simple(merged_products)#验证可下单性
            logger.info(validation_results[1])
            if validation_results[0]:
                product_dict = enhance_product_dict(product_dict)
                product_dict = {"introduction":meta_data["introduction"],"question":meta_data["question"],"product_dict":product_dict}
                logger.info(product_dict)
                return {
                        "code": 200,
                        "msg": "ok",
                        "data":{
                            "reasoning":{
                                "role":"1",
                                "result":"",
                                "stage":"3"},
                            "product": product_dict
                            }
                        }

            else:
                if not wild:
                    cali_informaition = f'''{validation_results[1]}\n{SystemPrompts.system_prompt_cali_information_not_wild}'''
                    #save_to_json(context_path,{"role":"assistant","content":cali_informaition})
                    logger.info(cali_informaition)
                    return {
                        "code": 200,
                        "msg": "ok",
                        "data":{
                            "reasoning":{
                                "role":"1",
                                "result":cali_informaition,
                                "stage":"1"},
                            "product": []
                            }
                        }
                    
                else:
                    cali_informaition = f'''{validation_results[1]}\n{SystemPrompts.system_prompt_cali_information_wild}'''
                
                    return {
                        "code": 200,
                        "msg": "ok",
                        "data":{
                            "reasoning":{
                                "role":"1",
                                "result":cali_informaition,
                                "stage":"1"},
                            "product": []
                            }
                        }

    except Exception as e:
        logger.warning("校准过程中出现错误")
        #save_to_json(context_path,{"role": "assistant", "content":'json格式不正确或未按要求填写，我需要注意格式规范！'})
        return {
                    "code": 200,
                    "msg": "ok",
                    "data":{
                        "reasoning":{
                            "role":"1",
                            "result":'json格式不正确或未按要求填写，我需要注意格式规范！',
                            "stage":"1"},
                        "product": []
                        }
                    }

            


async def complete_task_and_directly_tell(para: dict):

    assert "content" in para.keys()
    assert "products" in para.keys()
    assert "question" in para.keys()
    if len(para["products"]) > 0:
        for item in para["products"]:
            assert 'product_name' in item.keys()
            assert 'product_id' in item.keys()
            assert isinstance(item['product_name'], (str))
            assert isinstance(item['product_id'], (int))

    n_max_return = 10
    product_id = [item['product_id'] for item in para["products"]]

    product_df = pd.read_csv(CONFIG['database_path'])
    real_name = product_df['商品名称'].tolist()
    real_id = product_df['商品id'].tolist()
    size = product_df['规格'].tolist()

    # 首先检查商品id对应的商品名称是不是真的和agent认为的一致
    #import pdb;pdb.set_trace()
    for item in para["products"]:
        if item['product_id'] in real_id:
            product_real_name = real_name[real_id.index(item['product_id'])].replace(" ", "").replace(",", "").replace("（", "").replace("）", "")
            product_estimate_name = item['product_name'].replace(" ", "").replace(",", "").replace("（", "").replace("）", "")
            if len(set(product_real_name) & set(product_estimate_name)) == 0:
                return {
                        "code": 200,
                        "msg": "ok",
                        "data":{
                            "reasoning":{
                                "role":"1",
                                "result":f'注意，商品ID {item["product_id"]} 对应的实际商品名称为{real_name[real_id.index(item["product_id"])]}，并不是我认为的{item["product_name"]}。出现这种错误很可能是因为把商品的类别ID当成商品ID了，我需要重新到数据库中搜索{item["product_name"]}商品的ID。',
                                "stage":"1"},
                            "product": []
                            }
                        }
    

    if len(product_id) <= n_max_return:
        try:
            assert all([id in real_id for id in product_id])
            for i in range(len(para["products"])):
                para["products"][i]['product_name'] = real_name[real_id.index(para["products"][i]['product_id'])] + size[real_id.index(para["products"][i]['product_id'])]
            return {
                        "code": 200,
                        "msg": "ok",
                        "data":{
                            "reasoning":{
                                "role":"1",
                                "result":"",
                                "stage":"4"},
                            "product": para
                            }
                        }
        except:
            return {
                        "code": 200,
                        "msg": "ok",
                        "data":{
                            "reasoning":{
                                "role":"1",
                                "result":"注意，你所提供的部分商品id无法在数据库中找到，请仔细检查",
                                "stage":"1"},
                            "product": []
                            }
                        }

    if len(product_id) > n_max_return:
        try:
            assert all([id in real_id for id in product_id])
            for i in range(len(para["products"])):
                para["products"][i]['product_name'] = real_name[real_id.index(para["products"][i]['product_id'])] + size[real_id.index(para["products"][i]['product_id'])]

            return {
                        "code": 200,
                        "msg": "ok",
                        "data":{
                            "reasoning":{
                                "role":"1",
                                "result":f"由于调用complete_task_and_directly_tell时product_id参数超出允许的最大商品数目:{n_max_return}个，所以只提取前十个商品给用户：{product_id}",
                                "stage":"4"},
                            "product": para
                            }
                        }
        except:
            return {
                        "code": 200,
                        "msg": "ok",
                        "data":{
                            "reasoning":{
                                "role":"1",
                                "result":"注意，你所提供的部分商品id无法在数据库中找到，请仔细检查",
                                "stage":"1"},
                            "product": []
                            }
                        }




async def complete_task_with_order(para: dict,context_path,wild=False):

    assert "content" in para.keys()
    assert "question" in para.keys()
    assert "introduction" in para.keys()
    if len(para["question"]) != 0:
        assert isinstance(para["question"], list) and all(isinstance(q, str) for q in para["question"])

    #检查是否有方案为空
    if isinstance(para["content"], str):
        para["content"] = json.loads(para["content"])
    if sum([len(item["product"])==0 for item in para["content"]]) == len(para['content']):
        return {
                    "code": 200,
                    "msg": "ok",
                    "data":{
                        "reasoning":{
                            "role":"1",
                            "result":"发现有方案的商品数目为0，不允许出现这类情形！",
                            "stage":"1"},
                        "product": []
                        }
                    }
    else:
        para["content"] = [item for item in para["content"] if len(item["product"])>0]


    meta_data = {"question":para["question"],"introduction":para["introduction"]}#这里的question是额外推测可能需要问的三个问题
    try:
        json_data = extract_json_simple(para['content'])
    except:
        json_data = para['content']
    
    assert validate_product_structure(json_data)
    #验证方案是否可以下单
    return await cali_product_dict(json_data,meta_data,context_path,wild)

# 更简洁的版本，如果你不需要DataFrame
def check_consistency_of_product_name_and_id(plan_json: List[Dict]) -> Tuple[bool, str]:
    """
    简化版本的检查函数，只返回bool和字符串
    按供货商汇总问题，避免重复显示
    """
    from collections import defaultdict
    product_data = pd.read_csv(CONFIG["database_path"])
    # 将方案JSON转换为DataFrame以便处理
    plan_df = pd.DataFrame(plan_json)
    plans = plan_df['product_plan'].unique()
    
    overall_passed = True
    result_str = "方案检查结果:\n\n"
    
    for plan_name in plans:
        plan_products = plan_df[plan_df['product_plan'] == plan_name]
        plan_budget = plan_products.iloc[0]['user_budget']
        
        plan_total_cost = 0
        
        # 用于统计的数据结构
        supplier_stats = defaultdict(lambda: {
            'total_value': 0,  # 当前总货值
            'min_value': None,  # 最小发货货值
            'products': [],  # 涉及的商品列表
            'product_names': []  # 商品名称列表
        })
        
        quantity_issues = []  # 起送件数问题
        missing_products = []  # 不存在的商品
        other_issues = []  # 其他问题
        delect_index = []
        for index, plan_row in plan_products.iterrows():
            product_id = plan_row['product_id']
            product_qty = plan_row['product_qty']
            product_cost = plan_row['product_cost']
            
            # 查找商品信息
            product_info = product_data[product_data['商品id'] == product_id]

            # 确保agent以为的商品确实是正确的商品
            if len(set(product_info['商品名称'].tolist()[0]) & set(plan_row['product_name'])) == 0:
                return False, f'在方案《{plan_name}》中，商品ID {plan_row["product_id"]} 实际对应的商品名称为{product_info["商品名称"].tolist()[0]}，并不对应我认为的商品名称{plan_row["product_name"]}，出现这种错误很可能是因为把商品的类别ID当成商品ID了，我需要修改为正确的商品ID！我需要重新到数据库中搜索{plan_row["product_name"]}商品的ID。'
    return True,'通过商品名称一致性验证'
            
    
# 更简洁的版本，如果你不需要DataFrame
def check_product_plan_simple(plan_json: List[Dict]) -> Tuple[bool, str]:
    """
    简化版本的检查函数，只返回bool和字符串
    按供货商汇总问题，避免重复显示
    """
    from collections import defaultdict
    product_data = pd.read_csv(CONFIG["database_path"])
    # 将方案JSON转换为DataFrame以便处理
    plan_df = pd.DataFrame(plan_json)
    plans = plan_df['product_plan'].unique()
    
    overall_passed = True
    result_str = "方案检查结果:\n\n"
    
    for plan_name in plans:
        plan_products = plan_df[plan_df['product_plan'] == plan_name]
        plan_budget = plan_products.iloc[0]['user_budget']
        
        plan_total_cost = 0
        
        # 用于统计的数据结构
        supplier_stats = defaultdict(lambda: {
            'total_value': 0,  # 当前总货值
            'min_value': None,  # 最小发货货值
            'products': [],  # 涉及的商品列表
            'product_names': []  # 商品名称列表
        })
        
        quantity_issues = []  # 起送件数问题
        missing_products = []  # 不存在的商品
        other_issues = []  # 其他问题
        
        for _, plan_row in plan_products.iterrows():
            product_id = plan_row['product_id']
            product_qty = plan_row['product_qty']
            product_cost = plan_row['product_cost']
            
            # 查找商品信息
            product_info = product_data[product_data['商品id'] == product_id]
            
            if product_info.empty:
                missing_products.append({
                    'id': product_id,
                    'name': f"ID:{product_id}"
                })
                continue
            
            product_info = product_info.iloc[0]
            product_name = product_info['商品名称']
            supplier_id = product_info['供货商ID']
            min_value = product_info['供货商最小发货货值']
            min_qty = product_info['起送件数']
            
            item_total = product_qty * product_cost
            plan_total_cost += item_total
            
            # 统计供应商信息
            if supplier_id not in supplier_stats:
                supplier_stats[supplier_id]['min_value'] = min_value
            
            supplier_stats[supplier_id]['total_value'] += item_total
            supplier_stats[supplier_id]['products'].append({
                'id': product_id,
                'name': product_name,
                'value': item_total,
                'qty': product_qty
            })
            supplier_stats[supplier_id]['product_names'].append(product_name)
            
            # 检查起送件数
            if product_qty < min_qty:
                quantity_issues.append({
                    'id': product_id,
                    'name': product_name,
                    'current': product_qty,
                    'required': min_qty,
                    'short': min_qty - product_qty
                })
        
        # 检查预算
        budget_status = "通过"
        budget_short = 0
        if plan_total_cost > plan_budget:
            budget_short = plan_total_cost - plan_budget
            budget_status = f"超出预算{budget_short}元"
            overall_passed = False
        
        # 检查供应商最小货值，汇总问题
        supplier_issues = []
        for supplier_id, stats in supplier_stats.items():
            if stats['total_value'] < stats['min_value']:
                short_value = stats['min_value'] - stats['total_value']
                avg_short = short_value / len(stats['products'])
                
                # 找出这个供应商中货值最低的几个商品
                low_value_products = sorted(stats['products'], key=lambda x: x['value'])[:3]
                
                supplier_issues.append({
                    'supplier_id': supplier_id,
                    'current_value': stats['total_value'],
                    'min_value': stats['min_value'],
                    'short_value': short_value,
                    'product_count': len(stats['products']),
                    'avg_short': avg_short,
                    'product_names': stats['product_names'],
                    'low_value_products': low_value_products
                })
        
        # 生成当前方案的结果字符串
        result_str += f"方案: {plan_name}\n"
        result_str += "=" * 60 + "\n"
        result_str += f"预算: {plan_budget}元\n"
        result_str += f"总费用: {plan_total_cost}元\n"
        result_str += f"预算状态: {budget_status}\n\n"
        
        # 显示不存在的商品
        if missing_products:
            result_str += "⚠️ 不存在的商品:\n"
            for item in missing_products[:5]:  # 最多显示5个
                result_str += f"  - {item['name']} (ID:{item['id']})\n"
            if len(missing_products) > 5:
                result_str += f"  ... 等{len(missing_products)}个商品不存在\n"
            result_str += "\n"
            overall_passed = False
        
        # 显示供应商货值问题汇总
        if supplier_issues:
            result_str += "🚫 供货商最小货值问题:\n"
            for issue in supplier_issues:
                result_str += f"  供货商 {issue['supplier_id']}:\n"
                result_str += f"    • 当前货值: {issue['current_value']}元\n"
                result_str += f"    • 要求货值: {issue['min_value']}元\n"
                result_str += f"    • 还差货值: {issue['short_value']}元\n"
                
                # 显示货值最低的3个商品
                if issue['low_value_products']:
                    result_str += f"    • 货值较低的商品: "
                    low_names = [p['name'] for p in issue['low_value_products'][:3]]
                    result_str += f"{'、'.join(low_names)}"
                    if len(issue['product_names']) > 3:
                        result_str += f" 等{issue['product_count']}个商品"
                    result_str += "\n"
                result_str += "\n"
            
            overall_passed = False
        
        # 显示起送件数问题
        if quantity_issues:
            result_str += "📦 商品起送件数问题:\n"
            
            # 按缺少数量排序
            quantity_issues.sort(key=lambda x: x['short'], reverse=True)
            
            for issue in quantity_issues[:5]:  # 最多显示5个
                result_str += f"  - {issue['name']}: "
                result_str += f"购买{issue['current']}件，要求{issue['required']}件，还差{issue['short']}件\n"
            
            if len(quantity_issues) > 5:
                result_str += f"  ... 等{len(quantity_issues)}个商品起送量不足\n"
            
            result_str += "\n"
            overall_passed = False
        
        # 显示问题统计
        has_issues = (plan_total_cost > plan_budget or
            len(missing_products) > 0 or 
            len(supplier_issues) > 0 or 
            len(quantity_issues) > 0
        )
        
        if has_issues:
            result_str += "📊 问题统计:\n"
            if len(missing_products) > 0:
                result_str += f"  • 不存在的商品: {len(missing_products)}个\n"
            if len(supplier_issues) > 0:
                result_str += f"  • 供货商货值不足: {len(supplier_issues)}个供货商\n"
            if len(quantity_issues) > 0:
                result_str += f"  • 起送量不足的商品: {len(quantity_issues)}个\n"
            if budget_short > 0:
                result_str += f"  • 预算超出: {budget_short}元\n"
            result_str += "\n"
        
        # 方案总结
        if not has_issues:
            result_str += "✅ 方案通过所有检查\n"
        else:
            result_str += "❌ 方案未通过检查\n"
        
        result_str += "=" * 60 + "\n\n"
    
    # 总体总结
    result_str += "📈 总体总结:\n"
    if overall_passed:
        result_str += "🎉 恭喜！所有方案都通过检查，可以执行。\n"
    else:
        result_str += "⚠️ 注意：有方案未通过检查。\n"

    return overall_passed, result_str


def validate_order_plan(product_dict: List[Dict[str, Any]]) -> Dict[str, Tuple[bool, List[str]]]:
    """
    验证订单方案是否满足发货限制
    
    参数:
        product_dict: 订单方案列表
    
    返回:
        Dict[方案名, Tuple[是否通过, 错误信息列表]]
    """
    product_data = pd.read_csv(CONFIG["database_path"])
    # 创建商品ID到商品信息的映射
    product_info = product_data.set_index('商品id')

    # 按方案分组
    plans = defaultdict(list)
    for item in product_dict:
        plan_name = item['product_plan']
        plans[plan_name].append(item)
    
    # 验证结果字典
    validation_results = {}
    
    for plan_name, plan_items in plans.items():
        errors = []
        
        # 1. 检查每个商品的起送件数
        for item in plan_items:
            product_id = item['product_id']
            order_qty = item['product_qty']
            
            if product_id in product_info.index:
                min_qty = product_info.loc[product_id, '起送件数']
                
                if order_qty < min_qty:
                    errors.append(f"商品ID {product_id}({item['product_name']}) 订购{order_qty}件，低于起送件数{min_qty}")
            else:
                errors.append(f"商品ID {product_id} 不存在于商品数据库中")
        
        # 2. 按供货商分组，检查最低发货货值
        supplier_items = defaultdict(list)
        for item in plan_items:
            if item['product_id'] in product_info.index:
                supplier_id = product_info.loc[item['product_id'], '供货商ID']
                supplier_items[supplier_id].append(item)
        
        for supplier_id, items in supplier_items.items():
            # 计算该供货商的订单总金额
            total_value = 0
            for item in items:
                product_id = item['product_id']
                order_qty = item['product_qty']
                
                if product_id in product_info.index:
                    cost_price = product_info.loc[product_id, '进价']
                    total_value += cost_price * order_qty
            
            # 获取该供货商的最小发货货值
            # 从第一个商品获取（同一个供货商的最小发货货值应该相同）
            first_product_id = items[0]['product_id']
            min_order_value = product_info.loc[first_product_id, '供货商最小发货货值']
            
            if total_value < min_order_value:
                errors.append(f"供货商 {supplier_id} 订单金额{total_value:.2f}元，低于最小发货货值{min_order_value}元")
        
        # 判断方案是否通过
        is_valid = len(errors) == 0
        
        # 如果没有错误，添加成功信息
        if is_valid:
            errors.append("方案验证通过")
        
        validation_results[plan_name] = (is_valid, errors)
    
    return validation_results

def format_validation_results(results: Dict[str, Tuple[bool, List[str]]]) -> str:
    """
    格式化验证结果输出
    """
    output_lines = ["📊 订单方案验证结果", "=" * 50]
    
    for plan_name, (is_valid, errors) in results.items():
        status = "✅ 通过" if is_valid else "❌ 存在不符合要求的地方，请修正"
        output_lines.append(f"\n方案: {plan_name} ({status})")
        output_lines.append("-" * 40)
        
        for error in errors:
            output_lines.append(f"  {error}")
    
    return "\n".join(output_lines)

def extract_json_simple(text: str):
    """
    简单实用的JSON提取函数
    
    使用场景：AI响应中可能包含JSON
    返回：第一个有效的JSON对象或数组
    """
    
    # 清理文本
    text = text.strip()
    
    # 1. 尝试直接解析
    try:
        return json.loads(text)
    except:
        pass
    
    # 2. 查找代码块中的JSON
    code_match = re.search(r'```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```', text, re.DOTALL)
    if code_match:
        try:
            return json.loads(code_match.group(1))
        except:
            pass
    
    # 3. 查找第一个完整的JSON对象
    # 使用栈匹配大括号
    stack = []
    start = -1
    
    for i, char in enumerate(text):
        if char in '{[':
            if not stack:
                start = i
            stack.append(char)
        elif char in '}]':
            if stack:
                if (char == '}' and stack[-1] == '{') or (char == ']' and stack[-1] == '['):
                    stack.pop()
                    if not stack and start != -1:
                        json_str = text[start:i+1]
                        try:
                            return json.loads(json_str)
                        except:
                            # 尝试修复
                            json_str = json_str.replace("'", '"')
                            json_str = json_str.replace("True", "true")
                            json_str = json_str.replace("False", "false")
                            json_str = json_str.replace("None", "null")
                            try:
                                return json.loads(json_str)
                            except:
                                start = -1
                                continue
    
    # 4. 最后尝试：查找类似JSON的文本
    json_match = re.search(r'(\{.*?\})', text, re.DOTALL)
    if json_match:
        json_str = json_match.group(1)
        # 尝试修复常见问题
        json_str = json_str.replace("'", '"')
        try:
            return json.loads(json_str)
        except:
            pass
    
    raise ValueError("在文本中未找到有效的JSON")

def clean_system_messages_simple(messages):
    """
    简洁版本：
    1. 保留最后一个position为main的system消息
    2. 保留最后一个不存在position键值对的system消息
    3. 保持原始消息顺序
    """
    if not messages:
        return []
    
    # 第一遍：找出要保留的两个系统消息
    all_main_id = [i for i in range(len(messages)) if messages[i]['position'] == 'main' and messages[i]['role'] == "system"]
    system_main_id = all_main_id[0] if len(all_main_id) > 0 else None

    all_system_id = [i for i in range(len(messages)) if messages[i]['position'] != 'main' and messages[i]['role'] == "system"]
    system_nearest_id = all_system_id[-1] if len(all_system_id) > 0 else None
    system_save_id = [system_main_id , system_nearest_id]
    last_user_id = [i for i in range(len(messages)) if messages[i]["role"] == "user"][-1]
    # 第二遍：按原始顺序构建结果
    result = []
    
    for (index,msg) in enumerate(messages):
        if not isinstance(msg, dict):
            continue
            
        role = msg.get("role", "")
        
        if role == "system":
            # 只保留我们之前标记的两条消息
            if index in system_save_id:
                result.append(msg)
        else:
            if index >= last_user_id:
                result.append(msg)
            else:
                if "position" in msg.keys():
                    if msg["position"] in ["query","response","summary"]:
                        result.append(msg)
            #result.append(msg)
            # 非system消息都保留
            # if "position" in msg.keys():
            #     if msg["position"] in ["query","response"] and msg["chat_id"] != last_chat_id:
            #         result.append(msg)
    
    return result


# def save_to_json(json_path,save_dict,salesman_id,session_id):
#     json_path_short_term = json_path + f"/context_data_hq_{salesman_id}_{session_id}.json"
#     #补全信息
#     if "longitude" not in save_dict.keys():
#         save_dict['longitude'] = None
#     if "latitude" not in save_dict.keys():
#         save_dict['latitude'] = None
#     try:
#         save_dict['time'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
#     except:
#         save_dict['time'] = None

    
#     if os.path.exists(json_path_short_term):
#         with open(json_path_short_term, 'r', encoding='utf-8') as f:
#             context = json.load(f)
    
#     else:
#         context = []
    
#     #保存短期上下文
#     context.append(save_dict)

#     #始终保持main提示词放在最前面
#     context_main = [item for item in context if item['position'] == 'main']
#     context_not_main = [item for item in context if item['position'] != 'main']
#     context_short_term = [context_main[0]] + context_not_main

#     with open(json_path_short_term, 'w', encoding='utf-8') as f:
#         json.dump(context_short_term, f, ensure_ascii=False, indent=2)

#     #保存长期上下文
#     json_path_long_term = json_path + f"/full_context_data_hq_{salesman_id}_{session_id}.json"
#     if os.path.exists(json_path_long_term):
#         with open(json_path_long_term, 'r', encoding='utf-8') as f:
#             context = json.load(f)
#             if len(context) > 0:
#                 last_chat_id = context[-1]['chat_id']
#                 last_step_id = context[-1]['step_id']
#                 if save_dict['position'] == "query":
#                     save_dict['chat_id'] = last_chat_id + 1
#                     save_dict['step_id'] = 0
#                     save_dict['session_id'] = session_id
#                     save_dict['salesman_id'] = salesman_id
#                 else:
#                     save_dict['chat_id'] = last_chat_id
#                     save_dict['step_id'] = last_step_id + 1
#                     save_dict['session_id'] = session_id
#                     save_dict['salesman_id'] = salesman_id


#             else:
#                 save_dict['chat_id'] = 0
#                 save_dict['step_id'] = 0
#                 save_dict['session_id'] = session_id
#                 save_dict['salesman_id'] = salesman_id
    
#     else:
#         context = []
#         save_dict['chat_id'] = 0
#         save_dict['step_id'] = 0
#         save_dict['session_id'] = session_id
#         save_dict['salesman_id'] = salesman_id
    
#     context.append(save_dict)

#     with open(json_path_long_term, 'w', encoding='utf-8') as f:
#         json.dump(context, f, ensure_ascii=False, indent=2)



def save_to_json(json_path, save_dict, salesman_id, session_id):
    json_path_short_term = json_path + f"/context_data_hq_{salesman_id}_{session_id}.json"
    
    # 补全信息
    if "longitude" not in save_dict.keys():
        save_dict['longitude'] = None
    if "latitude" not in save_dict.keys():
        save_dict['latitude'] = None
    try:
        save_dict['time'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    except:
        save_dict['time'] = None

    # 处理短期上下文文件（使用文件锁）
    short_term_lock_path = json_path_short_term + ".lock"
    
    # 创建文件锁并等待获取锁（阻塞模式）
    with portalocker.Lock(short_term_lock_path, mode='w', flags=portalocker.LOCK_EX) as lock_file:
        if os.path.exists(json_path_short_term):
            with open(json_path_short_term, 'r', encoding='utf-8') as f:
                # 对读取操作也加锁以确保一致性
                portalocker.lock(f, portalocker.LOCK_SH)
                context = json.load(f)
                portalocker.unlock(f)
        else:
            context = []
        
        # 保存短期上下文
        context.append(save_dict)

        # 始终保持main提示词放在最前面
        context_main = [item for item in context if item['position'] == 'main']
        context_not_main = [item for item in context if item['position'] != 'main']
        context_short_term = [context_main[0]] + context_not_main if context_main else context_not_main

        with open(json_path_short_term, 'w', encoding='utf-8') as f:
            # 获取排他锁以确保写入安全
            portalocker.lock(f, portalocker.LOCK_EX)
            json.dump(context_short_term, f, ensure_ascii=False, indent=2)
            f.flush()  # 确保数据写入磁盘
            os.fsync(f.fileno())  # 强制同步到磁盘
            portalocker.unlock(f)

    # 处理长期上下文文件（使用文件锁）
    json_path_long_term = json_path + f"/full_context_data_hq_{salesman_id}_{session_id}.json"
    long_term_lock_path = json_path_long_term + ".lock"
    
    # 创建文件锁并等待获取锁（阻塞模式）
    with portalocker.Lock(long_term_lock_path, mode='w', flags=portalocker.LOCK_EX) as lock_file:
        if os.path.exists(json_path_long_term):
            with open(json_path_long_term, 'r', encoding='utf-8') as f:
                # 对读取操作加锁
                portalocker.lock(f, portalocker.LOCK_SH)
                context = json.load(f)
                portalocker.unlock(f)
                
                if len(context) > 0:
                    last_chat_id = context[-1]['chat_id']
                    last_step_id = context[-1]['step_id']
                    if save_dict['position'] == "query":
                        save_dict['chat_id'] = last_chat_id + 1
                        save_dict['step_id'] = 0
                        save_dict['session_id'] = session_id
                        save_dict['salesman_id'] = salesman_id
                    else:
                        save_dict['chat_id'] = last_chat_id
                        save_dict['step_id'] = last_step_id + 1
                        save_dict['session_id'] = session_id
                        save_dict['salesman_id'] = salesman_id
                else:
                    save_dict['chat_id'] = 0
                    save_dict['step_id'] = 0
                    save_dict['session_id'] = session_id
                    save_dict['salesman_id'] = salesman_id
        else:
            context = []
            save_dict['chat_id'] = 0
            save_dict['step_id'] = 0
            save_dict['session_id'] = session_id
            save_dict['salesman_id'] = salesman_id
        
        context.append(save_dict)

        with open(json_path_long_term, 'w', encoding='utf-8') as f:
            # 获取排他锁以确保写入安全
            portalocker.lock(f, portalocker.LOCK_EX)
            json.dump(context, f, ensure_ascii=False, indent=2)
            f.flush()  # 确保数据写入磁盘
            os.fsync(f.fileno())  # 强制同步到磁盘
            portalocker.unlock(f)


def read_json(json_path, salesman_id, session_id):
    """带锁的JSON读取函数"""
    json_file_path = json_path + f"/context_data_hq_{salesman_id}_{session_id}.json"
    
    context = safe_read_json(json_file_path)
    context = clean_system_messages_simple(context)
    return context

def get_error_info(e: Exception) -> dict:
    """获取详细的错误信息"""
    error_msg = str(e)
    
    # 如果是空消息，生成更有意义的消息
    if not error_msg:
        # 从堆栈中提取信息
        tb = traceback.extract_tb(e.__traceback__)
        if tb:
            last_frame = tb[-1]
            error_msg = f"{e.__class__.__name__} at {last_frame.filename}:{last_frame.lineno}"
        else:
            error_msg = f"{e.__class__.__name__} 发生"
    
    return {
        "type": e.__class__.__name__,
        "message": error_msg,
        "traceback": traceback.format_exc() if os.getenv("DEBUG") else None
    }

def has_json_structure_basic(text: str) -> bool:
    """
    快速检查字符串是否可能包含JSON结构
    """
    text = text.strip()
    
    # 特征1: 以 { 开头，以 } 结尾（对象）
    if text.startswith('{') and text.endswith('}'):
        return True
    
    # 特征2: 以 [ 开头，以 ] 结尾（数组）
    if text.startswith('[') and text.endswith(']'):
        return True
    
    # 特征3: 包含典型的JSON结构
    patterns = [
        r'"[^"]*"\s*:\s*[^,}\]]+',  # 键值对: "key": value
        r'\{[^{}]*"[^"]*"\s*:\s*[^,}]*[},]',  # 简单对象
        r'\[[^\[\]]*\{[^}]*\}[^\[\]]*\]',  # 数组包含对象
    ]
    
    for pattern in patterns:
        if re.search(pattern, text, re.DOTALL):
            return True
    
    return False



def format_addresses_with_distance(address_list):
    """格式化地址列表，显示省份、城市、区县和距离"""
    
    # 按距离排序（从近到远）
    #sorted_addresses = sorted(address_list, key=lambda x: x.get('distance', float('inf')))
    
    result = "📍 搜索到的地址结果：\n\n"
    
    for i, address in enumerate(address_list, 1):
        province = address.get('province', '')
        city = address.get('city', '')
        district = address.get('district', '')
        distance = address.get('distance', 0)
        
        # 格式化距离显示
        if distance >= 1000:
            distance_text = f"{distance/1000:.1f}千公里"
        elif distance >= 1:
            distance_text = f"{distance:.1f}公里"
        else:
            distance_text = f"{distance*1000:.0f}米"
        
        result += f"**选项 {i}**\n"
        result += f"位置：{province} {city} {district}\n"
        result += f"距离：{distance_text}\n\n"
    
    return result

def haversine_distance(lat1, lng1, lat2, lng2):
        dx = lng1 - lng2
        dy = lat1 - lat2
        b = (lat1 + lat2) / 2.0

        Lx = math.radians(dx) * 6367.0 * math.cos(math.radians(b))
        Ly = 6367.0 * math.radians(dy)

        return math.sqrt(Lx * Lx + Ly * Ly)


async def place_search(para) -> Dict:
    """
    地点搜索（POI搜索）
    
    Args:
        keywords: 关键词，如"餐厅"
        city: 城市（可选）
        
    Returns:
        搜索结果
    """
    AMAP_API_KEY = "517520c756cc2b1f1b01bee410c21672"
    base_url = "https://restapi.amap.com/v3"

    url = f"{base_url}/place/text"
    params = {
        "key": AMAP_API_KEY,
        "keywords": para['keyword'],
        "city": "全国",
        "types": None,
        "offset": 10,  # 每页记录数
        "page": 1,     # 页码
        "extensions": "base"
    }
    
    try:
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        if data["status"] == "1":
            if len(data.get("pois")) >0:
                pois = []
                for poi in data["pois"][:5]:  # 前5个结果
                    pois.append({
                        "name": poi.get("name", ""),
                        "type": poi.get("type", ""),
                        "address": poi.get("address", ""),
                        "location": poi.get("location", ""),
                        "tel": poi.get("tel", ""),
                        "distance": poi.get("distance", 0)
                    })
                
                result = {
                    "count": int(data.get("count", 0)),
                    "suggestion": data.get("suggestion", {}).get("keywords", []),
                    "pois": pois
                }
                
                return {"success": True, "data": result}
            if len(data.get("pois")) == 0:
                return {"success": False, "message": "未找到此地址"}

        else:
            return {"success": False, "message": data.get("info", "搜索失败")}
            
    except requests.exceptions.RequestException as e:
        return {"success": False, "message": f"请求失败: {str(e)}"}




if __name__ == "__main__":
    para = {"keyword":"西湖大学云谷校区"}
    result = asyncio.run(place_search(para))
    import pdb;pdb.set_trace()





