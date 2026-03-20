from utils.logger import logger
import openai
from typing import List, Dict, Any, Optional, Tuple
import json
import pandas as pd
import re
from fuzzywuzzy import fuzz, process
import os
from service.logic.config.load_config import load_config
import json
import re
import traceback
from openai import AsyncOpenAI
from utils.logger import logger
import asyncio
from fastmcp import Client
from service.logic.pure_algo.subagents.store_keeper.prompts_store_keeper import SystemPrompts
import portalocker
from service.logic.pure_algo.utils.safe_deal_json import safe_read_json
import math
import copy
from datetime import date, datetime
from service.logic.pure_algo.utils.get_product_data import get_product_data_use_keyword_comprehensive_with_commission,get_product_data_use_ids_comprehensive,get_product_data_use_category_comprehensive
CONFIG = load_config()


class OpenAIAgent_STORE_KEEPER:
    """
    基于OpenAI API的智能Agent类，具备完整的对话历史记录功能
    """
    
    def __init__(self, base_url: str, api_key: str, salesman_id:str,session_id:str,request_id:str,longitude:str,latitude:str,type:str,category:str,category_level:str,model: str = "gpt-3.5-turbo"):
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
        self.today_date = date.today()

        self.function_map = {"turn_to_home_page":turn_to_home_page,
                             "search_key_word_in_products":search_key_word_in_products}
        self.para_main = {"category":category,"category_level":category_level,
        "salesman_id":salesman_id,
        "longitude":longitude,
        "latitude":latitude,
        "type":type}
        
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


        # 第一个工具 查看类别主页商品的工具
        self.add_tool("turn_to_home_page", turn_to_home_page, '''这是一个在数据库主页中将数据库页码翻动到指定页面的工具，调用这个函数的时机为：当你认为目前页面中的商品已经无法满足需求，需要补充查看新的商品时。
        该工具需要的关键参数为一个包含"page_id"为键的字典，"page_id"的值为你想查看的页码（int格式）
        以下为调用示例：
        历史上下文：你已经查看了第一页的内容，但是仍然没有找到符合要求的商品
        工具调用范例：<|tool_call_begin|>functions.turn_to_home_page:num<|tool_call_argument_begin|>{"page_id":2}<|tool_call_end|>
        注意，此函数一次只能查看一面内容，不得一次输入多个页码。''',False)

        # 第二个工具 在类别主页进行关键词搜索
        self.add_tool("search_key_word_in_products", search_key_word_in_products, '''这是一个在数据库中进行关键词搜索的工具，调用这个函数的时机为：当需要进行关键词检索时，如需要对品牌、商品名称、商品规格等进行筛选时，可以为你快速返回查询结果。
        该工具需要的关键参数为一个包含"keyword"和"page_id"为键的字典，"keyword"为你需要搜索的关键词（str格式），"page_id"的值为你想查看的页码（int格式）
        以下为调用示例：
        历史上下文：需要搜索“统一”品牌的商品。
        工具调用范例：<|tool_call_begin|>functions.search_key_word_in_products:num<|tool_call_argument_begin|>{"keyword":"统一","page_id":2}<|tool_call_end|>
        注意，此函数一次只能查看一面内容，不得一次输入多个页码。''',False)

        # 第三个工具 整理商品并反馈给智能体客服的工具
        self.add_tool("complete_task_and_give_products", complete_task_and_give_products, '''这是一个用于整理商品清单并反馈给客服的工具，调用这个函数的时机为：当你认为目前已经可以提供满足客服需求的商品时，你可以调用此工具。此工具一旦调用，意味着任务的结束。
        该工具需要的关键参数为一个包含"content"和"products"为键的字典，"content"的值为你想要额外告知智能体的内容（str）,"products"对应的值为你所整理的商品列表。"products"列表中的每一个元素为一个字典，字典中包含"product_name"（商品名称，str格式）以及"product_id"（商品id，int格式）。当你认为没有合适的商品进行推荐的时候，请你返回空的"products"列表并在"content"中说明原因。
        注意"content"中的内容需要是完整的句子，要以句号结尾，不要使用冒号等符号让句子不完整。
        以下为调用示例：
        历史上下文：客服表示需要牛奶，并且你已经获取了所有符合需求的商品的信息，并打算整理商品清单向智能体客服进行反馈。
        工具调用范例：<|tool_call_begin|>functions.complete_task_and_give_products:num<|tool_call_argument_begin|>{"content":"将多个库存充足的主流品牌牛奶进行了汇总","products":[{"product_name":商品名称(str),"product_id":商品id(int)},...(其它满足要求的商品)]}<|tool_call_end|>
        历史上下文：客服表示需要哈罗牌方便面，而经过查询数据库，并未发现哈罗牌的方便面。
        工具调用范例：<|tool_call_begin|>functions.complete_task_and_give_products:num<|tool_call_argument_begin|>{"content":"未发现哈罗牌方便面，可能未上架","products":[]}<|tool_call_end|>
        历史上下文：客服表示需要统一方便面，但是你发现所有售卖统一方便面的供应商均已没有库存了。
        工具调用范例：<|tool_call_begin|>functions.complete_task_and_give_products:num<|tool_call_argument_begin|>{"content":"统一方便面暂时库存不足，请稍后重新查询。","products":[]}<|tool_call_end|>
        历史上下文：客服表示需要方便面的主流品牌的汇总。
        工具调用范例：<|tool_call_begin|>functions.complete_task_and_give_products:num<|tool_call_argument_begin|>{"content":"平台现有的方便面的主流品牌有...","products":[给出一些商品作为例子]}<|tool_call_end|>''',False)
        

        self.system_prompt = SystemPrompts.system_prompt_store_keeper
        self._first_home_page_information = None
        # first_home_page_information = asyncio.run(turn_to_home_page(para={"page_id":1},para_main=self.para_main))
        #import pdb;pdb.set_trace()
        # self.system_prompt += f'\n\n以下是数据库主页的第一页内容（系统自动展示，并不是数据库的所有商品，需要额外查看则需要调用工具进行翻页）：\n{first_home_page_information}'
        self.system_prompt_interval_when_tool_not_used = SystemPrompts.system_prompt_interval_when_tool_not_used
        self.system_prompt_round_out = SystemPrompts.system_prompt_round_out
        self.server_url = CONFIG['url_server']
        self.n_try_to_give_order = 0

        self.prompt_tokens = 0
        self.completion_tokens = 0

        self.session_id = session_id
        self.salesman_id = salesman_id
        self.request_id = request_id

        self.role = "商品数据库管理员"
        
    async def initialize(self):
        """异步初始化方法，用于执行所有需要在对象创建后进行的异步操作"""
        
        self._first_home_page_information = await turn_to_home_page(para={"page_id": 1}, para_main=self.para_main)
        if len(self._first_home_page_information) != 0:
            self.system_prompt += f'\n\n以下是数据库主页的第一页内容（系统自动展示，并不是数据库的所有商品，需要额外查看则需要调用工具进行翻页）：\n{self._first_home_page_information}'
        else:
            self.system_prompt += f'\n\n注意！！！ 最新消息，发现数据库中无商品，请立即告知业务员。'
        # 这里可以添加其他需要异步初始化的步骤
        return self

    @classmethod
    async def create(cls, base_url: str, api_key: str, salesman_id: str, session_id: str,request_id: str, longitude:str,latitude:str,type:str, category: str,category_level: str, model: str = "gpt-3.5-turbo"):
        """异步工厂方法，用于创建并完全初始化一个实例"""
        # 1. 同步创建实例（调用__init__）
        instance = cls(base_url, api_key, salesman_id, session_id, request_id, longitude,latitude,type,category,category_level, model)
        # 2. 异步初始化实例
        await instance.initialize()
        # 3. 返回完全准备好的实例
        return instance
    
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
            if "qwen" in self.model:
                response = await asyncio.wait_for(
                self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    max_tokens=8000,
                    extra_body={"enable_thinking":False}
                ),
                timeout=120.0  # 超时时间，单位是秒（浮点数）
                )
            else:
                response = await asyncio.wait_for(
                self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    max_tokens=8000
                ),
                timeout=120.0  # 超时时间，单位是秒（浮点数）
                )

            prompt_tokens = response.usage.prompt_tokens
            completion_tokens = response.usage.completion_tokens
            self.prompt_tokens += prompt_tokens
            self.completion_tokens += completion_tokens

            return response.choices[0].message.content
        except Exception as e:
            return f"API调用错误: {str(e)}"
    
    
    async def call_mcp_tool(self,tool_name,para):
        try:
            async with Client(self.server_url) as client:
                observation = await client.call_tool(
                    tool_name, 
                    para,
                    timeout=5
                )

            assert observation.content[0].text is not None
            observation = f"调用工具 {tool_name} 观察到结果：\n{observation.content[0].text}"
        # 首先尝试捕获你已知的特定异常
        except (TimeoutError, ConnectionError) as e: 
            print(f"网络相关错误: {e}")
            observation = '网络连接问题，请检查网络后重试'
        # 然后使用 Exception 作为最后的保障，捕获其他未预料到的错误
        except Exception as e: 
            print(f"工具调用出错: {e}")
            observation = '工具调用出错，请重试'
        return observation
        
    async def chat(self,response, context_path:str) -> str:
        """
        主要聊天方法，处理用户输入并返回响应
        
        Args:
            user_input: 用户输入文本
            
        Returns:
            Agent的响应文本
        """

        logger.info(response)
        messages = read_json(self.today_date,context_path,self.salesman_id,self.session_id,self.request_id)
        if self.tools and "functions" in response:
            #首先检查是否调用了多个工具
            if response.count("functions") > 1:
                logger.info("一次只允许调用单个工具，检测到多工具调用，重新生成响应")
                save_to_json(self.today_date,context_path,{"role":"assistant","content":"一次只允许调用单个工具，检测到多工具调用，重新生成响应","position":"think","tool_use":None,"tool_use_success":None},self.salesman_id,self.session_id,self.request_id)
                
            #首先判断是否存在结束标志
            if "functions.complete_task_and_give_products" in response:
                try:
                    #pattern = r'<\|tool_call_argument_begin\|>(.*?)<\|tool_call_end\|>'
                    match = self.extract_tool_parameters(response)
                    para = match["parameters"]

                    json_data = await complete_task_and_give_products(para,self.para_main)
                    if json_data["end_index"] != "1":
                        save_to_json(self.today_date,context_path,{"role":"assistant","content":json_data["result"],"position":"think","tool_use":"complete_task_with_order","tool_use_success":False},self.salesman_id,self.session_id,self.request_id)
                        tool_used = True
                        self.n_try_to_give_order += 1
                        return json_data# 关键：执行后直接返回
                    else:
                        save_to_json(self.today_date,context_path,{"role":"assistant","content":json_data["result"],"position":"response","tool_use":"complete_task_with_order","tool_use_success":True},self.salesman_id,self.session_id,self.request_id)
                        
                        tool_used = True

                        return json_data# 关键：执行后直接返回

                except Exception as e:

                    observation = f'''工具 complete_task_and_give_products 执行错误: {e} \n请确认调用工具的格式'''
                    
                    logger.info(observation)
                    save_to_json(self.today_date,json_path=context_path,
                                    save_dict={"role": "assistant", "content": observation,"position":"think","tool_use":"complete_task_with_order","tool_use_success":False},salesman_id=self.salesman_id,session_id=self.session_id,request_id=self.request_id)
                    messages = read_json(self.today_date,context_path,self.salesman_id,self.session_id,self.request_id)
                    response = await self._call_openai_api(messages)
                    save_to_json(self.today_date,json_path=context_path,
                                    save_dict={"role": "assistant", "content": response,"position":"think","tool_use":None,"tool_use_success":None},salesman_id=self.salesman_id,session_id=self.session_id,request_id=self.request_id)
                    tool_used = True
                    return {"result":response,"end_index":"0"}

            
            
            tool_used = False
            tools_no_end = [item for item in self.tools if item["name"] not in ["complete_task_and_give_products"]]
            for tool in tools_no_end:
                if f'functions.{tool["name"]}' in response:
                    try:
                        if not tool['mcp_indicator']:#非mcp工具
                            #提取参数
                            logger.info("+++++++++++++++++++进入工具调用的try+++++++++++++++++++++")
                            match = self.extract_tool_parameters(response)
                    
                            if match is None:
                                observation = f"调用工具 {tool['name']} 的格式出错，注意，工具调用格式中的三个半角括号为<|tool_call_begin|>、<|tool_call_argument_begin|>以及<|tool_call_end|>，不要额外加入任何符号"
                                save_to_json(self.today_date,json_path=context_path,
                                            save_dict={"role": "assistant", "content": observation,"position":"think","tool_use":tool["name"],"tool_use_success":False},salesman_id=self.salesman_id,session_id=self.session_id,request_id=self.request_id)
                                messages = read_json(self.today_date,context_path,self.salesman_id,self.session_id,self.request_id)
                            else:
                                para = match["parameters"]
                                observation = await self.function_map[tool["name"]](para,self.para_main)

                                observation = f"调用工具 {tool['name']} 参数 {para} 观察到结果：\n{observation}"
                                logger.info(observation)
                                
                                #self._record_action("observation", observation)
                                save_to_json(self.today_date,json_path=context_path,
                                            save_dict={"role": "assistant", "content": observation,"position":"think","tool_use":tool["name"],"tool_use_success":True},salesman_id=self.salesman_id,session_id=self.session_id,request_id=self.request_id)
                                messages = read_json(self.today_date,context_path,self.salesman_id,self.session_id,self.request_id)
                                tool_used = True
                        else:#mcp工具
                            #提取参数
                            logger.info("+++++++++++++++++++进入工具调用的try+++++++++++++++++++++")
                            match = self.extract_tool_parameters(response)
                            if match is None:
                                observation = f"调用工具 {tool['name']} 的格式出错，注意，工具调用格式中的三个半角括号为<|tool_call_begin|>、<|tool_call_argument_begin|>以及<|tool_call_end|>，不要额外加入任何符号"
                                save_to_json(self.today_date,json_path=context_path,
                                            save_dict={"role": "assistant", "content": observation,"position":"think","tool_use":tool["name"],"tool_use_success":False},salesman_id=self.salesman_id,session_id=self.session_id,request_id=self.request_id)
                                messages = read_json(self.today_date,context_path,self.salesman_id,self.session_id,self.request_id)
                            else:
                                #para = json.loads(match.group(1))
                                para = match["parameters"]
                                observation = await self.call_mcp_tool(tool["name"],para)
                                if tool['name'] == "optimal_order_plan":
                                    self.optimal_plan = observation
                                
                                logger.info(observation)
                                
                                
                                #self._record_action("observation", observation)
                                save_to_json(self.today_date,json_path=context_path,
                                            save_dict={"role": "assistant", "content": observation,"position":"think","tool_use":tool["name"],"tool_use_success":True},salesman_id=self.salesman_id,session_id=self.session_id,request_id=self.request_id)
                                messages = read_json(self.today_date,context_path,self.salesman_id,self.session_id,self.request_id)
                                tool_used = True
                    except Exception as e:
                        observation = f"工具 {tool['name']} 执行错误: 注意调用工具的格式。报错如下：{e}，请修改错误并重新调用！"
                        logger.info(observation)
                        save_to_json(self.today_date,json_path=context_path,
                                     save_dict={"role": "assistant", "content": observation,"position":"think","tool_use":tool["name"],"tool_use_success":False},salesman_id=self.salesman_id,session_id=self.session_id,request_id=self.request_id)
                        messages = read_json(self.today_date,context_path,self.salesman_id,self.session_id,self.request_id)
                        tool_used = True
                    

                    if tool_used:
                        messages = read_json(self.today_date,context_path,self.salesman_id,self.session_id,self.request_id)

                        response = await self._call_openai_api(messages)
                        
                        save_to_json(self.today_date,json_path=context_path,
                                     save_dict={"role": "assistant", "content": response,"position":"think","tool_use":None,"tool_use_success":None},salesman_id=self.salesman_id,session_id=self.session_id,request_id=self.request_id)
                        messages = read_json(self.today_date,context_path,self.salesman_id,self.session_id,self.request_id)
                        logger.info(response)
                        if "function" not in response and has_json_structure_basic(response):
                            logger.info("本轮思考过程未调用函数但是却存在json结构，不予输出")
                            save_to_json(self.today_date,json_path=context_path,
                                     save_dict={"role": "assistant", "content": '本轮思考过程未调用函数但是却存在json结构，注意规范。json结构只在调用函数时使用',"position":"think","tool_use":None,"tool_use_success":None},salesman_id=self.salesman_id,session_id=self.session_id,request_id=self.request_id)
                            return {"result":"工具校准中","end_index":"0"}
                        else:
                            return {"result":response,"end_index":"0"}
                        
                        
                        
                    break
            
        else:
            logger.info("+++++++++++++++++++进入无工具调用页面+++++++++++++++++++++")

            interval_prompt = self.system_prompt_interval_when_tool_not_used
            save_to_json(self.today_date,json_path=context_path,
                                     save_dict={"role": "system", "content": f"{interval_prompt}","position":"think","tool_use":None,"tool_use_success":None},salesman_id=self.salesman_id,session_id=self.session_id,request_id=self.request_id)
            messages = read_json(self.today_date,context_path,self.salesman_id,self.session_id,self.request_id)

            response = await self._call_openai_api(messages)
            
            save_to_json(self.today_date,json_path=context_path,
                                     save_dict={"role": "assistant", "content": response,"position":"think","tool_use":None,"tool_use_success":None},salesman_id=self.salesman_id,session_id=self.session_id, request_id=self.request_id)
            messages = read_json(self.today_date,context_path,self.salesman_id,self.session_id,self.request_id)
            
            if "function" not in response and has_json_structure_basic(response):
                logger.info("本轮思考过程未调用函数但是却存在json结构，不予输出")
                save_to_json(self.today_date,json_path=context_path,
                                     save_dict={"role": "assistant", "content": '本轮思考过程未调用函数但是却存在json结构，注意规范。json结构只在调用函数时使用',"position":"think","tool_use":None,"tool_use_success":None,"position":"think","tool_use":None,"tool_use_success":None},salesman_id=self.salesman_id,session_id=self.session_id,request_id=self.request_id)
                return {"result":"本轮思考过程未调用函数但是却存在json结构，不予输出","end_index":"0"}
                
            else:
                logger.info(response)
                return {"result":response,"end_index":"0"}
                
                
    async def multi_chat(self, user_input: str, context_path:str,longitude:str,latitude:str,max_round=5) -> str:
        try:
            # 如果有工具可用，添加工具描述到系统提示[1](@ref)
            if self.tools:
                tool_descriptions = "\n".join([f"- {tool['name']}: {tool['description']}" 
                                            for tool in self.tools])
                main_system_prompt = self.system_prompt + f"\n\n你可以使用以下工具:\n{tool_descriptions}" 
            save_to_json(self.today_date,json_path=context_path,
                        save_dict={"role": "system", "content": main_system_prompt,"position":"main","tool_use":None,"tool_use_success":None},salesman_id=self.salesman_id,session_id=self.session_id,request_id=self.request_id)
            save_to_json(self.today_date,json_path=context_path,
                        save_dict={"role": "user", "content": user_input,"position":"query","tool_use":None,"tool_use_success":None},salesman_id=self.salesman_id,session_id=self.session_id,request_id=self.request_id)

            messages = read_json(self.today_date,context_path,self.salesman_id,self.session_id,self.request_id)

            response = await self._call_openai_api(messages)
            save_to_json(self.today_date,json_path=context_path,
                        save_dict={"role": "assistant", "content": response,"position":"think","tool_use":None,"tool_use_success":None},salesman_id=self.salesman_id,session_id=self.session_id,request_id=self.request_id)
            messages = read_json(self.today_date,context_path,self.salesman_id,self.session_id,self.request_id)

            logger.info(response)
            
            
            #开始工具调用循环
            for round in range(max_round):
                chat_data = await self.chat(context_path=context_path, response=response)
                # 更新 response
                response = read_json(self.today_date,context_path,self.salesman_id,self.session_id,self.request_id)[-1]["content"]
                if chat_data["end_index"] == "1":
                    return chat_data

                
                if round == max_round - 1:# 最后一轮，强迫agent输出
                    save_to_json(self.today_date,json_path=context_path,
                        save_dict={"role": "system", "content": self.system_prompt_round_out,"position":"think","tool_use":None,"tool_use_success":None},salesman_id=self.salesman_id,session_id=self.session_id,request_id=self.request_id)
                    messages = read_json(self.today_date,context_path,self.salesman_id,self.session_id,self.request_id)
                    response = await self._call_openai_api(messages)

                    #首先判断是否存在结束标志
                    if "functions.complete_task_and_give_products" in response:
                        try:
                            pattern = r'<\|tool_call_argument_begin\|>(.*?)<\|tool_call_end\|>'
                            match = self.extract_tool_parameters(response)
                            para = match["parameters"]

                            json_data = await complete_task_and_give_products(para,self.para_main)
                            if json_data["end_index"] != "1":
                                save_to_json(self.today_date,context_path,{"role":"assistant","content":json_data["result"],"position":"think","tool_use":"complete_task_with_order","tool_use_success":False},self.salesman_id,self.session_id,self.request_id)
                                tool_used = True
                                self.n_try_to_give_order += 1
                                return json_data# 关键：执行后直接返回
                            else:
                                save_to_json(self.today_date,context_path,{"role":"assistant","content":json_data["result"],"position":"response","tool_use":"complete_task_with_order","tool_use_success":True},self.salesman_id,self.session_id,self.request_id)
                                
                                tool_used = True

                                return json_data# 关键：执行后直接返回
                        except Exception as e:
                            return {"end_index":"0","result":"商品整理过程出现故障"}
                    else:
                        return {"end_index":"0","result":"商品整理过程超时"}

        except Exception as e:
            error_info = get_error_info(e)
            
            logger.info(error_info["message"])
            save_to_json(self.today_date,json_path=context_path,
                                        save_dict={"role": "assistant", "content": "网络出现错误，请重新尝试","position":"response","tool_use":None,"tool_use_success":None},salesman_id=self.salesman_id,session_id=self.session_id,request_id=self.request_id)
            return {"end_index":"0","result":"网络出现错误，请重新尝试"}
            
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





