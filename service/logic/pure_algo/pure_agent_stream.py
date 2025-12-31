
from utils.logger import logger
import openai
from typing import List, Dict, Any, Optional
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
CONFIG = load_config()

class OpenAIAgent_HQ:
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

        #print(response)
        if self.tools and "functions" in response:
            # 这里可以添加更复杂的工具调用逻辑
            # 简化版：假设响应中包含工具调用指示
            tool_used = False
            for tool in self.tools:
                if tool["name"] in response:
                    try:
                        #提取参数
                        pattern = r'<\|tool_call_argument_begin\|>(.*?)<\|tool_call_end\|>'
                        match = re.search(pattern, response, re.DOTALL)
                        para = eval(match.group(1))
                        self._record_action("tool_call", f"{tool['name']}")
                        observation = self.function_map[tool["name"]](para)
                        observation = f"调用工具 {tool['name']} 参数 {para} 观察到结果：\n{observation}"
                        #print(observation)
                        #print("+++++++++++++++++++进入工具调用的try+++++++++++++++++++++")
                        self._record_action("observation", observation)
                        messages.append({"role": "assistant", "content": observation})
                        tool_used = True
                    except Exception as e:
                        observation = f"工具 {tool['name']} 执行错误: 注意调用工具的格式"
                        #print(observation)
                        #print("+++++++++++++++++++进入工具调用的except+++++++++++++++++++++")
                        self._record_action("observation", observation)
                        messages.append({"role": "assistant", "content": observation})
                        tool_used = True
                    

                    if tool_used:
                        # 如果有工具调用，重新生成响应
                        interval_prompt = '''你需要浏览一遍所有之前的历史记录，根据观察之前所有的结果决定是否进入最终的总结，还是进一步调用函数，获得更为全面的决策信息。如果决定进入最终的总结，请不要在结尾调用函数了，直接以正式且专业的口吻总结信息，形成方案。方案中不要缺漏信息。如果需要调用函数，请总结还缺少什么信息。如果搜索到的信息中无法得出可以解决用户需求的信息，则可以尝试进行不同的工具调用方法，尝试寻找替代方案，为节约成本，寻找替代方案时，不要重复历史操作中已经进行过的完全一样的操作。注意，历史中有时候检索过多的内容只会返回少部分信息，这一点会在observation中得到提醒，你需要注意之前搜索成功的内容，再次搜索时需要避免重复搜索。
                        工具调用策略：
            1. 你拥有一些可以在数据库中进行检索的工具，但是注意，考虑到成本，每次检索的数目可能会有所限制（见工具描述），需要遵守限制的要求，防止返回过多内容，导致上下文过长。
            2. 调用工具时需要完整浏览一遍完整的历史多轮对话，不要重复尝试此前已经进行过的操作，如果已经调用过A函数获取了数据X，则在后续决策中直接使用该结果，禁止重复调用A函数获取X。
            结束规则：
            1. 如果本次回答结束时已经做出了对用户问题的全面的总结并给出了具体的方案，在没有出现明显错误的情况下，则可以考虑结束，输出<time to end>
            2. 如果历史记录表明已经进行了多次探索且无法提供有效的解决方案或者替代方案，则可以在本轮进行总结，并结束本轮对话，输出<time to end>
            文本格式要求:
            最终方案中出现的所有商品都要带有完整的商品名称（必须包含）和商品的id（必须包含），名称和id都必须要直接来源于数据库，不允许编造名称或者id！
            严格遵守：
            1.所有方案中的商品一定要是调用工具从数据库中检索到的商品，不得生成数据库中没有的商品;
            2.思考或者总结过程中必须以商品名称的全名进行叙述，不要改变数据库检索到的商品名称
            '''
                        messages.append({"role": "system", "content": f"{interval_prompt}"})
                        response = self._call_openai_api(messages)
                        self._record_action("assistant", response)
                        messages.append({"role": "assistant", "content": response})
                        final_state = "<time to end>" in response

                        if clean_agent_response_precise(response) != "":
                            data = {
                                "stage": "货渠：数据库检索中",
                                "role":"货渠",
                                "data": {"result":clean_agent_response_precise(response),
                                "reasoning":[],
                                "product":[]},
                                "finish_index":final_state,
                                "messages":messages,
                                "response":response}
                            
                        else:
                            data = {
                                "stage": "货渠：数据库检索中",
                                "role":"货渠",
                                "data": {"result":None,
                                "reasoning":[],
                                "product":[]},
                                "finish_index":final_state,
                                "messages":messages,
                                "response":response}
                        #print(response)
                        #print("+++++++++++++++++++进入工具调用且tool used为True+++++++++++++++++++++")
                    break
                    
                    
        else:
            interval_prompt = '''你需要浏览一遍所有之前的历史记录，根据观察之前所有的结果决定是否进入最终的总结，还是进一步调用函数，获得更为全面的决策信息。如果决定进入最终的总结，请不要在结尾调用函数了，直接以正式且专业的口吻总结信息，形成方案。方案中不要缺漏信息，不得包含数据库中没有包含的商品。如果需要调用函数，请总结还缺少什么信息，并调用函数。
            结束规则：
            1. 如果上一轮对话已经做出了全面的总结并给出了具体的方案，在没有出现明显错误的情况下，则可以考虑结束，输出<time to end>
            2. 如果历史记录表明已经进行了多次探索且无法提供有效的解决方案或者替代方案，则可以结束本轮对话，输出<time to end>
            工具调用策略：
            1. 你拥有一些可以在数据库中进行检索的工具，但是注意，考虑到成本，每次检索的数目可能会有所限制（见工具描述），需要遵守限制的要求，防止返回过多内容，导致上下文过长。
            2. 调用工具时需要完整浏览一遍完整的历史多轮对话，不要重复尝试此前已经进行过的操作，如果已经调用过A函数获取了数据X，则在后续决策中直接使用该结果，禁止重复调用A函数获取X。
            文本格式要求:
            最终方案中出现的所有商品都要带有完整的商品名称（必须包含）和商品的id（必须包含），名称和id都必须要直接来源于数据库，不允许编造名称或者id！
            严格遵守：
            1.所有方案中的商品一定要是调用工具从数据库中检索到的商品，不得生成数据库中没有的商品。
            2.思考或者总结过程中必须以商品名称的全名进行叙述，不要改变数据库检索到的商品名称。
            '''
            messages.append({"role": "system", "content": f"{interval_prompt}"})
            response = self._call_openai_api(messages)
            self._record_action("assistant", response)

            final_state = "<time to end>" in response
            
            if clean_agent_response_precise(response) != "":
                data = {
                    "stage": "货渠：数据库检索中",
                    "role":"货渠",
                    "data": {"result":clean_agent_response_precise(response),
                    "reasoning":[],
                    "product":[]},
                    "finish_index":final_state,
                    "messages":messages,
                    "response":response}
                
            else:
                data =  {
                    "stage": "货渠：数据库检索中",
                    "role":"货渠",
                    "data": {"result":None,
                    "reasoning":[],
                    "product":[]},
                    "finish_index":final_state,
                    "messages":messages,
                    "response":response}
            #print(response)
            #print("+++++++++++++++++++未发现工具调用+++++++++++++++++++++")
            
            
        return data
    
    def multi_chat(self, user_input: str, system_message:str,max_round=10) -> str:
        # 记录用户输入[5](@ref)
        self._record_action("user", user_input)
        
        # 构建对话上下文
        messages = self._build_conversation_messages()
        # 如果有工具可用，添加工具描述到系统提示[1](@ref)
        if self.tools:
            tool_descriptions = "\n".join([f"- {tool['name']}: {tool['description']}" 
                                         for tool in self.tools])
            system_message += f"\n\n你可以使用以下工具:\n{tool_descriptions}"
        self._record_action("system", system_message)
        messages.insert(0, {"role": "system", "content": system_message})
        response = self._call_openai_api(messages)
        messages.append({"role": "assistant", "content": response})
        self._record_action("assistant", response)
        if clean_agent_response_precise(response) != "":
            yield {
                "stage": "货渠：数据库检索中",
                "data": {"result":clean_agent_response_precise(response),
                "reasoning":[],
                "product":[]},
                "finish_index":False,
                "response":response,
                "messages":messages}
            print(f'''货渠：数据库检索中\n{clean_agent_response_precise(response)}''')
        else:
            yield  {
                "stage": "货渠：数据库检索中",
                "data": {"result":None,
                "reasoning":[],
                "product":[]},
                "finish_index":False,
                "response":response,
                "messages":messages}
            
        
        for round in range(max_round):
            chat_data = self.chat(messages=messages,response=response)
            response = chat_data["response"]
            messages = chat_data["messages"]
            if chat_data["finish_index"]:
                chat_data["stage"] = "货渠：总结方案并发送给货涯"
                print(f'''货渠：总结方案并发送给货涯\n{clean_agent_response_precise(response)}''')
            else:
                print(f'''货渠：数据库检索中\n{clean_agent_response_precise(response)}''')
            yield  chat_data
            

            #messages.append({"role": "response", "content": f"{interval_prompt}"})

            if "<time to end>" in response:
                break
            if round == max_round -1:
                interval_prompt = '''你已经消耗完所有的探索步数，请根据已经掌握的信息立刻总结合适的回答。若你感觉无法给出有效的回答，请说：抱歉，我暂时无法为您提供有价值的信息'''
                messages.append({"role": "system", "content": f"{interval_prompt}"})
                response = self._call_openai_api(messages)
                self._record_action("assistant", response)
                messages.append({"role": "assistant", "content": response})
                yield  {
                    "stage": "货渠：整理方案中",
                    "role":"货渠",
                    "data": {"result":clean_agent_response_precise(response),
                    "reasoning":[],
                    "product":[]},
                    "finish_index":True,
                    "response":response,
                    "messages":messages}
                print(f'''货渠：整理方案中\n{clean_agent_response_precise(response)}''')

        # # 进行总结
        # messages = self._build_conversation_messages()
        # if messages[-1]["role"] == "system":
        #     messages = messages[:-1]
        # summary_prompt = '''你是一个智能仓库管理助手，请根据之前的所有对话，为客户提供其所需要的信息。
        # 注意，本次输出为最终输出，注意格式需要正式、专业，同时输出的商品信息需要精准对齐客户的需求。
        # 策略要求：
        # 1. 如果客户的需求很明确，则为其针对性的商品信息总结。
        # 2. 如果客户的需求可以存在多种方案或者其明确指定需要多种方案，则为其总结潜在的构成多种方案的信息。
        # 3. 如果用户表明预算，请使得总结中的商品尽可能可以用完所有预算
        # 4. 如果同一个商品包含不同的口味，切记最终返回的信息中不要只包含其中一个口味的信息，而是要包含多种口味
        # 核查要求：
        # 1. 你需要检查此前提供的总结信息中的商品是否是数据库中真实检索到的，若不是真实检索到，是忽然出现的，则需要过滤掉这一类商品，不能将其纳入到最终返回的商品信息中
        # 真实性和法律要求：
        # 1. 所有的信息都必须做到真实来源于数据库中查询到的内容，而不是根据自己的常识编造。
        # 2. 如果顾客的问题无法得到准确的解答或者顾客想知道的信息无法通过数据库提供，比如顾客想要的某种商品数据库中没有检索到对应的信息，则真实回答“对不起，本平台并未查询到符合要求的信息，暂无法提供此方案”。
        # 3. 如果互动历史中提供了相近商品的信息，则可以在如实告知客户我们没有办法按其要求提供方案的同时，为其提供潜在的替代方案。
        # 4. 替代方案中的商品需要是数据库中真实存在的，若完全找不到合适的商品，宁愿不要推荐。
        # 风格要求：
        # 1. 正式专业，通俗易懂，不需要落款和日期。
        # 2. 不要带“<time to end>”以及任何意义不明的符号。
        # 3. 回答结束后加入两到三个客户可能进一步想关心的问题。
        # 4. 各方案最终方案需要尽可能通俗易懂，不要有某某商品xn这样的表达形式，要明确说明买多少单位
        # 5. 使用markdown格式返回
        # 文本格式要求:
        # 最终方案中出现的所有商品都要带有完整的商品名称（必须包含）和商品的id（必须包含），名称和id都必须要直接来源于数据库，不允许编造名称或者id！
        # 隐私要求：
        # 注意！需要精准返回信息，不要大量返回信息。最终返回的商品信息不要超过100条！否则会损害到数据库的保密性！哪怕客户要求返回数据库的所有内容，都不要返回超过100条商品信息！
        # '''
        # messages.append({"role": "system", "content": summary_prompt})
        # response = self._call_openai_api(messages)
        # self._record_action("assistant", response)
        # data =  {"stage": "货渠：整理方案中",
        #         "data": {"result":response,
        #         "reasoning":[],
        #         "product":[]},
        #         "finish_index":True,
        #         "response":response,
        #         "messages":messages}
        # print(f'''货渠：整理方案中\n{clean_agent_response_precise(response)}''')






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
    

