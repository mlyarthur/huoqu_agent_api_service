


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
import traceback
from openai import AsyncOpenAI
from utils.logger import logger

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
        self.client = AsyncOpenAI(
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
    
    async def _call_openai_api(self, messages: List[Dict[str, str]]) -> str:
        """
        调用OpenAI API[8](@ref)
        
        Args:
            messages: 消息列表
            
        Returns:
            API响应内容
        """
        try:
            response = await self.client.chat.completions.create(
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
    
    async def chat(self,response, context_path:str) -> str:
        """
        主要聊天方法，处理用户输入并返回响应
        
        Args:
            user_input: 用户输入文本
            
        Returns:
            Agent的响应文本
        """

        #logger.info(response)
        if self.tools and "functions" in response:
            # 这里可以添加更复杂的工具调用逻辑
            # 简化版：假设响应中包含工具调用指示
            tool_used = False
            for tool in self.tools:
                if tool["name"] in response:
                    try:
                        #提取参数
                        logger.info("+++++++++++++++++++进入工具调用的try+++++++++++++++++++++")
                        pattern = r'<\|tool_call_argument_begin\|>(.*?)<\|tool_call_end\|>'
                        match = re.search(pattern, response, re.DOTALL)
                        para = eval(match.group(1))
                        self._record_action("tool_call", f"{tool['name']}")
                        observation = self.function_map[tool["name"]](para)
                        observation = f"调用工具 {tool['name']} 参数 {para} 观察到结果：\n{observation}"
                        logger.info(observation)
                        
                        #self._record_action("observation", observation)
                        save_to_json(json_path=context_path,
                                     save_dict={"role": "assistant", "content": observation})
                        messages = read_json(context_path)
                        tool_used = True
                    except Exception as e:
                        observation = f"工具 {tool['name']} 执行错误: 注意调用工具的格式"
                        logger.info(observation)
                        save_to_json(json_path=context_path,
                                     save_dict={"role": "assistant", "content": observation})
                        messages = read_json(context_path)
                        tool_used = True
                    

                    if tool_used:
                        # 如果有工具调用，重新生成响应
                        interval_prompt = '''你需要浏览一遍所有之前的历史记录，根据观察之前所有的结果决定是否进入最终的总结，还是进一步调用函数，获得更为全面的决策信息。如果决定进入最终的总结，请不要在结尾调用函数了，直接以正式且专业的口吻总结信息，形成方案。方案中不要缺漏信息。如果需要调用函数，请总结还缺少什么信息。如果搜索到的信息中无法得出可以解决用户需求的信息，则可以尝试进行不同的工具调用方法，尝试寻找替代方案，为节约成本，寻找替代方案时，不要重复历史操作中已经进行过的完全一样的操作。注意，历史中有时候检索过多的内容只会返回少部分信息，这一点会在observation中得到提醒，你需要注意之前搜索成功的内容，再次搜索时需要避免重复搜索。
                        工具调用策略：
            1. 你拥有一些可以在数据库中进行检索的工具，但是注意，考虑到成本，每次检索的数目可能会有所限制（见工具描述），需要遵守限制的要求，防止返回过多内容，导致上下文过长。
            2. 调用工具时需要完整浏览一遍完整的历史多轮对话，不要重复尝试此前已经进行过的操作，如果已经调用过A函数获取了数据X，则在后续决策中直接使用该结果，禁止重复调用A函数获取X。
            3. 如果需要调用工具，请严格遵守我们定义的工具调用的格式。
            供货商组合策略：
            1. 每一个商品都有一个所属的供货商以及这个供货商的最小发货货值，你在形成方案的时候需要注意，需要尽可能组合多个合适的供货商旗下的产品，同时需要达到每个供货商的最小供货需求才能发货。
            2. 如果客户的需求需要来自多个供货商的货物，你需要凑齐多个供货商的最小发货需求，同时尽可能满足客户的需求。
            3. 分两种情况处理： 
            （1）如果所有的供货商的最小发货需求和客户的需求之间存在矛盾：
            一定要优先满足供货商最低进货需求，否则不可以发货！可以不一定严格满足客户的预算的方案，让客户进行参考。注意，在尽可能接近用户预算的情况下，方案也需要尽可能考虑商品的多样性，除非客户有针对性很强的要求，否则还是在满足供货需求的情况下多推一些商品。注意检查数值，一定不要给一个错误的，不满足要求的方案，如：供货商的要求是最低200元发货，但是构建了一个150元的方案，硬说这个方案满足进货商的要求。
            （2）如果供货商的最小发货需求和客户的预算之间不存在矛盾：
            直接给出满足客户需求且满足供货商需求的2-3个方案。需要看情况组合一个或者多个供应商的购买方案，并把每个供货商的购买方案完整的制定出来（包含商品、数量、总金额），保证商品和供货商的多样性，既满足所有供应商的最小进货要求，又满足客户预算，注意，这个方案中每个供货商的下单金额加起来要把客户预算要尽可能花完。除非选一家就可以有足够强的商品多样性，否则选多家供货商的商品共同形成方案。
            4.一站式购物不是必须要有，需要谨慎处理，不要强行把不属于该供货商的商品放到该供货商的归属下。
            结束规则：
            1. 是否结束需要谨慎判断，不能匆匆结束。
            2. 如果本次回答结束时已经做出了对用户问题的全面的总结并给出了具体的方案，在没有出现明显错误的情况下，则可以考虑结束
            3. 如果历史记录表明已经进行了多次探索且无法提供有效的解决方案或者替代方案，则可以在本轮进行总结，并在完全结束本轮对话后输出<time to end>
            4. 如果你认为目前调用工具看到的内容不够全面，明显还可以通过进一步检索进行更全面的分析，请不要结束！
            文本格式要求:
            1. 最终方案中出现的所有商品都要带有完整的商品名称（必须包含）、商品的id（必须包含）和商品所属供货商id（必须包含），名称和id都必须要直接来源于数据库，不允许编造名称或者id！
            2. 除了工具调用函数以外，在其他任何地方不要输出分类的id，而是使用分类的名称进行思考
            3. 最终给出的用户关心的问题不要使让其进一步检索某些类别，这应该是你需要考虑的问题，如果你认为还需要进一步检索某些类别的商品，就不要结束，不要输出<time to end>。这样就可以进入下一轮的检索！
            严格遵守：
            1.所有方案中的商品一定要是调用工具从数据库中检索到的商品，不得生成数据库中没有的商品;
            2.思考或者总结过程中必须以商品名称的全名进行叙述，不要改变数据库检索到的商品名称;
            3.如果供货商的最小发货需求和客户的需求之间存在矛盾，所提供的方案2中的总金额一定要加到完全满足供货商的门槛！不能线下补差价，必须严格满足。
            4.重要：无论什么方案，需要尽可能花完客户的预算！不要让客户自己去补商品达到预算，你的方案需要一步到位符合要求。
            5.当用户预算和供货商起送金额不矛盾的时候，无论什么方案，都要严格保障供应商的最低起送金额得到保障。
            6.注意！提出的方案一定要满足最小发货金额！
            '''
                        save_to_json(json_path=context_path,
                                     save_dict={"role": "system", "content": f"{interval_prompt}"})
                        messages = read_json(context_path)

                        response = await self._call_openai_api(messages)
                        save_to_json(json_path=context_path,
                                     save_dict={"role": "assistant", "content": response})
                        messages = read_json(context_path)
                        logger.info(response)

                        final_state = "<time to end>" in response

                        if final_state:
                            
                            data = {
                                "code": 200,
                                "msg": "ok",
                                "data":{
                                    "reasoning":{"role":"1",
                                                "result": clean_agent_response_precise(response),
                                                "stage":"2"},
                                    "product": []
                                    }
                                }

                        else:
                            data = {
                                "code": 200,
                                "msg": "ok",
                                "data":{
                                    "reasoning":{"role":"1",
                                                "result": clean_agent_response_precise(response),
                                                "stage":"1"},
                                    "product": []
                                    }
                                }
                    break

        else:
            logger.info("+++++++++++++++++++进入无工具调用页面+++++++++++++++++++++")
            interval_prompt = '''你需要浏览一遍所有之前的历史记录，根据观察之前所有的结果决定是否进入最终的总结，还是进一步调用函数，获得更为全面的决策信息。如果决定进入最终的总结，请不要在结尾调用函数了，直接以正式且专业的口吻总结信息，形成方案，或者如实告知客户数据库暂时不存在满足需求的商品。方案中不要缺漏信息，不得包含数据库中没有包含的商品。如果需要调用函数，请总结还缺少什么信息，并调用函数。
            结束规则：
            1. 如果上一轮对话已经做出了全面的总结并给出了具体的方案，在没有出现明显错误的情况下，则请你进行最后的总结，注意，这段总结需要包含完整的方案，你的回答将直接展示给用户，并在回答结束后输出<time to end>
            2. 如果历史记录表明已经进行了多次探索且无法提供有效的解决方案或者替代方案，则请你进行最后的总结（礼貌的告诉用户数据库暂时没有满足需求的商品，请其等待新品上架后重新尝试），并在回答结束后输出<time to end>
            3. 当决定结束的时候（也就是回答完全结束后输出<time to end>的时候），意味着你的回答就是最终用户看到的信息，需要把之前已经形成的方案进行总结，最终返回给客户，请注意你的措辞，要正式工整。
            工具调用策略：
            1. 你拥有一些可以在数据库中进行检索的工具，但是注意，考虑到成本，每次检索的数目可能会有所限制（见工具描述），需要遵守限制的要求，防止返回过多内容，导致上下文过长。
            2. 调用工具时需要完整浏览一遍完整的历史多轮对话，不要重复尝试此前已经进行过的操作，如果已经调用过A函数获取了数据X，则在后续决策中直接使用该结果，禁止重复调用A函数获取X。
            供货商组合策略：
            1. 每一个商品都有一个所属的供货商以及这个供货商的最小发货货值，你在形成方案的时候需要注意，需要尽可能组合多个合适的供货商旗下的产品，同时需要达到每个供货商的最小供货需求才能发货。
            2. 如果客户的需求需要来自多个供货商的货物，你需要凑齐多个供货商的最小发货需求，同时尽可能满足客户的需求。
            3. 分两种情况处理： 
            （1）如果所有的供货商的最小发货需求和客户的需求之间存在矛盾：
            一定要优先满足供货商最低进货需求，否则不可以发货！可以不一定严格满足客户的预算的方案，让客户进行参考。注意，在尽可能接近用户预算的情况下，方案也需要尽可能考虑商品的多样性，除非客户有针对性很强的要求，否则还是在满足供货需求的情况下多推一些商品。注意检查数值，一定不要给一个错误的，不满足要求的方案，如：供货商的要求是最低200元发货，但是构建了一个150元的方案，硬说这个方案满足进货商的要求。
            （2）如果供货商的最小发货需求和客户的预算之间不存在矛盾：
            直接给出满足客户需求且满足供货商需求的2-3个方案。需要看情况组合一个或者多个供应商的购买方案，并把每个供货商的购买方案完整的制定出来（包含商品、数量、总金额），保证商品和供货商的多样性，既满足所有供应商的最小进货要求，又满足客户预算，注意，这个方案中每个供货商的下单金额加起来要把客户预算要尽可能花完。除非选一家就可以有足够强的商品多样性，否则选多家供货商的商品共同形成方案。
            4.一站式购物不是必须要有，需要谨慎处理，不要强行把不属于该供货商的商品放到该供货商的归属下。
            文本格式要求:
            1. 最终方案中出现的所有商品都要带有完整的商品名称（必须包含）、商品的id（必须包含）和商品所属供货商id（必须包含），名称和id都必须要直接来源于数据库，不允许编造名称或者id！
            2. 除了工具调用函数以外，在其他任何地方不要输出分类的id，而是使用分类的名称进行思考
            严格遵守：
            1.所有方案中的商品一定要是调用工具从数据库中检索到的商品，不得生成数据库中没有的商品。
            2.思考或者总结过程中必须以商品名称的全名进行叙述，不要改变数据库检索到的商品名称。
            3.如果供货商的最小发货需求和客户的需求之间存在矛盾，所提供的方案2中的总金额一定要加到完全满足供货商的门槛！不能线下补差价，必须严格满足。
            4.重要：无论什么方案，需要尽可能花完客户的预算！不要让客户自己去补商品达到预算，你的方案需要一步到位符合要求。
            5.当用户预算和供货商起送金额不矛盾的时候，无论什么方案，都要严格保障供应商的最低起送金额得到保障。
            6.注意！不要出现只差一点点就可以满足最小下单金额，而不满足最小下单金额的情况，这种时候需要你在订单里把商品数目进行调整，使得满足最小发货货值！
            '''
            save_to_json(json_path=context_path,
                                     save_dict={"role": "system", "content": f"{interval_prompt}"})
            messages = read_json(context_path)
            
            response = await self._call_openai_api(messages)
            save_to_json(json_path=context_path,
                                     save_dict={"role": "assistant", "content": response})
            messages = read_json(context_path)
            logger.info(response)

            final_state = "<time to end>" in response
            
            if final_state:
                data = {
                        "code": 200,
                        "msg": "ok",
                        "data":{
                            "reasoning":{"role":"1",
                                        "result": clean_agent_response_precise(response),
                                        "stage":"2"},
                            "product": []
                            }
                        }
            else:
                data = {
                        "code": 200,
                        "msg": "ok",
                        "data":{
                            "reasoning":{"role":"1",
                            "result": clean_agent_response_precise(response),
                            "stage":"1"},
                            "product": []
                            }
                        }
            
        return data
    
    async def multi_chat(self, user_input: str, system_message:str,context_path:str,max_round=5) -> str:
        try:
            save_to_json(json_path=context_path,
                        save_dict={"role": "user", "content": user_input})
            messages = read_json(context_path)
            # 如果有工具可用，添加工具描述到系统提示[1](@ref)
            if self.tools:
                tool_descriptions = "\n".join([f"- {tool['name']}: {tool['description']}" 
                                            for tool in self.tools])
                system_message += f"\n\n你可以使用以下工具:\n{tool_descriptions}"
            save_to_json(json_path=context_path,
                        save_dict={"role": "system", "content": system_message})
            messages = read_json(context_path)

            response = await self._call_openai_api(messages)
            save_to_json(json_path=context_path,
                        save_dict={"role": "assistant", "content": response})
            messages = read_json(context_path)


            if "<time to end>" in response:
                if clean_agent_response_precise(response) != "":

                    if "最终方案如下" in response:#代表这个方案是没有通过检索数据库直接给出来的，直接从上下文中提取的信息
                        yield json.dumps({
                                "code": 200,
                                "msg": "ok",
                                "data":{
                                    "reasoning":{
                                        "role":"1",
                                        "result": clean_agent_response_precise(response),
                                        "stage":"1"},
                                    "product": []
                                    }
                                })
                        logger.info(response)
                        yield json.dumps({
                                "code": 200,
                                "msg": "ok",
                                "data":{
                                    "reasoning":{
                                        "role":"1",
                                        "result": "数据库浏览完成，正在生成方案，请稍等...",
                                        "stage":"1"},
                                    "product": []
                                    }
                                })
                        logger.info("数据库浏览完成，正在生成方案，请稍等...")
                        #如果方案结束，需要进一步总结方案
                        system_prompt_summary = '''你是一名方案改写助手，你需要根据历史对话总结最终方案，你的回答将被正式作为最终方案呈现给用户，在撰写方案的时候，请严格注意以下要求：
                        历史信息的校准：
                        历史中总结的方案可能不一定准确，比如虚构商品id、虚构供货商没有的商品的情况，需要你检查并且进行校准。尤其是需要一站式购物的地方，非常容易出错，把不属于某个供货商的商品强行凑在一起组成一站式方案。
                        文本格式要求:
                        1. 最终方案中出现的所有商品都要带有完整的商品名称（必须包含）和商品的id（必须包含）和供应商id（必须包含），名称和id都必须要直接来源于数据库，不允许编造名称或者id！
                        预算以及最小起送金额的把控：
                        1.如果供货商的最小发货需求和客户的预算之间存在矛盾，优先考虑供应商的最小下单金额制定方案，并如实告知客户其预算需要提高预算才能达到最低发货要求。
                        2.如果客户的预算充足，你可以组合多供应商组合方案，即保证商品的多样性，但是注意，此时每个供货商的方案预算都必须满足各自的起送金额。
                        3.需要谨慎考虑一站式购物方案！除非客户需要的商品全都可以出自一家供货商。
                        4.无论什么方案，其总花销一定要尽可能接近客户的预算！比如，客户预算2000，那么对于一站式方案，就要做到方案中所有商品加起来接近2000；对于多供货商组合方案，就要各供货商的购买金额加起来接近2000。不要出现以下情况：用户预算2000，结果A供货商的方案只消费了300元，B供货商消费了300元，让客户自己去分配剩下1400元。这是不允许的，需要你在总结方案的时候就把各方案凑齐预算！
                        5.无论什么方案，必须让其变得具体，并用表格整理方案，不得出现类似于："方案X：如倾向于简化对账/物流，可选择401号供货商采购主力产品（方便面大类），搭配201号主力饮品/奶制品供货商，再按上述表格扩展至满足起送金额和预算要求。各供货商内采购商品不得混用（确保合法采购流程），同品类可按具体需量分配总数。"这样笼统，不准确的描述！
                        6.如果顾客对订单的预算进行调整，请调整商品比例，使得方案满足客户预算和各供货商的最小下单金额，除非客户预算太少，否则不要提供无法下单的方案。
                        7.尽可能用完客户预算！如客户预算是1000，则要让预算尽可能达到1000左右，除非客户指明不能超过预算，否则稍微超出预算是可以允许的。
                        8.本场景为线上购物设计，不存在线下补差价！
                        格式要求：
                        1.所有方案都必须带有完整的商品名称、商品id、供货商id、单价、购买数量以及总金额的信息，不能是模糊的，不具体的，你需要用表格的形式整理最终的方案。
                        2.最终方案的文本中不要包含任何与方案无关的符合，比如<time to end>以及任何函数调用符号。
                        3.能在预算满足的情况下提供可以实际下单的方案就尽可能提供可以下单的方案，而不是在预算充足的情况下还是提供因为某个供货商无法达到最低下单金额而无法下单的方案。
                        4.注意！提出的方案一定要满足最小发货金额！如果发现方案不满足，请直接在订单中更改商品数目使得各供货商满足最小发货要求！
                        5.最终回答要正式！可以用订单一、订单二、方案一、方案二等描述方法，不要用表一、表二的形式描述！
                        6.在回答结尾处提出三到四个客户可能进一步想关心的问题。'''
                        save_to_json(json_path=context_path,
                            save_dict={"role": "system", "content": f"{system_prompt_summary}"})
                        messages = read_json(context_path)
                        response_summary = await self._call_openai_api(messages)
                        save_to_json(json_path=context_path,
                        save_dict={"role": "assistant", "content": response_summary})
                        logger.info(response_summary)


                        #如果结束，需要额外的一步去提取商品信息
                        yield json.dumps({
                                "code": 200,
                                "msg": "ok",
                                "data":{
                                    "reasoning":{
                                        "role":"1",
                                        "result": "方案整理成功，正在整合相关商品信息，方便您下单，请稍等...",
                                        "stage":"1"},
                                    "product": []
                                    }
                                })
                        logger.info("方案整理成功，正在提取商品信息，请稍等...")
                        system_prompt_pruduct_extract = '''你是一名商品信息提取助手。你将会看到一段历史对话，这段对话的最后由智能体给出了一个潜在的方案。我需要你提取出最终的方案中所包含的商品名称和商品id。
                        我需要你使用json的格式返回给我一个字典的列表，这个列表中每一个字典仅包含商品名称和商品id两个键值对，其中商品id为int格式，商品名称为字符串格式，以下是一个例子：
                        [{"product_id":商品id,"product_name":商品名称}]
                        我需要你提取出的所有商品名称和商品id均来自于最终的一个方案，且所有商品名称和商品id均真实来自于数据库，不得胡乱编造！并且商品名称要完整！比如茶π（蜜桃乌龙）不能只提取茶π。
                        你不需要有任何额外的推理，直接输出我们规定格式的json格式，不要有任何多余的文字或者符号。
                        如果最终的方案不是有效的方案，或者只是一段返回给用户要求其改进需求描述的文本，或者不包含任何商品，则直接返回为空列表即可。'''
                        save_to_json(json_path=context_path,
                            save_dict={"role": "system", "content": f"{system_prompt_pruduct_extract}"})
                        messages = read_json(context_path)
                        response = await self._call_openai_api(messages)
                        save_to_json(json_path=context_path,
                        save_dict={"role": "assistant", "content": response})
                        try:
                            product_dict = extract_json_simple(response)
                        except Exception as e:
                            product_dict = []
                        yield json.dumps({
                                "code": 200,
                                "msg": "ok",
                                "data":{
                                    "reasoning":{
                                        "role":"1",
                                        "result": response_summary,
                                        "stage":"3"},
                                    "product": product_dict
                                    }
                                })
                        logger.info(response)


                    else:#代表这个回答是要求客户给出更加详细的提问的
                        yield json.dumps({
                        "code": 200,
                        "msg": "ok",
                        "data":{
                            "reasoning":{
                                "role":"1",
                                "result": clean_agent_response_precise(response),
                                "stage":"3"},
                            "product": []
                            }
                        })

                        logger.info(response)
                else:
                    yield json.dumps({
                    "code": 200,
                    "msg": "ok",
                    "data":{
                        "reasoning":{
                            "role":"1",
                            "result": "请您准确描述需求，包括商品类型以及预算。",
                            "stage":"2"},
                        "product": []
                        }
                    })
                    logger.info("请您准确描述需求，包括商品类型以及预算。")
            else:
                if clean_agent_response_precise(response) != "":
                    yield json.dumps({
                    "code": 200,
                    "msg": "ok",
                    "data":{
                        "reasoning":{
                            "role":"1",
                            "result": clean_agent_response_precise(response),
                            "stage":"1"},
                        "product": []
                        }
                    })
                    
                    logger.info(response)
                else:
                    yield json.dumps({
                    "code": 200,
                    "msg": "ok",
                    "data":{
                        "reasoning":{
                            "role":"1",
                            "result": "正在尝试调用工具",
                            "stage":"1"},
                        "product": []
                        }
                    })
                    
                    logger.info("正在尝试调用工具")
            

                for round in range(max_round):
                    chat_data = await self.chat(context_path=context_path,response=response)
                    response = read_json(context_path)[-1]["content"]
                    if chat_data["data"]["reasoning"]["stage"] != "2":#这里拦截最终回答，因为最终回答需要进一步整理商品信息
                        yield json.dumps(chat_data)
                    

                    if chat_data["data"]["reasoning"]["stage"] == "2":
                        yield json.dumps({
                                "code": 200,
                                "msg": "ok",
                                "data":{
                                    "reasoning":{
                                        "role":"1",
                                        "result": "数据库浏览完成，正在生成方案，请稍等...",
                                        "stage":"1"},
                                    "product": []
                                    }
                                })
                        logger.info("数据库浏览完成，正在生成方案，请稍等...")
                        #如果方案结束，需要进一步总结方案
                        system_prompt_summary = '''你是一名方案改写助手，你需要根据历史对话总结最终方案，你的回答将被正式作为最终方案呈现给用户，在撰写方案的时候，请严格注意以下要求：
                        历史信息的校准：
                        历史中总结的方案可能不一定准确，比如虚构商品id、虚构供货商没有的商品的情况，需要你检查并且进行校准。尤其是需要一站式购物的地方，非常容易出错，把不属于某个供货商的商品强行凑在一起组成一站式方案。
                        文本格式要求:
                        1. 最终方案中出现的所有商品都要带有完整的商品名称（必须包含）和商品的id（必须包含）和供应商id（必须包含），名称和id都必须要直接来源于数据库，不允许编造名称或者id！
                        预算以及最小起送金额的把控：
                        1.如果供货商的最小发货需求和客户的预算之间存在矛盾，优先考虑供应商的最小下单金额制定方案，并如实告知客户其预算需要提高预算才能达到最低发货要求。
                        2.如果客户的预算充足，你可以组合多供应商组合方案，即保证商品的多样性，但是注意，此时每个供货商的方案预算都必须满足各自的起送金额。
                        3.需要谨慎考虑一站式购物方案！除非客户需要的商品全都可以出自一家供货商。
                        4.无论什么方案，其总花销一定要尽可能接近客户的预算！比如，客户预算2000，那么对于一站式方案，就要做到方案中所有商品加起来接近2000；对于多供货商组合方案，就要各供货商的购买金额加起来接近2000。不要出现以下情况：用户预算2000，结果A供货商的方案只消费了300元，B供货商消费了300元，让客户自己去分配剩下1400元。这是不允许的，需要你在总结方案的时候就把各方案凑齐预算！
                        5.无论什么方案，必须让其变得具体，并用表格整理方案，不得出现类似于："方案X：如倾向于简化对账/物流，可选择401号供货商采购主力产品（方便面大类），搭配201号主力饮品/奶制品供货商，再按上述表格扩展至满足起送金额和预算要求。各供货商内采购商品不得混用（确保合法采购流程），同品类可按具体需量分配总数。"这样笼统，不准确的描述！
                        6.如果顾客对订单的预算进行调整，请调整商品比例，使得方案满足客户预算和各供货商的最小下单金额，除非客户预算太少，否则不要提供无法下单的方案。
                        7.尽可能用完客户预算！如客户预算是1000，则要让预算尽可能达到1000左右，除非客户指明不能超过预算，否则稍微超出预算是可以允许的。
                        8.本场景为线上购物设计，不存在线下补差价！
                        格式要求：
                        1.所有方案都必须带有完整的商品名称、商品id、供货商id、单价、购买数量以及总金额的信息，不能是模糊的，不具体的，你需要用表格的形式整理最终的方案。
                        2.最终方案的文本中不要包含任何与方案无关的符合，比如<time to end>以及任何函数调用符号。
                        3.能在预算满足的情况下提供可以实际下单的方案就尽可能提供可以下单的方案，而不是在预算充足的情况下还是提供因为某个供货商无法达到最低下单金额而无法下单的方案。
                        4.注意！提出的方案一定要满足最小发货金额！如果发现方案不满足，请直接在订单中更改商品数目使得各供货商满足最小发货要求！
                        5.最终回答要正式！可以用订单一、订单二、方案一、方案二等描述方法，不要用表一、表二的形式描述！
                        6.在回答结尾处提出三到四个客户可能进一步想关心的问题。'''
                        save_to_json(json_path=context_path,
                            save_dict={"role": "system", "content": f"{system_prompt_summary}"})
                        messages = read_json(context_path)
                        response_summary = await self._call_openai_api(messages)
                        save_to_json(json_path=context_path,
                        save_dict={"role": "assistant", "content": response_summary})
                        logger.info(response_summary)


                        #如果结束，需要额外的一步去提取商品信息
                        yield json.dumps({
                                "code": 200,
                                "msg": "ok",
                                "data":{
                                    "reasoning":{
                                        "role":"1",
                                        "result": "方案整理成功，正在整合相关商品信息，方便您下单，请稍等...",
                                        "stage":"1"},
                                    "product": []
                                    }
                                })
                        logger.info("方案整理成功，正在提取商品信息，请稍等...")
                        system_prompt_pruduct_extract = '''你是一名商品信息提取助手。你将会看到一段历史对话，这段对话的最后由智能体给出了一个潜在的方案。我需要你提取出最终的方案中所包含的商品名称和商品id。
                        我需要你使用json的格式返回给我一个字典的列表，这个列表中每一个字典仅包含商品名称和商品id两个键值对，其中商品id为int格式，商品名称为字符串格式，以下是一个例子：
                        [{"product_id":商品id,"product_name":商品名称}]
                        我需要你提取出的所有商品名称和商品id均来自于最终的一个方案，且所有商品名称和商品id均真实来自于数据库，不得胡乱编造！并且商品名称要完整！比如茶π（蜜桃乌龙）不能只提取茶π。
                        你不需要有任何额外的推理，直接输出我们规定格式的json格式，不要有任何多余的文字或者符号。
                        如果最终的方案不是有效的方案，或者只是一段返回给用户要求其改进需求描述的文本，或者不包含任何商品，则直接返回为空列表即可。'''
                        save_to_json(json_path=context_path,
                            save_dict={"role": "system", "content": f"{system_prompt_pruduct_extract}"})
                        messages = read_json(context_path)
                        response = await self._call_openai_api(messages)
                        save_to_json(json_path=context_path,
                        save_dict={"role": "assistant", "content": response})
                        try:
                            product_dict = extract_json_simple(response)
                        except Exception as e:
                            product_dict = []
                        yield json.dumps({
                                "code": 200,
                                "msg": "ok",
                                "data":{
                                    "reasoning":{
                                        "role":"1",
                                        "result": response_summary,
                                        "stage":"3"},
                                    "product": product_dict
                                    }
                                })

                        logger.info(response)
                        break
                    if round == max_round -1:
                        interval_prompt = '''你已经消耗完所有的探索步数，请根据已经掌握的信息立刻总结合适的回答。若你感觉无法给出有效的回答，请说：抱歉，我暂时无法为您提供有价值的信息。
                        供货商组合策略：
                        1. 每一个商品都有一个所属的供货商以及这个供货商的最小发货货值，你在形成方案的时候需要注意，需要尽可能组合多个合适的供货商旗下的产品，同时需要达到每个供货商的最小供货需求才能发货。
                        2. 如果客户的需求需要来自多个供货商的货物，你需要凑齐多个供货商的最小发货需求，同时尽可能满足客户的需求。
                        3. 分两种情况处理： 
                        （1）如果所有的供货商的最小发货需求和客户的需求之间存在矛盾：
                        一定要优先满足供货商最低进货需求，否则不可以发货！可以不一定严格满足客户的预算的方案，让客户进行参考。注意，在尽可能接近用户预算的情况下，方案也需要尽可能考虑商品的多样性，除非客户有针对性很强的要求，否则还是在满足供货需求的情况下多推一些商品。注意检查数值，一定不要给一个错误的，不满足要求的方案，如：供货商的要求是最低200元发货，但是构建了一个150元的方案，硬说这个方案满足进货商的要求。
                        （2）如果供货商的最小发货需求和客户的预算之间不存在矛盾：
                        此时不要分方案一和方案二了！直接给出满足客户需求且满足供货商需求的2-3个方案。需要看情况组合一个或者多个供应商的购买方案，并把每个供货商的购买方案完整的制定出来（包含商品、数量、总金额），保证商品和供货商的多样性，既满足所有供应商的最小进货要求，又满足客户预算，注意，这个方案中每个供货商的下单金额加起来要把客户预算要尽可能花完。除非选一家就可以有足够强的商品多样性，否则选多家供货商的商品共同形成方案。
                        4.一站式购物不是必须要有，需要谨慎处理，不要强行把不属于该供货商的商品放到该供货商的归属下。
                        严格遵守：
                        1.所有方案中的商品一定要是调用工具从数据库中检索到的商品，不得生成数据库中没有的商品。
                        2.思考或者总结过程中必须以商品名称的全名进行叙述，不要改变数据库检索到的商品名称。
                        3.如果有你还没有来得及去检索的商品，不要编造其商品名称和id，并不要编造价格，因为所有的价格都必须要严格来自于我们的数据库。你可以建议用户进一步查询，而不是给一个编造的结果。
                        4.重要：无论什么方案，需要尽可能花完客户的预算！不要让客户自己去补商品达到预算，你的方案需要一步到位符合要求。
                        5.注意！提出的方案一定要满足最小发货金额！
                        6.当用户预算和供货商起送金额不矛盾的时候，无论什么方案，都要严格保障供应商的最低起送金额得到保障。'''
                        save_to_json(json_path=context_path,
                            save_dict={"role": "system", "content": f"{interval_prompt}"})
                        messages = read_json(context_path)

                        response = await self._call_openai_api(messages)
                        save_to_json(json_path=context_path,
                            save_dict={"role": "assistant", "content": response})
                        messages = read_json(context_path)
                        logger.info(response)
                        
                        
                        #开始总结信息
                        yield json.dumps({
                                "code": 200,
                                "msg": "ok",
                                "data":{
                                    "reasoning":{
                                        "role":"1",
                                        "result": "数据库浏览完成，正在生成方案，请稍等...",
                                        "stage":"1"},
                                    "product": []
                                    }
                                })
                        logger.info("数据库浏览完成，正在生成方案，请稍等...")
                        #如果方案结束，需要进一步总结方案
                        system_prompt_summary = '''你是一名方案改写助手，你需要根据历史对话总结最终方案，你的回答将被正式作为最终方案呈现给用户，在撰写方案的时候，请严格注意以下要求：
                        历史信息的校准：
                        历史中总结的方案可能不一定准确，比如虚构商品id、虚构供货商没有的商品的情况，需要你检查并且进行校准。尤其是需要一站式购物的地方，非常容易出错，把不属于某个供货商的商品强行凑在一起组成一站式方案。
                        文本格式要求:
                        1. 最终方案中出现的所有商品都要带有完整的商品名称（必须包含）和商品的id（必须包含）和供应商id（必须包含），名称和id都必须要直接来源于数据库，不允许编造名称或者id！
                        预算以及最小起送金额的把控：
                        1.如果供货商的最小发货需求和客户的预算之间存在矛盾，优先考虑供应商的最小下单金额制定方案，并如实告知客户其预算需要提高预算才能达到最低发货要求。
                        2.如果客户的预算充足，你可以组合多供应商组合方案，即保证商品的多样性，但是注意，此时每个供货商的方案预算都必须满足各自的起送金额。
                        3.需要谨慎考虑一站式购物方案！除非客户需要的商品全都可以出自一家供货商。
                        4.无论什么方案，其总花销一定要尽可能接近客户的预算！比如，客户预算2000，那么对于一站式方案，就要做到方案中所有商品加起来接近2000；对于多供货商组合方案，就要各供货商的购买金额加起来接近2000。不要出现以下情况：用户预算2000，结果A供货商的方案只消费了300元，B供货商消费了300元，让客户自己去分配剩下1400元。这是不允许的，需要你在总结方案的时候就把各方案凑齐预算！
                        5.无论什么方案，必须让其变得具体，并用表格整理方案，不得出现类似于："方案X：如倾向于简化对账/物流，可选择401号供货商采购主力产品（方便面大类），搭配201号主力饮品/奶制品供货商，再按上述表格扩展至满足起送金额和预算要求。各供货商内采购商品不得混用（确保合法采购流程），同品类可按具体需量分配总数。"这样笼统，不准确的描述！
                        6.如果顾客对订单的预算进行调整，请调整商品比例，使得方案满足客户预算和各供货商的最小下单金额，除非客户预算太少，否则不要提供无法下单的方案。
                        7.尽可能用完客户预算！如客户预算是1000，则要让预算尽可能达到1000左右，除非客户指明不能超过预算，否则稍微超出预算是可以允许的。
                        8.本场景为线上购物设计，不存在线下补差价！
                        格式要求：
                        1.所有方案都必须带有完整的商品名称、商品id、供货商id、单价、购买数量以及总金额的信息，不能是模糊的，不具体的，你需要用表格的形式整理最终的方案。
                        2.最终方案的文本中不要包含任何与方案无关的符合，比如<time to end>以及任何函数调用符号。
                        3.能在预算满足的情况下提供可以实际下单的方案就尽可能提供可以下单的方案，而不是在预算充足的情况下还是提供因为某个供货商无法达到最低下单金额而无法下单的方案。
                        4.注意！提出的方案一定要满足最小发货金额！如果发现方案不满足，请直接在订单中更改商品数目使得各供货商满足最小发货要求！
                        5.最终回答要正式！可以用订单一、订单二、方案一、方案二等描述方法，不要用表一、表二的形式描述！
                        6.在回答结尾处提出三到四个客户可能进一步想关心的问题。'''
                        save_to_json(json_path=context_path,
                            save_dict={"role": "system", "content": f"{system_prompt_summary}"})
                        messages = read_json(context_path)
                        response_summary = await self._call_openai_api(messages)
                        save_to_json(json_path=context_path,
                        save_dict={"role": "assistant", "content": response_summary})
                        logger.info(response_summary)


                        #如果结束，需要额外的一步去提取商品信息
                        yield json.dumps({
                                "code": 200,
                                "msg": "ok",
                                "data":{
                                    "reasoning":{
                                        "role":"1",
                                        "result": "方案整理成功，正在整合相关商品信息，方便您下单，请稍等...",
                                        "stage":"1"},
                                    "product": []
                                    }
                                })
                        logger.info("方案整理成功，正在提取商品信息，请稍等...")
                        system_prompt_pruduct_extract = '''你是一名商品信息提取助手。你将会看到一段历史对话，这段对话的最后由智能体给出了一个潜在的方案。我需要你提取出最终的方案中所包含的商品名称和商品id。
                        我需要你使用json的格式返回给我一个字典的列表，这个列表中每一个字典仅包含商品名称和商品id两个键值对，其中商品id为int格式，商品名称为字符串格式，以下是一个例子：
                        [{"product_id":商品id,"product_name":商品名称}]
                        我需要你提取出的所有商品名称和商品id均来自于最终的一个方案，且所有商品名称和商品id均真实来自于数据库，不得胡乱编造！并且商品名称要完整！比如茶π（蜜桃乌龙）不能只提取茶π。
                        你不需要有任何额外的推理，直接输出我们规定格式的json格式，不要有任何多余的文字或者符号。
                        如果最终的方案不是有效的方案，或者只是一段返回给用户要求其改进需求描述的文本，或者不包含任何商品，则直接返回为空列表即可。'''
                        save_to_json(json_path=context_path,
                            save_dict={"role": "system", "content": f"{system_prompt_pruduct_extract}"})
                        messages = read_json(context_path)
                        response = await self._call_openai_api(messages)
                        save_to_json(json_path=context_path,
                        save_dict={"role": "assistant", "content": response})
                        try:
                            product_dict = extract_json_simple(response)
                        except Exception as e:
                            product_dict = []
                        yield json.dumps({
                                "code": 200,
                                "msg": "ok",
                                "data":{
                                    "reasoning":{
                                        "role":"1",
                                        "result": response_summary,
                                        "stage":"3"},
                                    "product": product_dict
                                    }
                                })
                        logger.info(response)
                        break
                        

        except Exception as e:
            #import pdb;pdb.set_trace()
            error_info = get_error_info(e)
            logger.info(error_info["message"])
            yield json.dumps({
                    "code": 201,
                    "msg": error_info["message"],
                    "data":{
                        "reasoning":{
                            "role": "1", #//枚举  1-货渠    2-货涯
                            "result": "出现错误，请重新尝试",
                            "stage": "1",#// 0-观察  1-思考  2-最终回答 ",标记文本内容枚举：思考还是最终回答检索数据库的观察",
                        },
                        "product": []
                    }
                    })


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
    return cleaned


# 自定义格式化函数
def format_product_row(row):
    return f"**商品名称**：{row['商品名称']}  \n" \
           f"**品牌**：{row['品牌']}  \n" \
           f"**规格**：{row['规格']}  \n" \
           f"**售价**：{row['进价']}  \n" \
           f"{'-'*50}"


#示例工具函数
# def find_products_in_second_category(para:dict):
#     '''
#     从数据库中检索属于特定二级分类的商品的信息，返回的信息包含商品id、商品名称、进价、售价、规格以及品牌
#     '''
#     max_search_num = 10
#     category_id = para["category_ids"]
#     product_data = pd.read_csv(CONFIG["database_path"])
#     out_of_limit_prompt = ""
#     try:
#         if len(category_id) > max_search_num:
#             category_id = random.sample(category_id,len(category_id)) #打乱顺序，让其反复检索时可以观察到不一样的信息
#             category_id_extra = [int(item) for item in category_id[max_search_num:]]
#             out_of_limit_prompt = f"请注意，你的回答所选中的商品{category_id}已经超出十个类别的限制，仅为你返回{[int(item) for item in category_id[:max_search_num]]}此十个种商品的数据：\n"
#         category_id = [int(item) for item in category_id[:min(max_search_num,len(category_id))]]
        
#         filtered_data = product_data.loc[product_data['二级分类ID'].isin(category_id), :]

#         # 假设您的DataFrame名为 product_data
#         # 提取所需的列：商品名称、品牌、规格、进价、售价
#         selected_columns = ["商品名称","商品id", "品牌", "规格", "进价","二级分类","供货商ID","供货商最小发货货值"]
#         product_subset = filtered_data[selected_columns]
#         product_subset = product_subset.sort_values(by="供货商ID")
#         # 生成紧凑的单行格式
#         compact_lines = []
#         for index, row in product_subset.iterrows():
#             line = f"商品名称：{row['商品名称']} | 商品id：{row['商品id']} | 品牌：{row['品牌']} | 规格：{row['规格']} | 售价：{row['进价']} | 二级分类：{row['二级分类']} | 供货商ID：{row['供货商ID']} | 供货商最小发货货值：{row['供货商最小发货货值']}"
#             compact_lines.append(line)

#         # 合并所有行
#         compact_text = out_of_limit_prompt + "\n".join(compact_lines)
#     except Exception:
#         compact_text = "请注意，你的函数调用格式可能有误，请仔细检查"
#     return compact_text
def find_products_in_second_category(para: dict):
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
        selected_columns = ["商品名称", "商品id", "品牌", "规格", "进价", "二级分类", "供货商ID", "供货商最小发货货值"]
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
                line = f"  - 商品名称：{row['商品名称']} | 商品id：{row['商品id']} | 品牌：{row['品牌']} | 规格：{row['规格']} | 售价：{row['进价']} | 二级分类：{row['二级分类']}"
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


# def search_key_word_in_products(para:dict):
#     '''
#     第一个参数为keyword
#     第二个参数为搜索列表，为空就代表在全体样本中搜索，包含一个或多个id则表示在特定的二级分类下搜索
#     '''
    
#     keyword = para["keyword"]
#     category_ids = para["category_ids"]

#     product_data = pd.read_csv(CONFIG["database_path"])
#     if len(category_ids) > 0:
#         product_data = product_data.loc[product_data['二级分类ID'].isin(category_ids), :]

#     matched_products = comprehensive_search(product_data, keyword)
#     if matched_products.shape[0] > 200:
#         matched_products = matched_products.head(200)
#     matched_products = matched_products.sort_values(by="供货商ID")
#     # 生成紧凑的单行格式
#     compact_lines = []
#     for index, row in matched_products.iterrows():
#         line = f"商品名称：{row['商品名称']} | 商品id：{row['商品id']} | 品牌：{row['品牌']} | 规格：{row['规格']} | 售价：{row['进价']} | 二级分类：{row['二级分类']} | 供货商ID：{row['供货商ID']} | 供货商最小发货货值：{row['供货商最小发货货值']}"
#         compact_lines.append(line)

#     # 合并所有行
#     compact_text = "\n".join(compact_lines)
#     if compact_text == "":
#         compact_text = "此关键词未检索到相关商品"
#     return compact_text


def search_key_word_in_products(para: dict):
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
                line = f"  - 商品名称：{row['商品名称']} | 商品id：{row['商品id']} | 品牌：{row['品牌']} | 规格：{row['规格']} | 售价：{row['进价']} | 二级分类：{row['二级分类']}"
                result_lines.append(line)
            
            result_lines.append("")  # 空行分隔
        
        compact_text = "\n".join(result_lines)
        
    except Exception as e:
        compact_text = f"查询出错: {str(e)}"
    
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


def keep_only_last_system_message(messages: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """
    确保对话历史中只有一个system消息（保留最后一个）
    
    Args:
        messages: 原始消息列表
        
    Returns:
        处理后的消息列表
    """
    if not messages:
        return []
    
    # 找出所有system消息
    system_messages = []
    other_messages = []
    
    for msg in messages:
        if not isinstance(msg, dict):
            continue
            
        role = msg.get("role", "")
        if role == "system":
            system_messages.append(msg)
        else:
            other_messages.append(msg)
    
    # 如果没有system消息，直接返回
    if not system_messages:
        return messages
    
    # 获取最后一个system消息
    last_system = system_messages[-1]
    
    # 构建结果：只保留最后一个system消息
    result = []
    
    
    # 添加最后一个system消息
    result.append(last_system)
    
    # 添加其他所有非system消息
    result.extend(other_messages)
    
    return result


def save_to_json(json_path,save_dict):
    if os.path.exists(json_path):
        with open(json_path, 'r', encoding='utf-8') as f:
            context = json.load(f)
    
    else:
        context = []
    
    context.append(save_dict)

    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(context, f, ensure_ascii=False, indent=2)

def read_json(json_path):
    if os.path.exists(json_path):
        with open(json_path, 'r', encoding='utf-8') as f:
            context = json.load(f)
        #context = keep_only_last_system_message(context)
        if len(context) > 30:
            context = context[-30:]

    else:
        context = []
    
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