def clean_system_messages_simple(messages):
    """
    简洁版本：
    1. 保留最后一个position为main的system消息
    2. 保留最后一个user_prompt后的所有信息（只让其看来自于最新对话的上下文信息）
    """

    main_system_prompt = [item for item in messages if item['position'] == 'main' and item['role'] == "system"][-1]
    last_user_prompt_id = [i for i in range(len(messages)) if messages[i]['role'] == "user"][-1]

    non_main_lastest = [item for item in messages[last_user_prompt_id:] if item['position'] != 'main']

    all_messages = [main_system_prompt] + non_main_lastest
    
    return all_messages



def read_json(today_date, json_path, salesman_id, session_id, request_id):
    """带锁的JSON读取函数"""

    json_file_path = json_path + f"/context_data_store_keeper_{today_date}_{salesman_id}_{session_id}_{request_id}.json"
    
    context = safe_read_json(json_file_path)
    
    context = clean_system_messages_simple(context)
    return context





def save_to_json(today_date, json_path, save_dict, salesman_id, session_id,request_id):
    # 处理短期上下文文件（使用文件锁）
    json_path_short_term = json_path + f"/context_data_store_keeper_{today_date}_{salesman_id}_{session_id}_{request_id}.json"
    short_term_lock_path = json_path_short_term + ".lock"
    
    # 创建文件锁并等待获取锁（阻塞模式）
    with portalocker.Lock(short_term_lock_path, mode='w', flags=portalocker.LOCK_EX) as lock_file:
        if os.path.exists(json_path_short_term):
            with open(json_path_short_term, 'r', encoding='utf-8') as f:
                # 对读取操作加锁
                portalocker.lock(f, portalocker.LOCK_SH)
                context = json.load(f)
                portalocker.unlock(f)
        else:
            context = []

        context.append(save_dict)

        with open(json_path_short_term, 'w', encoding='utf-8') as f:
            # 获取排他锁以确保写入安全
            portalocker.lock(f, portalocker.LOCK_EX)
            json.dump(context, f, ensure_ascii=False, indent=2)
            f.flush()  # 确保数据写入磁盘
            os.fsync(f.fileno())  # 强制同步到磁盘
            portalocker.unlock(f)


    # 处理长期上下文文件（使用文件锁）
    json_path_long_term = json_path + f"/full_context_data_store_keeper_{salesman_id}_{session_id}_{request_id}.json"
    long_term_lock_path = json_path_long_term + ".lock"
    
    # 创建文件锁并等待获取锁（阻塞模式）
    with portalocker.Lock(long_term_lock_path, mode='w', flags=portalocker.LOCK_EX) as lock_file:
        if os.path.exists(json_path_long_term):
            with open(json_path_long_term, 'r', encoding='utf-8') as f:
                # 对读取操作加锁
                portalocker.lock(f, portalocker.LOCK_SH)
                context = json.load(f)
                portalocker.unlock(f)
        else:
            context = []

        context.append(save_dict)

        with open(json_path_long_term, 'w', encoding='utf-8') as f:
            # 获取排他锁以确保写入安全
            portalocker.lock(f, portalocker.LOCK_EX)
            json.dump(context, f, ensure_ascii=False, indent=2)
            f.flush()  # 确保数据写入磁盘
            os.fsync(f.fileno())  # 强制同步到磁盘
            portalocker.unlock(f)