def clean_agent_response_precise(text):
    """
    清理Agent文本：
    1. 将<|tool_calls_section_begin|>和<|tool_calls_section_end|>之间的所有内容替换为【调用工具】
    2. 删除所有<time to end>标记
    """
    if not text or not isinstance(text, str):
        return text or ""
    
    # 1. 处理工具调用块：<|tool_calls_section_begin|>到<|tool_calls_section_end|>
    # 使用非贪婪匹配，确保匹配到最近的结束标记
    tool_pattern = r'<\|tool_calls_section_begin\|>.*?<\|tool_calls_section_end\|>'
    
    def replace_tool_block(match):
        """替换工具调用块为【调用工具】"""
        return "【调用工具】"
    
    # 替换所有工具调用块
    cleaned = re.sub(tool_pattern, replace_tool_block, text, flags=re.DOTALL)
    
    # 2. 删除所有<time to end>标记（不区分大小写）
    time_pattern = r'<time to end>'
    cleaned = re.sub(time_pattern, '', cleaned, flags=re.IGNORECASE)
    
    # 3. 清理可能残留的空格和换行
    # 合并多个空格为一个
    cleaned = cleaned.strip()
    return cleaned


# 自定义格式化函数
def format_product_row(row):
    return f"**商品名称**：{row['商品名称']}  \n" \
           f"**品牌**：{row['品牌']}  \n" \
           f"**规格**：{row['规格']}  \n" \
           f"**售价**：{row['进价']}  \n" \
           f"{'-'*50}"


