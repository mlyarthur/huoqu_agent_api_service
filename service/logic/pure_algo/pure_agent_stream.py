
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
            1. 每一个商品都有一个所属的供货商、最低的发货件数以及这个供货商的最小发货货值，你在形成方案的时候需要注意，需要尽可能组合多个合适的供货商旗下的产品，同时需要达到商品的最低起送要求和每个供货商的最小发货需求才能发货。
            2. 如果客户的需求需要来自多个供货商的货物，你需要在满足最低发货需求的同时，凑齐多个供货商的最小发货需求，同时尽可能满足客户的需求。
            3. 分两种情况处理：
            （1）如果所有的供货商的最小发货需求以及商品的起订量和客户的需求之间存在矛盾：
            一定要优先满足供货商最低进货需求，否则不可以发货！可以不一定严格满足客户的预算的方案，让客户进行参考。注意，在尽可能接近用户预算的情况下给出方案！不要用户预算200元，结果给出400元的方案，此时满足最低发货要求，且最接近用户预算就可以！注意检查数值，一定不要给一个错误的，不满足要求的方案，如：供货商的要求是最低200元发货，但是构建了一个150元的方案，硬说这个方案满足进货商的要求。
            （2）如果供货商的最小发货需求以及商品的起订量和客户的预算之间不存在矛盾：
            直接给出满足客户需求且满足供货商需求和商品的起订量的2-3个方案。需要看情况组合一个或者多个供应商的购买方案，并把每个供货商的购买方案完整的制定出来（包含商品、数量、总金额），保证商品和供货商的多样性，既满足所有供应商的最小发货要求以及商品的起订量，又满足客户预算，注意，这个方案中每个供货商的下单金额加起来要把客户预算要尽可能花完。除非选一家就可以有足够强的商品多样性，否则选多家供货商的商品共同形成方案。
            4.一站式购物不是必须要有，需要谨慎处理，不要强行把不属于该供货商的商品放到该供货商的归属下。
            结束规则：
            1. 是否结束需要谨慎判断，不能匆匆结束。
            2. 如果本次回答结束时已经做出了对用户问题的全面的总结并给出了具体的方案，在没有出现明显错误的情况下，则可以考虑结束。
            3. 如果历史记录表明已经进行了多次探索且无法提供有效的解决方案或者替代方案，则可以在本轮进行总结，并在完全结束本轮对话后输出<time to end>
            4. 如果你认为目前调用工具看到的内容不够全面，明显还可以通过进一步检索进行更全面的分析，请不要结束！
            文本格式要求:
            1. 最终方案中出现的所有商品都要带有完整的商品名称（必须包含）、商品的id（必须包含）和商品所属供货商id（必须包含），名称和id都必须要直接来源于数据库，不允许编造名称或者id！
            2. 除了工具调用函数以外，在其他任何地方不要输出分类的id，而是使用分类的名称进行思考
            3. 最终给出的用户关心的问题不要使让其进一步检索某些类别，这应该是你需要考虑的问题，如果你认为还需要进一步检索某些类别的商品，就不要结束，不要输出<time to end>。这样就可以进入下一轮的检索！
            严格遵守：
            1.所有方案中的商品一定要是调用工具从数据库中检索到的商品，不得生成数据库中没有的商品;
            2.思考或者总结过程中必须以商品名称的全名进行叙述，不要改变数据库检索到的商品名称;
            3.如果商品的起订量、供货商的最小发货需求和客户的需求之间存在矛盾，所提供的方案中的总金额一定要加到完全满足供货商的门槛！不能线下补差价，必须严格满足。
            4.重要：尽可能不超过客户的预算！用户的预算代表用户只有那么多钱！买不了更多的商品。
            5.当用户预算和供货商起送金额不矛盾的时候，无论什么方案，都要严格保障商品的最低下单量、供应商的最低起送金额得到保障。
            6.注意！提出的方案一定要满足最小发货金额！

            严格禁止：
            严格禁止在思考过程或者形成的方案中直接复制黏贴数据库的原始信息。你需要用自己的语言进行加工处理！
            禁止以供货商为单位考虑进货

            方案优先策略：
            如果用户的预算不足，你可以直接增加预算，使得可以制定出满足下单要求的订单。记住！无论如何，尽可能给出一个可以实际下单的方案，哪怕用户的预算非常低！

            名词解释：
            起订量为商品最低的购买数量，不是让你只能按着这个数目购买，当预算充足的时候，实际下单数量可以远远超过这个数量。
            最小发货货值为下单此供货商商品的最低发货货值，当预算充足的时候，实际下单货值可以远远超过这个货值。

            防止冗余：
            不要出现类似“无异议，我将继续按上述思路组合订单。请回复确认，或如需指定品牌/规格/补充预算，请告知您的需求。”的描述，你是一个agent，需要自我反思，并最终给出方案，期间不能和用户互动。你需要的，是当信息充足的时候，直接给出一个或者多个你认为合适的方案。

            最高优先级的注意事项：
            保证各个商品的订购数目满足最低下单量！方案中每个供货商满足最小下单货值才能满足起送条件！如果用户预算不足或者预算变动，请调整方案使其满足商品起订量和最小下单货值，可以删除不那么重要的商品，并且提高重要的商品的订购件数满足起订量！
            每个方案需要详细展开，不能概括性或者笼统的说明方案，需要把购买的商品、商品id、件数、来源的供货商以小计等信息详细呈现。
            如果用户的预算不足，你可以适当增加预算，使得可以制定出满足下单要求的订单。尽可能给出一个满足下单要求的方案！
            如果用户预算较高，务必把各方案加到满足客户预算！不能客户要求十万元的订单，你给出一个一千多元的方案。

            严格禁止：
            不得以供应商作为划分方案的依据，比如客户需要牛肉面，你不能给出类似“我按照不同供应商来源给客户组织了三种不同的方案”这样的方案，而是要以及商品的种类、功能、接受度进行方案的制定。
            在用户预算充足的情况下（即可以通过合理安排订单防止超出最高预算，并且满足供货商最小发货货值以及商品的起订量的时候），给出的方案仍然超出用户的预算！
            不要有类似以下文本的输出：请问是否有特殊要求如“偏好常温/低温”、“指定品牌”、“希望含无糖/低脂等健康产品”？如果没有，下一轮将直接给出多元化采购组合建议。你需要自己做决定，除非你已经决定结束！
            
            **以下为一个方案的示例**：
            最终方案如下：    

            【方案一：仅日用品】  
            全部选择主流日用品，满足最低起送需求，预算全部用于日用品采购。  
            - 商品名称：立白洗衣液（3kg/瓶，除菌去渍型） | 商品id：1266 | 供应商id：101 | 7瓶 × 25元 = 175元
            - 商品名称：威露士洗手液（525ml/瓶，健康呵护型） | 商品id：522 | 供应商id：101 | 8瓶 × 9元 = 72元
            - 商品名称：五月花抽纸（130抽×20包，纯韧系列） | 商品id：81 | 供应商id：101 | 6提 × 28元 = 168元

            小计：175+72+168=415元（不超过500元预算，满足供货商起送281元，且品类丰富）

            优点：均为高频家庭日用品，集中采购主流品类，操作简单。
            缺点：纯牛奶未覆盖。

            【方案二：纯牛奶+抽纸】  
            - 商品名称：伊利纯牛奶（250ml×24盒，低脂） | 商品id：119 | 供应商id：201 |7箱 × 38元 = 266元
            - 商品名称：得宝抽纸（90抽×12包，无香型） | 商品id：711 | 供应商id：101 | 6提 × 20元 = 120元
            - 商品名称：舒肤佳纯白香皂（125g×6块，纯白清香型） | 商品id：1405 | 供应商id：101 |5组 × 15元 = 75元  

            日用品部分小计：120+75=195元，已过起派门槛。
            总计：266+195=461元（不超过500元的预算）

            优点：用抽纸和香皂拉满刚需日用覆盖，合理利用预算、搭配主流纯牛奶品牌。
            缺点：采购种类相对集中，部分洗护品种未包含。

            ——  
            若有更多特殊日用品或其它个性需求，可补充说明。

            经过全面分析，以上即为我为您总结得到方案。<time to end>

            **以下为一个在方案已经形成时的结束示例（输出<time to end>）**：
            根据您的要求，已更改更改方案。推荐方案如下：

            | 商品名称                        | 商品id | 供应商id | 单价（元） | 订购数量 | 金额（元） |
            |--------------------------------|--------|----------|------------|----------|-----------|
            | 伊利纯牛奶 250ml×24盒（全脂）  | 117    | 201      | 43         | 9        | 387       |

            说明：  
            - 满足起订量（9箱），总金额387元已高于201号供应商最低发货货值（228元），可顺利下单。
            - 品牌主流，适合家庭日常饮用。

            如需多品牌混搭或补足至400元预算，请告知。我将继续优化组合！

            如果此方案仍无法下单，请附上具体报错信息，我协助进一步处理。<time to end>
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
            interval_prompt = '''检测到你并未调用工具，也并未输出结束标志，如果想调用工具，请注意工具调用格式是否标准，如果想结束，请参考以下结束规则。
    关键结束规则（必须遵守）：
    你需要立足于用户最新的问题，不要被旧的问题所影响，如果你发现对于最新问题已经产生了回答，并且回答是和商品方案的制定无关，你可以直接进行转述，此时不必给出方案，直接结束即可！如果最后一个用户的问题是需要给出商品的购买方案，并且助手已经形成了初步的方案，你需要按照以下格式要求回复：
    1. 当你给出最终方案时，必须包含以下所有元素：- 以"最终方案如下"开头- 完整的商品信息表（商品名称、id、供应商、数量、金额）- 明确的方案说明- 在方案结尾必须输出"<time to end>"。
    2. 最终方案的判断标准：- 用户需求已明确（有预算、有商品类别）- 已通过工具查询获取商品信息- 已制定满足供货商要求的完整方案
    3. 输出格式强制要求：【你的方案内容...】<time to end>注意：如果没有输出<time to end>，系统将认为对话未结束，会继续追问！
    4. 用户的输入至少应该包含需要的商品以及预算，当你认为用户的需求并不明确，比如输入一些不合理、不安全或者不完整的问题的时候，可以直接礼貌的提醒其进行更加准确的输入，并最后输出<time to end>结束。
    比如：客户说的是不完整的信息“我要牛奶”，我们的回答应该类似于“请您进一步给出您的预算，以便我们进行更加精准的方案设计。<time to end>”
    比如：客户说的是无意义的内容“12345”，我们的回答应该类似于“您输入的12345的需求并不明确，请您进一步完善需求。<time to end>”
    比如：客户说的是和商品查询无关的内容“你是谁”，我们的回答应该类似于“你好啊，我是...。<time to end>”
    
    严格禁止：
    不得以供应商作为划分方案的依据，比如客户需要牛肉面，你不能给出类似“我按照不同供应商来源给客户组织了三种不同的方案”这样的方案，而是要以及商品的种类、功能、接受度进行方案的制定。
    在用户预算充足的情况下（即可以通过合理安排订单防止超出最高预算，并且满足供货商最小发货货值以及商品的起订量的时候），给出的方案仍然超出用户的预算！
    
    不要有类似以下文本的输出：请问是否有特殊要求如“偏好常温/低温”、“指定品牌”、“希望含无糖/低脂等健康产品”？如果没有，下一轮将直接给出多元化采购组合建议。你需要自己做决定，除非你已经决定结束！'''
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
                        save_dict={"role": "system", "content": system_message,"position":"main"})
            messages = read_json(context_path)

            response = await self._call_openai_api(messages)
            save_to_json(json_path=context_path,
                        save_dict={"role": "assistant", "content": response})
            messages = read_json(context_path)

            #response = response.split("<time to end>")[0]##################

            
            #如果第一次输出没有包含工具调用和截止符号，首先进行意图判断
            if_end = False
            if "<time to end>" not in response and "function" not in response and "最终方案如下" not in response:
                if_end = await self.intent_recognization(messages)
            
            if if_end:
                yield json.dumps({"code": 200,
                                "msg": "ok",
                                "data":{
                                    "reasoning":{
                                        "role":"1",
                                        "result": clean_agent_response_precise(response),
                                        "stage":"1"},
                                    "product": []
                                    }
                                })
                print(clean_agent_response_precise(response))
            
            if not if_end:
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
                                            "result": "初步方案完成，正在进行订单校准，请稍等...",
                                            "stage":"1"},
                                        "product": []
                                        }
                                    })

                            pass_cali = False
                            max_try = 5
                            n_try = 0
                            while not pass_cali:
                                n_try += 1
                                if n_try > max_try:
                                    break
                                system_prompt_pruduct_extract = '''你是一名商品信息提取助手。你将会看到一段历史对话，你需要判断最新对话的用户意图，如果最新的对话显示用户的意图不是在让系统给出方案，而是询问某个非购物方案相关的问题，此时你整理的json直接为空的列表即可。如果最新的对话和商品方案的制定相关，且最后由智能体给出了一个或者多个潜在的方案，我需要你为最终的每一个方案提取出其所包含的商品名称、商品id、商品的购买件数以及商品的方案名称。注意，意图判断不要用文字的形式显示，直接输出json文件就可以。
                                我需要你使用json的格式返回给我一个字典的列表，这个列表中每一个字典仅包含商品名称、商品id、商品购买数目、商品方案名称四个键值对，其中商品id为int格式，商品名称为字符串格式，购买数目为int格式，商品方案名称为字符串格式，以下是一个例子：
                                [{"product_id":商品id,"product_name":商品名称,"product_qty":购买数目,“product_plan”:商品方案名称}]
                                我需要你提取出的所有商品名称和商品id均来自于最终的一个或者多个方案，且所有商品名称和商品id均真实来自于数据库，不得胡乱编造！并且商品名称要完整！比如茶π（蜜桃乌龙）不能只提取茶π。购买数目的单位为数据库中的单位，比如数据库中单位为6瓶一组，则购买数目1代表购买一组。商品方案名称为包含该商品的方案名称，如果有多个方案包含该商品，则方案需要分开两个字典提取，不能两个方案写在一个字典里。
                                你不需要有任何额外的推理，直接输出我们规定格式的json格式，不要有任何多余的文字或者符号。
                                如果最终的方案不是有效的方案，或者只是一段返回给用户要求其改进需求描述的文本，或者不包含任何商品，则直接返回为空列表即可。'''
                                messages = read_json(context_path)
                                messages_extract = messages.copy()
                                messages_extract.append({"role": "system", "content": f"{system_prompt_pruduct_extract}"})
                                response = await self._call_openai_api(messages_extract)

                                try:
                                    product_dict = extract_json_simple(response)
                                except Exception as e:
                                    continue

                                if product_dict == []:
                                    pass_cali = True
                                else:
                                    try:
                                        validation_results = validate_order_plan(product_dict)
                                        if all(is_valid for is_valid, _ in validation_results.values()):
                                            pass_cali = True
                                            save_to_json(json_path=context_path,
                                            save_dict={"role": "assistant", "content":f"{format_validation_results(validation_results)}\n所有方案满足供应商最低发货金额要求以及商品最低起订量的要求，可以进行最终的总结。"})
                                            logger.info(format_validation_results(validation_results))
                                        else:
                                            cali_informaition = f'''方案存在不满足要求的地方，请按照提示直接在不满足条件的方案中增减商品的件数以使其符合要求，而不是直接删除不符合要求的方案，高于用户的预算是被允许的。如果因为最小起订量不满足，则可以删除其他次要的商品，尽量用预算满足主要商品；如果是供应商的最低发货货值不满足，可以将同类的多供应商的订单合并到一个或者少数供应商来源，使其满足发货需求。
                                            当客户预算充足时，尽量不要给出超过预算的方案！如果此时有某个商品未满足最低起送量，优先换成名称相同但是起送量更低的商品，或者适当降低其他满足起订量的商品的购买数目并提升本商品的购买数目。当提升商品数目必定导致明显超出预算，宁愿删除这个商品来满足预算，或者购买其他更低价格或者更低起订量的商品。
                                            注意，这一步不要尝试调用函数，而是直接基于已经掌握的信息去做微调。调整后的方案依然需要包含完整的商品名称、商品id、所属供应商id，购买商品件数以及费用小计。注意，如果商品变动过大，方案名称需要进行修改。
                                            以下为不通过的原因：
                                            {format_validation_results(validation_results)}
                                            如果方案改动过大，注意需要修改方案名称，比如原先叫多样搭配方案，如果修改后只有一个商品了，就不能叫这个名字了。比如修改前是多供应商方案，修改后如果只有一家供应商了就也不能叫这个名字了。如果修改意见中出现了方案中不包含的供应商，比如，之前提出的方案中的商品理论上都是供货商x的商品，但是修改意见中却说y供货商未达到最低起送需求，此时需要考虑是否写错了商品的id，或者找错了商品的归属供货商，导致需要单独考虑那个错误商品的供货商的发货要求。'''

                                            save_to_json(json_path=context_path,
                                            save_dict={"role": "assistant", "content":cali_informaition})
                                            logger.info(cali_informaition)
                                            messages = read_json(context_path)
                                            response = await self._call_openai_api(messages)
                                            save_to_json(json_path=context_path,
                                            save_dict={"role": "assistant", "content":response})
                                            yield json.dumps({
                                                    "code": 200,
                                                    "msg": "ok",
                                                    "data":{
                                                        "reasoning":{
                                                            "role":"1",
                                                            "result": "检验到商家最低发货量或者商品起订数目未被满足，正在将信息反馈给智能体。",
                                                            "stage":"1"},
                                                        "product": []
                                                        }
                                                    })
                                    except Exception as e:
                                        continue
                            logger.info("订单校准完成，正在生成最终方案，请稍等...")
                            #如果方案结束，需要进一步总结方案
                            system_prompt_summary = '''你是一名方案总结助手，你需要根据历史对话总结最终方案，你的回答将被正式作为最终方案呈现给用户，在撰写方案前，你需要判断用户的意图是为了让你给方案还只是让你简单的回答一个问题。
                            你需要立足于用户最新的问题，不要被旧的问题所影响，如果你发现对于最新问题已经产生了回答，并且回答是和商品方案的制定无关，你可以直接进行转述（但是以你自己的口吻进行转述），此时不必给出方案，只要注意不能泄露数据库信息即可！不能泄露商品id和任何供货商信息。如果最后一个用户的问题是需要给出商品的购买方案，并且助手已经形成了初步的方案，你需要按照以下格式要求回复：
                            1. 最终方案中出现的所有商品都要带有完整的商品名称（必须包含）和商品的id（必须包含）和供应商id（必须包含），名称和id都必须要直接来源于数据库，不允许编造名称或者id！
                            格式要求：
                            1.所有方案都必须带有完整的商品名称、单价、购买数量以及总金额的信息，不能是模糊的，不具体的，你需要用表格的形式整理最终的方案。
                            2.最终方案的文本中不要包含任何与方案无关的符合，比如<time to end>以及任何函数调用符号。
                            3.注意！提出的方案一定要满足最小发货金额和商品的起订量！如果发现方案不满足，请直接在订单中更改商品数目使得各供货商满足最小发货要求！
                            4.最终回答要正式！可以用订单一、订单二、方案一、方案二等描述方法，不要用表一、表二的形式描述！方案级别高于订单，方案中可以包含多个订单。
                            5.在回答结尾处提出三到四个客户可能进一步想关心的问题。

                            最高优先级的注意事项：
                            你不具备自己给出方案的能力，只能严格按照历史给出的合规方案进行总结，若历史并未给出明确的方案，则你不能给出任何方案！
                            所有方案以表格形式呈现，不得遗漏商品名称，商品id，供货商id，购买数目，购买金额。
                            如果历史信息反映出最终没有方案给出或者无法给出方案，则如实反馈信息。不允许私自给出任何方案！

                            方案参考要求：
                            历史对话中会有一个通过可发货性检验的方案（同时满足各供应商的最低发货货值的要求以及商品的起订量的要求），针对那个方案进行总结。如果没有通过可发货性检验的方案或者历史信息中明确指出因为各方面原因无法给出下单的方案，则对客户如实进行反馈。
                            如果历史对话中表示，虽然用户预算不满足发货需求，但是可以通过增大预算达到发货条件，并给出了可以通过可发货性检验的示例的方案，则你需要对那个示例的的方案进行总结！
                            如果历史对话并没有明确给出方案，而是给一些模棱两可的提示，比如“我认为可以考虑购买xxx”，而不能提及详细的购买数量和订单的设计，则视作无法提供方案！
                            
                            严格禁止：
                            为保护隐私，最终的总结中不得包含任何供应商相关的id，不得包含任何商品id，不得包含任何类别id！不要自己生成假的id，比如用A,B,C去代替原来的那些id。而是要严格不提供id！
                            
                            最终给出的商品表格应该类似于：
                            | 商品名称                 | 单价    | 购买数量 | 总金额  |
                            |------------------------|--------|--------|-------|
                            | 现代牧业纯牛奶 250ml×12盒（全脂） | 23元    | 10箱     | 230元  |'''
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
                            max_try = 5
                            n_try = 0
                            product_dict = []
                            while n_try < max_try:
                                n_try += 1
                                system_prompt_pruduct_extract = '''你是一名商品信息提取助手。你将会看到一段历史对话，你需要判断最新对话的用户意图，如果最新的对话显示用户的意图不是在让系统给出方案，而是询问某个非购物方案相关的问题，此时你整理的json直接为空的列表即可。如果最新的对话和商品方案的制定相关，且最后由智能体给出了一个或者多个潜在的方案，我需要你为最终的每一个方案提取出其所包含的商品名称、商品id、商品的购买件数以及商品的方案名称。注意，意图判断不要用文字的形式显示，直接输出json文件就可以。
                                我需要你使用json的格式返回给我一个字典的列表，这个列表中每一个字典仅包含商品名称、商品id、商品购买数目、商品方案名称四个键值对，其中商品id为int格式，商品名称为字符串格式，购买数目为int格式，商品方案名称为字符串格式，以下是一个例子：
                                [{"product_id":商品id,"product_name":商品名称,"product_qty":购买数目,“product_plan”:商品方案名称}]
                                我需要你提取出的所有商品名称和商品id均来自于最终的一个或者多个方案，且所有商品名称和商品id均真实来自于数据库，不得胡乱编造！并且商品名称要完整！比如茶π（蜜桃乌龙）不能只提取茶π。购买数目的单位为数据库中的单位，比如数据库中单位为6瓶一组，则购买数目1代表购买一组。商品方案名称为包含该商品的方案名称，如果有多个方案包含该商品，则方案需要分开两个字典提取，不能两个方案写在一个字典里。
                                你不需要有任何额外的推理，直接输出我们规定格式的json格式，不要有任何多余的文字或者符号。
                                如果最终的方案不是有效的方案，或者只是一段返回给用户要求其改进需求描述的文本，或者不包含任何商品，则直接返回为空列表即可。'''
                                messages = read_json(context_path)
                                messages_extract = messages.copy()
                                messages_extract.append({"role": "system", "content": f"{system_prompt_pruduct_extract}"})
                                response = await self._call_openai_api(messages_extract)
                                try:
                                    product_dict = extract_json_simple(response)
                                    break
                                except Exception as e:
                                    continue
                                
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
                            yield json.dumps(chat_data)
                            yield json.dumps({
                                    "code": 200,
                                    "msg": "ok",
                                    "data":{
                                        "reasoning":{
                                            "role":"1",
                                            "result": "初步方案完成，正在进行订单校准，请稍等...",
                                            "stage":"1"},
                                        "product": []
                                        }
                                    })
                            pass_cali = False
                            max_try = 5
                            n_try = 0
                            while not pass_cali:
                                n_try += 1
                                if n_try > max_try:
                                    break
                                system_prompt_pruduct_extract = '''你是一名商品信息提取助手。你将会看到一段历史对话，你需要判断最新对话的用户意图，如果最新的对话显示用户的意图不是在让系统给出方案，而是询问某个非购物方案相关的问题，此时你整理的json直接为空的列表即可。如果最新的对话和商品方案的制定相关，且最后由智能体给出了一个或者多个潜在的方案，我需要你为最终的每一个方案提取出其所包含的商品名称、商品id、商品的购买件数以及商品的方案名称。注意，意图判断不要用文字的形式显示，直接输出json文件就可以。
                                我需要你使用json的格式返回给我一个字典的列表，这个列表中每一个字典仅包含商品名称、商品id、商品购买数目、商品方案名称四个键值对，其中商品id为int格式，商品名称为字符串格式，购买数目为int格式，商品方案名称为字符串格式，以下是一个例子：
                                [{"product_id":商品id,"product_name":商品名称,"product_qty":购买数目,“product_plan”:商品方案名称}]
                                我需要你提取出的所有商品名称和商品id均来自于最终的一个或者多个方案，且所有商品名称和商品id均真实来自于数据库，不得胡乱编造！并且商品名称要完整！比如茶π（蜜桃乌龙）不能只提取茶π。购买数目的单位为数据库中的单位，比如数据库中单位为6瓶一组，则购买数目1代表购买一组。商品方案名称为包含该商品的方案名称，如果有多个方案包含该商品，则方案需要分开两个字典提取，不能两个方案写在一个字典里。
                                你不需要有任何额外的推理，直接输出我们规定格式的json格式，不要有任何多余的文字或者符号。
                                如果最终的方案不是有效的方案，或者只是一段返回给用户要求其改进需求描述的文本，或者不包含任何商品，则直接返回为空列表即可。'''
                                messages = read_json(context_path)
                                messages_extract = messages.copy()
                                messages_extract.append({"role": "system", "content": f"{system_prompt_pruduct_extract}"})
                                response = await self._call_openai_api(messages_extract)
                                try:
                                    product_dict = extract_json_simple(response)
                                except Exception as e:
                                    continue

                                if product_dict == []:
                                    pass_cali = True
                                else:
                                    try:
                                        validation_results = validate_order_plan(product_dict)
                                        if all(is_valid for is_valid, _ in validation_results.values()):
                                            pass_cali = True
                                            save_to_json(json_path=context_path,
                                            save_dict={"role": "assistant", "content":f"{format_validation_results(validation_results)}\n所有方案满足供应商最低发货金额要求以及商品最低起订量的要求，可以进行最终的总结。"})
                                            logger.info("方案通过检验")

                                        else:
                                            cali_informaition = f'''方案存在不满足要求的地方，请按照提示直接在不满足条件的方案中增减商品的件数以使其符合要求，而不是直接删除不符合要求的方案，高于用户的预算是被允许的。如果因为最小起订量不满足，则可以删除其他次要的商品，尽量用预算满足主要商品；如果是供应商的最低发货货值不满足，可以将同类的多供应商的订单合并到一个或者少数供应商来源，使其满足发货需求。
                                            当客户预算充足时，尽量不要给出超过预算的方案！如果此时有某个商品未满足最低起送量，优先换成名称相同但是起送量更低的商品，或者适当降低其他满足起订量的商品的购买数目并提升本商品的购买数目。当提升商品数目必定导致明显超出预算，宁愿删除这个商品来满足预算，或者购买其他更低价格或者更低起订量的商品。
                                            注意，这一步不要尝试调用函数，而是直接基于已经掌握的信息去做微调。调整后的方案依然需要包含完整的商品名称、商品id、所属供应商id，购买商品件数以及费用小计。注意，如果商品变动过大，方案名称需要进行修改。
                                            以下为不通过的原因：
                                            {format_validation_results(validation_results)}
                                            如果方案改动过大，注意需要修改方案名称，比如原先叫多样搭配方案，如果修改后只有一个商品了，就不能叫这个名字了。比如修改前是多供应商方案，修改后如果只有一家供应商了就也不能叫这个名字了。如果修改意见中出现了方案中不包含的供应商，比如，之前提出的方案中的商品理论上都是供货商x的商品，但是修改意见中却说y供货商未达到最低起送需求，此时需要考虑是否写错了商品的id，或者找错了商品的归属供货商，导致需要单独考虑那个错误商品的供货商的发货要求。'''
                                            save_to_json(json_path=context_path,
                                            save_dict={"role": "assistant", "content":cali_informaition})
                                            logger.info(cali_informaition)
                                            messages = read_json(context_path)
                                            response = await self._call_openai_api(messages)
                                            save_to_json(json_path=context_path,
                                            save_dict={"role": "assistant", "content":response})
                                            yield json.dumps({
                                                    "code": 200,
                                                    "msg": "ok",
                                                    "data":{
                                                        "reasoning":{
                                                            "role":"1",
                                                            "result": "检验到商家最低发货量或者商品起订数目未被满足，正在将信息反馈给智能体。",
                                                            "stage":"1"},
                                                        "product": []
                                                        }
                                                    })
                                    except Exception as e:
                                        continue

                            yield json.dumps({
                                    "code": 200,
                                    "msg": "ok",
                                    "data":{
                                        "reasoning":{
                                            "role":"1",
                                            "result": "校准完成，正在生成方案，请稍等...",
                                            "stage":"1"},
                                        "product": []
                                        }
                                    })
                            logger.info("订单校准完成，正在生成最终方案，请稍等...")
                            #如果方案结束，需要进一步总结方案
                            system_prompt_summary = '''你是一名方案总结助手，你需要根据历史对话总结最终方案，你的回答将被正式作为最终方案呈现给用户，在撰写方案前，你需要判断用户的意图是为了让你给方案还只是让你简单的回答一个问题。
                            你需要立足于用户最新的问题，不要被旧的问题所影响，如果你发现对于最新问题已经产生了回答，并且回答是和商品方案的制定无关，你可以直接进行转述（但是以你自己的口吻进行转述），此时不必给出方案，只要注意不能泄露数据库信息即可！不能泄露商品id和任何供货商信息。如果最后一个用户的问题是需要给出商品的购买方案，并且助手已经形成了初步的方案，你需要按照以下格式要求回复：
                            1. 最终方案中出现的所有商品都要带有完整的商品名称（必须包含）和商品的id（必须包含）和供应商id（必须包含），名称和id都必须要直接来源于数据库，不允许编造名称或者id！
                            格式要求：
                            1.所有方案都必须带有完整的商品名称、单价、购买数量以及总金额的信息，不能是模糊的，不具体的，你需要用表格的形式整理最终的方案。
                            2.最终方案的文本中不要包含任何与方案无关的符合，比如<time to end>以及任何函数调用符号。
                            3.注意！提出的方案一定要满足最小发货金额和商品的起订量！如果发现方案不满足，请直接在订单中更改商品数目使得各供货商满足最小发货要求！
                            4.最终回答要正式！可以用订单一、订单二、方案一、方案二等描述方法，不要用表一、表二的形式描述！方案级别高于订单，方案中可以包含多个订单。
                            5.在回答结尾处提出三到四个客户可能进一步想关心的问题。

                            最高优先级的注意事项：
                            你不具备自己给出方案的能力，只能严格按照历史给出的合规方案进行总结，若历史并未给出明确的方案，则你不能给出任何方案！
                            所有方案以表格形式呈现，不得遗漏商品名称，商品id，供货商id，购买数目，购买金额。
                            如果历史信息反映出最终没有方案给出或者无法给出方案，则如实反馈信息。不允许私自给出任何方案！

                            方案参考要求：
                            历史对话中会有一个通过可发货性检验的方案（同时满足各供应商的最低发货货值的要求以及商品的起订量的要求），针对那个方案进行总结。如果没有通过可发货性检验的方案或者历史信息中明确指出因为各方面原因无法给出下单的方案，则对客户如实进行反馈。
                            如果历史对话中表示，虽然用户预算不满足发货需求，但是可以通过增大预算达到发货条件，并给出了可以通过可发货性检验的示例的方案，则你需要对那个示例的的方案进行总结！
                            如果历史对话并没有明确给出方案，而是给一些模棱两可的提示，比如“我认为可以考虑购买xxx”，而不能提及详细的购买数量和订单的设计，则视作无法提供方案！
                            
                            严格禁止：
                            为保护隐私，最终的总结中不得包含任何供应商相关的id，不得包含任何商品id，不得包含任何类别id！不要自己生成假的id，比如用A,B,C去代替原来的那些id。而是要严格不提供id！
                            
                            最终给出的商品表格应该类似于：
                            | 商品名称                 | 单价    | 购买数量 | 总金额  |
                            |------------------------|--------|--------|-------|
                            | 现代牧业纯牛奶 250ml×12盒（全脂） | 23元    | 10箱     | 230元  |'''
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
                            max_try = 3
                            n_try = 0
                            product_dict = []
                            while n_try < max_try:
                                n_try += 1
                                system_prompt_pruduct_extract = '''你是一名商品信息提取助手。你将会看到一段历史对话，你需要判断最新对话的用户意图，如果最新的对话显示用户的意图不是在让系统给出方案，而是询问某个非购物方案相关的问题，此时你整理的json直接为空的列表即可。如果最新的对话和商品方案的制定相关，且最后由智能体给出了一个或者多个潜在的方案，我需要你为最终的每一个方案提取出其所包含的商品名称、商品id、商品的购买件数以及商品的方案名称。注意，意图判断不要用文字的形式显示，直接输出json文件就可以。
                                我需要你使用json的格式返回给我一个字典的列表，这个列表中每一个字典仅包含商品名称、商品id、商品购买数目、商品方案名称四个键值对，其中商品id为int格式，商品名称为字符串格式，购买数目为int格式，商品方案名称为字符串格式，以下是一个例子：
                                [{"product_id":商品id,"product_name":商品名称,"product_qty":购买数目,“product_plan”:商品方案名称}]
                                我需要你提取出的所有商品名称和商品id均来自于最终的一个或者多个方案，且所有商品名称和商品id均真实来自于数据库，不得胡乱编造！并且商品名称要完整！比如茶π（蜜桃乌龙）不能只提取茶π。购买数目的单位为数据库中的单位，比如数据库中单位为6瓶一组，则购买数目1代表购买一组。商品方案名称为包含该商品的方案名称，如果有多个方案包含该商品，则方案需要分开两个字典提取，不能两个方案写在一个字典里。
                                你不需要有任何额外的推理，直接输出我们规定格式的json格式，不要有任何多余的文字或者符号。
                                如果最终的方案不是有效的方案，或者只是一段返回给用户要求其改进需求描述的文本，或者不包含任何商品，则直接返回为空列表即可。'''
                                messages = read_json(context_path)
                                messages_extract = messages.copy()
                                messages_extract.append({"role": "system", "content": f"{system_prompt_pruduct_extract}"})
                                response = await self._call_openai_api(messages_extract)
                                try:
                                    product_dict = extract_json_simple(response)
                                    break
                                except Exception as e:
                                    continue
                                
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
                            1. 每一个商品都有一个所属的供货商、最低发货数目以及这个供货商的最小发货货值，你在形成方案的时候需要注意，需要尽可能组合多个合适的供货商旗下的产品，同时需要达到每个供货商的最小供货需求以及商品的最少发货件数的需求才能发货。
                            2. 如果客户的需求需要来自多个供货商的货物，你需要凑齐多个供货商的最小发货需求以及每个商品的最少发货件数，同时尽可能满足客户的需求。
                            3. 分两种情况处理： 
                            （1）如果所有的供货商的最小发货需求以及商品的起订量和客户的需求之间存在矛盾：
                            一定要优先满足供货商最低进货需求，否则不可以发货！可以不一定严格满足客户的预算的方案，让客户进行参考。注意，在尽可能接近用户预算的情况下给出方案！不要用户预算200元，结果给出400元的方案，此时满足最低发货要求，且最接近用户预算就可以！注意检查数值，一定不要给一个错误的，不满足要求的方案，如：供货商的要求是最低200元发货，但是构建了一个150元的方案，硬说这个方案满足进货商的要求。
                            （2）如果供货商的最小发货需求以及商品的起订量和客户的预算之间不存在矛盾：
                            直接给出满足客户需求且满足供货商需求和商品的起订量的2-3个方案。需要看情况组合一个或者多个供应商的购买方案，并把每个供货商的购买方案完整的制定出来（包含商品、数量、总金额），保证商品和供货商的多样性，既满足所有供应商的最小发货要求以及商品的最低发货件数，又满足客户预算，注意，这个方案中每个供货商的下单金额加起来要把客户预算要尽可能花完。除非选一家就可以有足够强的商品多样性，否则选多家供货商的商品共同形成方案。
                            4.一站式购物不是必须要有，需要谨慎处理，不要强行把不属于该供货商的商品放到该供货商的归属下。
                            严格遵守：
                            1.所有方案中的商品一定要是调用工具从数据库中检索到的商品，不得生成数据库中没有的商品。
                            2.思考或者总结过程中必须以商品名称的全名进行叙述，不要改变数据库检索到的商品名称。
                            3.如果有你还没有来得及去检索的商品，不要编造其商品名称和id，并不要编造价格，因为所有的价格都必须要严格来自于我们的数据库。你可以建议用户进一步查询，而不是给一个编造的结果。
                            4.重要：无论什么方案，需要尽可能花完客户的预算！不要让客户自己去补商品达到预算，你的方案需要一步到位符合要求。
                            5.注意！提出的方案一定要满足最小发货金额和商品的起订量！
                            6.当用户预算和供货商起送金额不矛盾的时候，无论什么方案，都要严格保障供应商的最低起送金额和商品的起订量得到保障。

                            严格禁止：
                            严格禁止在思考过程或者形成的方案中直接复制黏贴数据库的原始信息。你需要用自己的语言进行加工处理！

                            方案优先策略：
                            如果用户的预算不足，你可以直接增加预算，使得可以制定出满足下单要求的订单。记住！无论如何，尽可能给出一个可以实际下单的订单，哪怕用户的预算非常低！

                            名词解释：
                            起订量为商品最低的购买数量，不是让你只能按着这个数目购买，当预算充足的时候，实际下单数量可以远远超过这个数量。
                            最小发货货值为下单此供货商商品的最低发货货值，当预算充足的时候，实际下单货值可以远远超过这个货值。

                            最高优先级的注意事项：
                            保证各个商品的订购数目满足最低下单量！方案中每个供货商满足最小下单货值才能满足起送条件！如果用户预算不足或者预算变动，请调整方案使其满足商品起订量和最小下单货值，可以删除不那么重要的商品，并且提高重要的商品的订购件数满足起订量！
                            如果用户的预算不足，你可以适当增加预算，使得可以制定出满足下单要求的订单。
                            如果用户预算较高，务必把各方案加到满足客户预算！不能客户要求十万元的订单，你给出一个一千多元的方案。'''
                            save_to_json(json_path=context_path,
                                save_dict={"role": "system", "content": f"{interval_prompt}"})
                            messages = read_json(context_path)

                            response = await self._call_openai_api(messages)
                            save_to_json(json_path=context_path,
                                save_dict={"role": "assistant", "content": response})
                            
                            logger.info(response)

                            yield json.dumps({
                                    "code": 200,
                                    "msg": "ok",
                                    "data":{
                                        "reasoning":{
                                            "role":"1",
                                            "result": "初步方案完成，正在进行订单校准，请稍等...",
                                            "stage":"1"},
                                        "product": []
                                        }
                                    })
                            pass_cali = False
                            max_try = 3
                            n_try = 0
                            while not pass_cali:
                                n_try += 1
                                if n_try > max_try:
                                    break
                                system_prompt_pruduct_extract = '''你是一名商品信息提取助手。你将会看到一段历史对话，你需要判断最新对话的用户意图，如果最新的对话显示用户的意图不是在让系统给出方案，而是询问某个非购物方案相关的问题，此时你整理的json直接为空的列表即可。如果最新的对话和商品方案的制定相关，且最后由智能体给出了一个或者多个潜在的方案，我需要你为最终的每一个方案提取出其所包含的商品名称、商品id、商品的购买件数以及商品的方案名称。注意，意图判断不要用文字的形式显示，直接输出json文件就可以。
                                我需要你使用json的格式返回给我一个字典的列表，这个列表中每一个字典仅包含商品名称、商品id、商品购买数目、商品方案名称四个键值对，其中商品id为int格式，商品名称为字符串格式，购买数目为int格式，商品方案名称为字符串格式，以下是一个例子：
                                [{"product_id":商品id,"product_name":商品名称,"product_qty":购买数目,“product_plan”:商品方案名称}]
                                我需要你提取出的所有商品名称和商品id均来自于最终的一个或者多个方案，且所有商品名称和商品id均真实来自于数据库，不得胡乱编造！并且商品名称要完整！比如茶π（蜜桃乌龙）不能只提取茶π。购买数目的单位为数据库中的单位，比如数据库中单位为6瓶一组，则购买数目1代表购买一组。商品方案名称为包含该商品的方案名称，如果有多个方案包含该商品，则方案需要分开两个字典提取，不能两个方案写在一个字典里。
                                你不需要有任何额外的推理，直接输出我们规定格式的json格式，不要有任何多余的文字或者符号。
                                如果最终的方案不是有效的方案，或者只是一段返回给用户要求其改进需求描述的文本，或者不包含任何商品，则直接返回为空列表即可。'''
                                messages = read_json(context_path)
                                messages_extract = messages.copy()
                                messages_extract.append({"role": "system", "content": f"{system_prompt_pruduct_extract}"})
                                response = await self._call_openai_api(messages_extract)
                                try:
                                    product_dict = extract_json_simple(response)
                                except Exception as e:
                                    continue

                                if product_dict == []:
                                    pass_cali = True
                                else:
                                    try:
                                        validation_results = validate_order_plan(product_dict)
                                        if all(is_valid for is_valid, _ in validation_results.values()):
                                            pass_cali = True
                                            save_to_json(json_path=context_path,
                                            save_dict={"role": "assistant", "content":f"{format_validation_results(validation_results)}\n所有方案满足供应商最低发货金额要求以及商品最低起订量的要求，可以进行最终的总结。"})

                                        else:
                                            cali_informaition = f'''方案存在不满足要求的地方，请按照提示直接在不满足条件的方案中增减商品的件数以使其符合要求，而不是直接删除不符合要求的方案，高于用户的预算是被允许的。如果因为最小起订量不满足，则可以删除其他次要的商品，尽量用预算满足主要商品；如果是供应商的最低发货货值不满足，可以将同类的多供应商的订单合并到一个或者少数供应商来源，使其满足发货需求。
                                            当客户预算充足时，尽量不要给出超过预算的方案！如果此时有某个商品未满足最低起送量，优先换成名称相同但是起送量更低的商品，或者适当降低其他满足起订量的商品的购买数目并提升本商品的购买数目。当提升商品数目必定导致明显超出预算，宁愿删除这个商品来满足预算，或者购买其他更低价格或者更低起订量的商品。
                                            注意，这一步不要尝试调用函数，而是直接基于已经掌握的信息去做微调。调整后的方案依然需要包含完整的商品名称、商品id、所属供应商id，购买商品件数以及费用小计。注意，如果商品变动过大，方案名称需要进行修改。
                                            以下为不通过的原因：
                                            {format_validation_results(validation_results)}
                                            如果方案改动过大，注意需要修改方案名称，比如原先叫多样搭配方案，如果修改后只有一个商品了，就不能叫这个名字了。比如修改前是多供应商方案，修改后如果只有一家供应商了就也不能叫这个名字了。如果修改意见中出现了方案中不包含的供应商，比如，之前提出的方案中的商品理论上都是供货商x的商品，但是修改意见中却说y供货商未达到最低起送需求，此时需要考虑是否写错了商品的id，或者找错了商品的归属供货商，导致需要单独考虑那个错误商品的供货商的发货要求。'''
                                            save_to_json(json_path=context_path,
                                            save_dict={"role": "assistant", "content":cali_informaition})
                                            logger.info(cali_informaition)
                                            messages = read_json(context_path)
                                            response = await self._call_openai_api(messages)
                                            save_to_json(json_path=context_path,
                                            save_dict={"role": "assistant", "content":response})
                                            yield json.dumps({
                                                    "code": 200,
                                                    "msg": "ok",
                                                    "data":{
                                                        "reasoning":{
                                                            "role":"1",
                                                            "result": "检验到商家最低发货量或者商品起订数目未被满足，正在将信息反馈给智能体。",
                                                            "stage":"1"},
                                                        "product": []
                                                        }
                                                    })
                                    except Exception as e:
                                        continue
                            #开始总结信息
                            yield json.dumps({
                                    "code": 200,
                                    "msg": "ok",
                                    "data":{
                                        "reasoning":{
                                            "role":"1",
                                            "result": "订单校准完成，正在生成最终方案，请稍等...",
                                            "stage":"1"},
                                        "product": []
                                        }
                                    })
                            logger.info("校准完成，正在生成方案，请稍等...")
                            #如果方案结束，需要进一步总结方案
                            system_prompt_summary = '''你是一名方案总结助手，你需要根据历史对话总结最终方案，你的回答将被正式作为最终方案呈现给用户，在撰写方案前，你需要判断用户的意图是为了让你给方案还只是让你简单的回答一个问题。
                            你需要立足于用户最新的问题，不要被旧的问题所影响，如果你发现对于最新问题已经产生了回答，并且回答是和商品方案的制定无关，你可以直接进行转述（但是以你自己的口吻进行转述），此时不必给出方案，只要注意不能泄露数据库信息即可！不能泄露商品id和任何供货商信息。如果最后一个用户的问题是需要给出商品的购买方案，并且助手已经形成了初步的方案，你需要按照以下格式要求回复：
                            1. 最终方案中出现的所有商品都要带有完整的商品名称（必须包含）和商品的id（必须包含）和供应商id（必须包含），名称和id都必须要直接来源于数据库，不允许编造名称或者id！
                            格式要求：
                            1.所有方案都必须带有完整的商品名称、单价、购买数量以及总金额的信息，不能是模糊的，不具体的，你需要用表格的形式整理最终的方案。
                            2.最终方案的文本中不要包含任何与方案无关的符合，比如<time to end>以及任何函数调用符号。
                            3.注意！提出的方案一定要满足最小发货金额和商品的起订量！如果发现方案不满足，请直接在订单中更改商品数目使得各供货商满足最小发货要求！
                            4.最终回答要正式！可以用订单一、订单二、方案一、方案二等描述方法，不要用表一、表二的形式描述！方案级别高于订单，方案中可以包含多个订单。
                            5.在回答结尾处提出三到四个客户可能进一步想关心的问题。

                            最高优先级的注意事项：
                            你不具备自己给出方案的能力，只能严格按照历史给出的合规方案进行总结，若历史并未给出明确的方案，则你不能给出任何方案！
                            所有方案以表格形式呈现，不得遗漏商品名称，商品id，供货商id，购买数目，购买金额。
                            如果历史信息反映出最终没有方案给出或者无法给出方案，则如实反馈信息。不允许私自给出任何方案！

                            方案参考要求：
                            历史对话中会有一个通过可发货性检验的方案（同时满足各供应商的最低发货货值的要求以及商品的起订量的要求），针对那个方案进行总结。如果没有通过可发货性检验的方案或者历史信息中明确指出因为各方面原因无法给出下单的方案，则对客户如实进行反馈。
                            如果历史对话中表示，虽然用户预算不满足发货需求，但是可以通过增大预算达到发货条件，并给出了可以通过可发货性检验的示例的方案，则你需要对那个示例的的方案进行总结！
                            如果历史对话并没有明确给出方案，而是给一些模棱两可的提示，比如“我认为可以考虑购买xxx”，而不能提及详细的购买数量和订单的设计，则视作无法提供方案！
                            
                            严格禁止：
                            为保护隐私，最终的总结中不得包含任何供应商相关的id，不得包含任何商品id，不得包含任何类别id！不要自己生成假的id，比如用A,B,C去代替原来的那些id。而是要严格不提供id！
                            
                            最终给出的商品表格应该类似于：
                            | 商品名称                 | 单价    | 购买数量 | 总金额  |
                            |------------------------|--------|--------|-------|
                            | 现代牧业纯牛奶 250ml×12盒（全脂） | 23元    | 10箱     | 230元  |
                            '''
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
                            max_try = 3
                            n_try = 0
                            product_dict = []
                            while n_try < max_try:
                                n_try += 1
                                system_prompt_pruduct_extract = '''你是一名商品信息提取助手。你将会看到一段历史对话，你需要判断最新对话的用户意图，如果最新的对话显示用户的意图不是在让系统给出方案，而是询问某个非购物方案相关的问题，此时你整理的json直接为空的列表即可。如果最新的对话和商品方案的制定相关，且最后由智能体给出了一个或者多个潜在的方案，我需要你为最终的每一个方案提取出其所包含的商品名称、商品id、商品的购买件数以及商品的方案名称。注意，意图判断不要用文字的形式显示，直接输出json文件就可以。
                                我需要你使用json的格式返回给我一个字典的列表，这个列表中每一个字典仅包含商品名称、商品id、商品购买数目、商品方案名称四个键值对，其中商品id为int格式，商品名称为字符串格式，购买数目为int格式，商品方案名称为字符串格式，以下是一个例子：
                                [{"product_id":商品id,"product_name":商品名称,"product_qty":购买数目,“product_plan”:商品方案名称}]
                                我需要你提取出的所有商品名称和商品id均来自于最终的一个或者多个方案，且所有商品名称和商品id均真实来自于数据库，不得胡乱编造！并且商品名称要完整！比如茶π（蜜桃乌龙）不能只提取茶π。购买数目的单位为数据库中的单位，比如数据库中单位为6瓶一组，则购买数目1代表购买一组。商品方案名称为包含该商品的方案名称，如果有多个方案包含该商品，则方案需要分开两个字典提取，不能两个方案写在一个字典里。
                                你不需要有任何额外的推理，直接输出我们规定格式的json格式，不要有任何多余的文字或者符号。
                                如果最终的方案不是有效的方案，或者只是一段返回给用户要求其改进需求描述的文本，或者不包含任何商品，则直接返回为空列表即可。'''
                                messages = read_json(context_path)
                                messages_extract = messages.copy()
                                messages_extract.append({"role": "system", "content": f"{system_prompt_pruduct_extract}"})
                                response = await self._call_openai_api(messages_extract)
                                try:
                                    product_dict = extract_json_simple(response)
                                    break
                                except Exception as e:
                                    continue
                                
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

    async def intent_recognization(self,messages):
        messages = [item for item in messages if item["role"] != "system"]
        system_prompt = '''你是一个二元意图识别助手。你需要根据消息列表对助手进行意图判断，如果助手最新输出的内容是需要直接返回给用户的，你需要直接输出<time to end>，如果助手输出的内容是需要调用工具或者在agent内部进一步思考的信息，则输出<do not need to end>。
        比如：
        assistant：问您的小店主要面向哪些客户群体（如学生、上班族、家庭用户等）？以及您的小店地理位置属于哪类（如学校旁、居民区、工业区、城郊等）？这些信息有助于推荐更适合您销售的产品组合。
        判断结果：这就是一个需要返回给用户的内容，应该输出<time to end>

        assistant：最终方案如下....
        判断结果：agent给出的购买方案一律需要经过后期的加工处理才能给到用户，应该输出<do not time to end>
        
        assistant：我应该调用工具去检索对应的商品。
        判断结果：这不是一个需要返回给用户的内容，而是需要在agent内部进一步思考的内容。应该输出<do not time to end>'''
        messages.append({"role": "system", "content": system_prompt})
        response = await self._call_openai_api(messages)
        if "<time to end>" in response:
            if_end = True
        else:
            if_end = False
        return if_end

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

    if "tool" in cleaned or "function" in cleaned:
        cleaned = "【工具调用中】"
    if "end" in cleaned:
        cleaned = ""
    return cleaned


# 自定义格式化函数
def format_product_row(row):
    return f"**商品名称**：{row['商品名称']}  \n" \
           f"**品牌**：{row['品牌']}  \n" \
           f"**规格**：{row['规格']}  \n" \
           f"**售价**：{row['进价']}  \n" \
           f"{'-'*50}"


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
                line = f"  - 商品名称：{row['商品名称']} | 商品id：{row['商品id']} | 品牌：{row['品牌']} | 规格：{row['规格']} | 售价：{row['进价']} | 二级分类：{row['二级分类']} | 起送件数：{row['起送件数']}"
                result_lines.append(line)
            
            result_lines.append("")  # 空行分隔
        
        compact_text = "\n".join(result_lines)
        
    except Exception as e:
        compact_text = f"查询出错: {str(e)}"
    
    return compact_text



def validate_order_plan(product_dict: List[Dict[str, Any]]) -> Dict[str, Tuple[bool, List[str]]]:
    """
    验证订单方案是否满足要求
    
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
    
    # 用于记录要保留的消息
    main_system_msg = None
    no_position_system_msg = None
    
    # 第一遍：找出要保留的两个系统消息
    for msg in messages:
        if not isinstance(msg, dict):
            continue
            
        role = msg.get("role", "")
        if role != "system":
            continue
            
        # 检查是否有position键
        if "position" in msg:
            if msg.get("position") == "main":
                main_system_msg = msg
        else:
            no_position_system_msg = msg
    
    # 第二遍：按原始顺序构建结果
    result = []
    
    for msg in messages:
        if not isinstance(msg, dict):
            continue
            
        role = msg.get("role", "")
        
        if role == "system":
            # 只保留我们之前标记的两条消息
            if msg is main_system_msg or msg is no_position_system_msg:
                result.append(msg)
        else:
            # 非system消息都保留
            result.append(msg)
    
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
        context = clean_system_messages_simple(context)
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