# 检查字符串中是否存在json结构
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

# 返回特定二级分类中属于同一页的商品内容
async def turn_to_home_page(para,para_main) -> str:
    # para = {"page_id":1}
    # para_main = {"category":"草本植物凉茶"}
    # 检查格式
    
    try:
        assert isinstance(para["page_id"], int)
    except:
        return '注意，"page_id" 参数应该为整数，请重新填写'
    try:
        assert para["page_id"] > 0
    except:
        return '注意，"page_id" 参数应该大于0，请重新填写'
    num_products_every_page = 30
    page_id = para["page_id"]
    
    try:
        ############可使用数据库读取替代，即只读类别数据，并按照地区进行筛选、排序#############
        # 读取数据
        if CONFIG["simulation_data"]:
            product_data = pd.read_csv(CONFIG["database_path"])
            # 过滤数据
            if para_main["category_level"] == "1":
                filtered_data = product_data.loc[product_data['一级分类'] == para_main["category"], :]
            if para_main["category_level"] == "2":
                filtered_data = product_data.loc[product_data['二级分类'] == para_main["category"], :]
            if para_main["category_level"] == "":
                filtered_data = copy.deepcopy(product_data)
        else:
            filtered_data = await get_product_data_use_category_comprehensive(para_main["category_level"],para_main["category"],para_main)
            
        
        
        #################################################################################
        
        all_pages = math.ceil(len(filtered_data)/num_products_every_page)
        if all_pages == 0:
            return '该分类下暂时没有商品，请告知用户等待商品上架后再进行查询。'
        if page_id > all_pages:
            return '指定的页数高于该类别商品的最大页数，超出边界。'
        if page_id <= all_pages and page_id > 0:
            product_subset = filtered_data[(page_id-1)*num_products_every_page:page_id*num_products_every_page]
            selected_columns = [
                "商品名称", "商品id", "品牌", "规格", "进价", "二级分类", 
                "供货商ID", "供货商最小发货货值", "起送件数","库存"
            ]
            product_subset = product_subset[selected_columns]
            product_subset = product_subset.sort_values(by="供货商ID")
            # 构建结果字符串
            result_lines = []
            # 统计信息
            result_lines.append("=== 主页查询结果统计 ===")
            result_lines.append(f"查询分类: {para_main['category']}")
            result_lines.append(f"当前页码: {page_id}")
            result_lines.append(f"总页码: {all_pages}")
            result_lines.append(f"当前页面商品数量: {len(product_subset)}")
            result_lines.append(f"涉及供货商数量: {product_subset['供货商ID'].nunique()}")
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
                    line = (f"  - 商品名称：{row['商品名称']} | 商品id：{row['商品id']} | "
                        f"品牌：{row['品牌']} | 规格：{row['规格']} | 售价：{row['进价']} | "
                        f"二级分类：{row['二级分类']} | 起送件数：{row['起送件数']} | 库存：{row['库存'] if row['库存'] >= row['起送件数'] else '库存不足，禁止选购'}")
                    result_lines.append(line)
                result_lines.append("")  # 空行分隔
            
            return "\n".join(result_lines)
    except Exception as e:
        return f"查询出错: {str(e)}"