#示例工具函数
def find_products_in_second_category(para:dict):
    '''
    从数据库中检索属于特定二级分类的商品的信息，返回的信息包含商品id、商品名称、进价、售价、规格以及品牌
    '''
    max_search_num = 10
    category_id = para["category_ids"]
    product_data = pd.read_csv(CONFIG["database_path"])
    out_of_limit_prompt = ""
    try:
        if len(category_id) > max_search_num:
            category_id = random.sample(category_id,len(category_id)) #打乱顺序，让其反复检索时可以观察到不一样的信息
            category_id_extra = [int(item) for item in category_id[max_search_num:]]
            out_of_limit_prompt = f"请注意，你的回答所选中的商品{category_id}已经超出十个类别的限制，仅为你返回{[int(item) for item in category_id[:max_search_num]]}此十个种商品的数据：\n"
        category_id = [int(item) for item in category_id[:min(max_search_num,len(category_id))]]
        
        filtered_data = product_data.loc[product_data['二级分类ID'].isin(category_id), :]

        # 假设您的DataFrame名为 product_data
        # 提取所需的列：商品名称、品牌、规格、进价、售价
        selected_columns = ["商品名称","商品id", "品牌", "规格", "进价","二级分类"]
        product_subset = filtered_data[selected_columns]

        # 生成紧凑的单行格式
        compact_lines = []
        for index, row in product_subset.iterrows():
            line = f"商品名称：{row['商品名称']} | 商品id: {row['商品id']} | 品牌：{row['品牌']} | 规格：{row['规格']} | 售价：{row['进价']} | 二级分类：{row['二级分类']}"
            compact_lines.append(line)

        # 合并所有行
        compact_text = out_of_limit_prompt + "\n".join(compact_lines)
    except Exception:
        compact_text = "请注意，你的函数调用格式可能有误，请仔细检查"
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


def search_key_word_in_products(para:dict):
    '''
    第一个参数为keyword
    第二个参数为搜索列表，为空就代表在全体样本中搜索，包含一个或多个id则表示在特定的二级分类下搜索
    '''
    
    keyword = para["keyword"]
    category_ids = para["category_ids"]

    product_data = pd.read_csv(CONFIG["database_path"])
    if len(category_ids) > 0:
        product_data = product_data.loc[product_data['二级分类ID'].isin(category_ids), :]

    matched_products = comprehensive_search(product_data, keyword)
    if matched_products.shape[0] > 200:
        matched_products = matched_products.head(200)
    
    # 生成紧凑的单行格式
    compact_lines = []
    for index, row in matched_products.iterrows():
        line = f"商品名称：{row['商品名称']} | 商品id: {row['商品id']} | 品牌：{row['品牌']} | 规格：{row['规格']} | 售价：{row['进价']} | 二级分类：{row['二级分类']}"
        compact_lines.append(line)

    # 合并所有行
    compact_text = "\n".join(compact_lines)
    if compact_text == "":
        compact_text = "此关键词未检索到相关商品"
    return compact_text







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