#turn_to_home_page({"page_id":1},{"category":"纯牛奶"})



# 在特定分类中进行关键词检索
def comprehensive_search(dataframe, keyword, weights={'商品名称': 0.4, '品牌': 0.2, '规格': 0.2, '二级分类':0.2}, overall_threshold=10):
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


async def search_key_word_in_products(para,para_main):
    '''
    从数据库中检索包含关键词的商品信息，按供货商分组返回
    
    参数:
        keyword: 搜索关键词
        category_ids: 搜索范围，空列表表示全局搜索
    '''
    # para = {"keyword":"板蓝根","page_id":1}
    # para_main = {"category":"草本植物凉茶"}
    
    # 第一步 检查参数的合法性
    try:
        assert "keyword" in para.keys()
    except:
        return '注意，参数"keyword"不能缺失'
    try:
        assert "page_id" in para.keys()
    except:
        return '注意，参数"page_id"不能缺失'
    try:
        assert isinstance(para["keyword"], str)
    except:
        return '注意，参数"keyword"参数需要为字符串类型'
    try:
        assert isinstance(para["page_id"], int)
    except:
        return '注意，参数"page_id"参数需要为整数类型'

    # 提取超参
    num_products_every_page = 30
    keyword = para["keyword"]
    page_id = para["page_id"]


    try:
        ############可使用数据库读取替代，即只读类别数据，并按照地区进行筛选、排序#############
        # 读取数据
        if CONFIG["simulation_data"]:
            product_data = pd.read_csv(CONFIG["database_path"])
        else:
            product_data = await get_product_data_use_keyword_comprehensive_with_commission(para["keyword"],para_main)
        # 过滤数据
        if para_main["category"] == "" or para_main["category_level"] == "":
            filtered_data = copy.deepcopy(product_data)
        if para_main["category_level"] == "1":
            filtered_data = product_data.loc[product_data['一级分类'] == para_main["category"], :]
        if para_main["category_level"] == "2":
            filtered_data = product_data.loc[product_data['二级分类'] == para_main["category"], :]
        #################################################################################
        
        # 2. 执行关键词搜索
        filtered_data = comprehensive_search(filtered_data, keyword)

        if filtered_data.empty:
            return f"关键词 '{keyword}' 未检索到相关商品"
        
        all_pages = math.ceil(len(filtered_data)/num_products_every_page)
        if all_pages == 0:
            return '该分类下暂时没有商品，请告知用户等待商品上架后再进行查询。'
        if page_id > all_pages:
            return '指定的页数高于该类别商品的最大页数，超出边界。'
        if page_id <= all_pages and page_id > 0:
            product_subset = filtered_data[(page_id-1)*num_products_every_page:page_id*num_products_every_page]
            selected_columns = [
                "商品名称", "商品id", "品牌", "规格", "进价", "二级分类", 
                "供货商ID", "供货商最小发货货值", "起送件数","库存"
            ]
            product_subset = product_subset[selected_columns]
            product_subset = product_subset.sort_values(by="供货商ID")
            # 构建结果字符串
            result_lines = []
            # 统计信息
            result_lines.append(f"=== 关键词'{keyword}'查询结果统计 ===")
            result_lines.append(f"查询分类: {para_main['category']}")
            result_lines.append(f"当前页码: {page_id}")
            result_lines.append(f"总页码: {all_pages}")
            result_lines.append(f"当前页面商品数量: {len(product_subset)}")
            result_lines.append(f"涉及供货商数量: {product_subset['供货商ID'].nunique()}")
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
                    line = (f"  - 商品名称：{row['商品名称']} | 商品id：{row['商品id']} | "
                        f"品牌：{row['品牌']} | 规格：{row['规格']} | 售价：{row['进价']} | "
                        f"二级分类：{row['二级分类']} | 起送件数：{row['起送件数']} | 库存：{row['库存'] if row['库存'] >= row['起送件数'] else '库存不足，禁止选购'}")
                    result_lines.append(line)
                result_lines.append("")  # 空行分隔
            
            return "\n".join(result_lines)
        
        
    except Exception as e:
        compact_text = f"查询出错: {str(e)}"
    
    return compact_text






# 返回满足需求的商品清单
async def complete_task_and_give_products(para,para_main):
    # para_main = {"category":"纯牛奶"}
    # para = {"content":"纯牛奶ok","products":[{"product_name":"三元纯牛奶","product_id":7},{"product_name":"伊利纯牛奶","product_id":39}]}

    try:
        #首先检查格式
        try:
            assert isinstance(para["content"], str)
        except:
            return '注意，"content" 参数应该为字符串，请重新填写'
        
        try:
            assert isinstance(para["products"], list)
        except:
            return '注意，"products" 参数应该为列表，请重新填写'
        
        try:
            assert all(["product_name" in item.keys() for item in para["products"]])
        except:
            return '注意，"products" 列表中每一个元素都应该包含"product_name"'
        
        try:
            assert all([isinstance(item["product_name"], str) for item in para["products"]])
        except:
            return '注意，"products" 列表中每一个"product_name"都应该为字符串类型'


        try:
            assert all(["product_id" in item.keys() for item in para["products"]])
        except:
            return '注意，"products" 列表中每一个元素都应该包含"product_id"'

        try:
            assert all([isinstance(item["product_id"], int) for item in para["products"]])
        except:
            return '注意，"products" 列表中每一个"product_id"都应该为字符串类型'


        # 第二步，检查商品名称和商品id的实际对应关系
        # 将商品id信息转换为商品清单
        if len(para["products"]) ==0:
            return {"result":f'{para["content"]}\n未整理商品清单',
                    "end_index":"1"}
        
        if len(para["products"]) != 0:
            if CONFIG["simulation_data"]:
                product_df = pd.read_csv(CONFIG['database_path'])
            else:
                ids = list(set([item["product_id"] for item in para["products"]]))
                product_df = await get_product_data_use_ids_comprehensive(ids,para_main)
            # 过滤数据
            if para_main["category"] == "" or para_main["category_level"] == "":
                filtered_data = copy.deepcopy(product_df)
            if para_main["category_level"] == "1":
                filtered_data = product_df.loc[product_df['一级分类'] == para_main["category"], :]
            if para_main["category_level"] == "2":
                filtered_data = product_df.loc[product_df['二级分类'] == para_main["category"], :]
            real_name = filtered_data['商品名称'].tolist()
            real_id = filtered_data['商品id'].tolist()
            size = filtered_data['规格'].tolist()

            # 首先检查商品id对应的商品名称是不是真的和agent认为的一致
            for item in para["products"]:
                if item['product_id'] in real_id:
                    product_real_name = real_name[real_id.index(item['product_id'])].replace(" ", "").replace(",", "").replace("（", "").replace("）", "")
                    product_estimate_name = item['product_name'].replace(" ", "").replace(",", "").replace("（", "").replace("）", "")
                    if len(set(product_real_name) & set(product_estimate_name)) == 0:
                        return {"result":f'注意，商品ID {item["product_id"]} 对应的实际商品名称为{real_name[real_id.index(item["product_id"])]}，并不是我认为的{item["product_name"]}，我需要重新到数据库中搜索{item["product_name"]}商品的ID。',"end_index":"0"}
                    
            selected_columns = [
                    "商品名称", "商品id", "品牌", "规格", "进价", "二级分类", 
                    "供货商ID", "供货商最小发货货值", "起送件数","库存"]
            product_subset = filtered_data[selected_columns]
            product_subset = product_subset.loc[product_subset['商品id'].isin([item["product_id"] for item in para["products"]]), :]
            product_subset = product_subset.sort_values(by="供货商ID")
            # 构建结果字符串
            result_lines = []
            # 统计信息
            result_lines.append("=== 可能满足需求的商品清单 ===")
            result_lines.append(f"分类: {para_main['category']}")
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
                    line = (f"  - 商品名称：{row['商品名称']} | 商品id：{row['商品id']} | "
                        f"品牌：{row['品牌']} | 规格：{row['规格']} | 售价：{row['进价']} | "
                        f"二级分类：{row['二级分类']} | 起送件数：{row['起送件数']} | 库存：{row['库存'] if row['库存'] >= row['起送件数'] else '库存不足，禁止选购'}")
                    result_lines.append(line)
                result_lines.append("")  # 空行分隔
            product_report = "\n".join(result_lines)

            return {"result":f'{para["content"]}\n{product_report}',"end_index":"1"}

    except Exception as e:
        logger.warning(f'工具报错：{str(e)}')
        return {"result":f'工具报错：{str(e)}',"end_index":"0"}

# asyncio.run(complete_task_and_give_products(para,para_main))



async def main():
    # base_url = CONFIG["base_url_for_subagent"]
    # api_key = CONFIG["api_key_for_subagent"]
    # salesman_id="190000001"
    # session_id="1"
    # request_id = "1"
    # category = "方便食品"
    # category_level = "2"
    # model = CONFIG["model_for_store_keeper"]
    # agent = await OpenAIAgent_STORE_KEEPER.create(base_url=base_url,
    #                                 api_key=api_key, 
    #                                 salesman_id=salesman_id,
    #                                 session_id=session_id,
    #                                 request_id=request_id,
    #                                 longitude="111.111",
    #                                 latitude = "22.22",
    #                                 type = "salesperson",
    #                                 category=category,
    #                                 category_level=category_level,
    #                                 model=model)

    # result = await agent.multi_chat(user_input="为我返回一份包含10件面向学生群体的方便面商品清单，要求价格区间合理",
    #                                       context_path=CONFIG['store_keeper_context_path'],
    #                                       longitude="111.111",
    #                                       latitude = "22.22",
    #                                       max_round=20)
    # logger.info(result)

    # logger.info(agent.prompt_tokens)


    base_url = CONFIG["base_url_for_subagent"]
    api_key = CONFIG["api_key_for_subagent"]
    salesman_id="127"
    session_id="1"
    request_id = "1"
    category = "饮用水"
    category_level = "2"
    model = CONFIG["model_for_store_keeper"]
    agent = await OpenAIAgent_STORE_KEEPER.create(base_url=base_url,
                                    api_key=api_key, 
                                    salesman_id=salesman_id,
                                    session_id=session_id,
                                    request_id=request_id,
                                    longitude="117.227",
                                    latitude = "31.820",
                                    type = "salesperson",
                                    category=category,
                                    category_level=category_level,
                                    model=model)

    result = await agent.multi_chat(user_input="为我提供数据库中的10种瓶装饮用水",
                                          context_path=CONFIG['store_keeper_context_path'],
                                          longitude="111.111",
                                          latitude = "22.22",
                                          max_round=20)
    logger.info(result)

    logger.info(agent.prompt_tokens)
    

if __name__ == "__main__":
    asyncio.run(main())