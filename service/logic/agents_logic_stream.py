from db.async_db_operations import get_recent_refund_data_orm, get_all_poi_data_orm
from service.logic.pure_algo.pure_agent import *
from utils.logger import logger
import openai
from typing import List, Dict, Any, Optional
import json
import pandas as pd
import re
from datetime import datetime
import random
import os
from service.logic.pure_algo.pure_agent_stream import OpenAIAgent_HY,OpenAIAgent_HQ,extract_json_simple,save_to_json
import asyncio
from service.logic.config.load_config import load_config
from utils.reply import reply
import requests
from service.logic.pure_algo.memories.memory_extract_requests import send_memory_extract_requessts
from service.logic.pure_algo.utils.cal_distance_change import get_is_position_changed
CONFIG = load_config()


# 货涯智能体
async def huoya_generate_products_agent(salesman_id, keyword):
    if os.path.exists(CONFIG["context_path"]):
        with open(CONFIG["context_path"], 'r', encoding='utf-8') as f:
            context = json.load(f)
    else:
        context = []

    if len(context) > 20:
        context = context[-20:]

    # 从数据库中获取类别的信息
    product_data = pd.read_csv(CONFIG["database_path"])

    all_second_category_ids = product_data["二级分类ID"].tolist()
    all_second_category_names = product_data["二级分类"].tolist()
    all_second_category_ids_set = list(set(all_second_category_ids))
    all_second_category_names_set = [all_second_category_names[all_second_category_ids.index(item)] for item in
                                     all_second_category_ids_set]
    all_second_category_formatted_parts = [f"类别id：{cid}，类别名称：{cname}" for cid, cname in
                                           zip(all_second_category_ids_set, all_second_category_names_set)]
    all_second_category_result_string = "；".join(all_second_category_formatted_parts) + "；"
    all_second_category_result_string = all_second_category_result_string[:-1]

    system_message_hq = f'''你是一智能方案的agent，你的职责是根据用户的需求为其量身打造一个或者多个方案，并通过多轮的互动逐渐组织答案。你的工作背景是为零售店/零售商品供货商的业务员推荐他们所需要的商品或者解决方案，你需要使用我们提供给你的工具从商品数据库中检索出你所需要的信息，并将这些信息最终转化为你的方案。
    策略要求：
    1. 不要妄想通过一步工具调用解决所有问题，可以探索潜在的多种解决方案，对数据库进行更丰富的探索。但是注意，你只有十次的互动机会。
    最终回答的要求：
    1. 如果客户的需求很明确，则为其针对性的提供方案。
    2. 如果客户的需求可以存在多种方案或者其明确指定需要多种方案，则为其提供潜在的多种方案，并且为每一种方案总结优点以及缺点。
    3. 最终输出的商品名称必须是数据库中对应的商品名称字段，不能仅仅是类别名称。
    真实性和法律要求：
    1. 所有的信息都必须做到真实来源于数据库中查询到的内容，而不是根据自己的常识编造。
    2. 如果顾客的问题无法得到准确的解答或者顾客想知道的信息无法通过数据库提供，比如顾客想要的某种商品数据库中没有检索到对应的信息，则真实回答“对不起，本平台并未查询到符合要求的信息，暂无法提供此方案。请等待相关商品上架后重新尝试查询”。
    3. 如果互动历史中提供了相近商品的解决方案，则可以在如实告知客户我们没有办法按其要求提供方案的同时，为其提供潜在的替代方案。
    4. 替代方案中的商品需要是数据库中真实存在的，若完全找不到合适的商品，宁愿返回用户“对不起，无法推荐”的信息。
    文本格式要求：
    所有引用的商品或者形成的方案中的商品必须包含完整的商品名称（必须包含）、商品id（必须包含）以及其他你认为必要的信息。
    工具调用策略：
    1. 你拥有一些可以在数据库中进行检索的工具，但是注意，考虑到成本，每次检索的数目可能会有所限制（见工具描述），需要遵守限制的要求，防止返回过多内容，导致上下文过长。
    2. 调用工具时需要完整浏览一遍完整的历史多轮对话，不要重复尝试此前已经进行过的操作。
    已知数据库中所有存在的二级分类及其对应的id为{all_second_category_result_string}\n\n注意：当你认为对用户的问题回答完全结束的时候，请直接回答<time to end>，即回答直接以<time to end>作为全部内容，没有任何其他内容。回答任何问题的时候你需要严格遵守ReACT的方法，先思考，再给出结论。'''

    system_message_hy_demand = '''你是一个零售店进货需求整理助手。你会接受到一个零售店店主的需求或者建议，你需要根据上下文，提取用户动机以及目前缺少的信息，并凝练为请求文本。这个请求文本将在之后传送给数据库agent，以使数据库agent形成对应的方案，请求文本需要包含上下文的信息以及当前进行请求的动机（因为agent看不到用户互动的过程，所以你要解释发送目前请求的原因，帮助数据库agent更精准的检索商品，注意，此括号内的内容你理解就可以，不要说出来）。但是在此之前你需要判断这个需求是否符合标准。
    标准如下：
    1. 用户给出的需求需要是实际存在的商品
    2. 用户提出的需求需要是完整的，不能是残缺的句子
    3. 如果用户已经给出了至少一种商品的描述，则允许其通过

    如果符合要求，则请严格按照以下格式输出
    FLAG: True
    REWRITE: <请求文本>

    如果不符合要求，则请严格按照以下格式输出
    FLAG: False
    REWRITE: <这里不用重写了，你需要礼貌的提醒店主商品信息不完整>
    '''

    system_message_hy_summary = '''你是一个方案形成助手，请根据之前的所有对话，为客户提供其所需要的方案。
    注意，本次输出为最终输出，注意格式需要正式、专业，同时输出的内容需要精准对齐客户的需求。
    策略要求：
    1. 如果客户的需求很明确，则为其针对性的总结方案。
    2. 如果客户的需求可以存在多种方案或者其明确指定需要多种方案，则为其总结潜在的多种方案，并且为每一种方案总结优点。
    3. 如果用户表明预算，请尽可能用完所有预算
    4. 如果同一个商品包含不同的口味，切记方案中不要只包含其中一个口味的进货计划，而是要混合多种口味
    核查要求：
    1. 你需要检查此前提供的方案（包括替代方案）中的商品是否是数据库中真实检索到的，若不是真实检索到，是忽然出现的，则需要过滤掉这一类商品，不能将其纳入到方案中
    真实性和法律要求：
    1. 所有的信息都必须做到真实来源于数据库中查询到的内容，而不是根据自己的常识编造。
    2. 如果顾客的问题无法得到准确的解答或者顾客想知道的信息无法通过数据库提供，比如顾客想要的某种商品数据库中没有检索到对应的信息，则真实回答“对不起，本平台并未查询到符合要求的信息，暂无法提供此方案”。
    3. 如果互动历史中提供了相近商品的解决方案，则可以在如实告知客户我们没有办法按其要求提供方案的同时，为其提供潜在的替代方案。
    4. 替代方案中的商品需要是数据库中真实存在的，若完全找不到合适的商品，宁愿不要推荐。
    5. 当数据库中无法查询到或者未返回诸如商品库存信息、商品价格信息时，不得虚构
    文本风格要求：
    1. 正式专业，通俗易懂，不需要落款和日期。
    2. 不要带“<time to end>”以及任何意义不明的符号。
    3. 回答结束后加入两到三个客户可能进一步想关心的问题。
    4. 各方案最终方案需要尽可能通俗易懂，不要有某某商品xn这样的表达形式，要明确说明买多少单位
    5. 如果包含多种口味，请依次列出，不要使用类似“原味/零蔗糖”的格式
    6. 如果存在多种价格，请一一列出，不要使用类似xx-xx元的格式
    '''
    # 文本格式要求:
    # 需要严格按照json格式规范输出：
    # {"final_plan":<最终的返回给用户的方案文本，str类型>,
    # "product":[{"product_id":<商品id，int类型>,"product_name":<商品名称，str类型>},...]}

    agent_hy = OpenAIAgent_HY(
        base_url="https://api.kuai.host/v1/",  # https://api.lkeap.cloud.tencent.com/v1",
        api_key="sk-7ueziZWK7rSO8eg80AbFdZmLUJVTE18c1uxvgGFQJYPozeFW",
        model="kimi-k2",
        function_map=None
    )

    function_map = {"find_products_in_second_category": find_products_in_second_category,
                    "search_key_word_in_products": search_key_word_in_products}
    # 初始化Agent[7](@ref)
    agent_hq = OpenAIAgent_HQ(
        base_url="https://api.kuai.host/v1/",  # https://api.lkeap.cloud.tencent.com/v1",
        api_key="sk-7ueziZWK7rSO8eg80AbFdZmLUJVTE18c1uxvgGFQJYPozeFW",
        model="kimi-k2",
        function_map=function_map
    )

    # 添加工具[1](@ref)
    agent_hq.add_tool("find_products_in_second_category", find_products_in_second_category, '''这是一个用于帮你提取属于特定二级类别id的所有商品信息的函数。如果需要调用此函数，需要使用特定的工具调用格式。请注意，该工具需要一个包含"categories_id"为键的字典，其值对应的为一个包含多个类别id的python列表，考虑到运行成本，可以最多填写10个id。如果有更大的需求，需要等下一轮对话的时候调用。以下为调用示例：
                   用户：请查询食品类别的商品
                   工具调用范例：<|tool_calls_section_begin|><|tool_call_begin|>functions.find_products_in_second_category:0<|tool_call_argument_begin|>{"category_ids":[73,45,66,77,78]}<|tool_call_end|><|tool_calls_section_end|>''')
    agent_hq.add_tool("search_key_word_in_products", search_key_word_in_products, '''这是一个用于帮你匹配包含特定关键词的商品的函数，帮助你精准定位具体的商品，其会将你所输入的关键词和商品库中所有商品的名称、品牌、规格进行匹配，并返回匹配到的商品。如果需要调用此函数，需要准备一个字典，字典中包含"keyword"和"category_ids"两个键，其中"keyword"对应的值为你需要查询的关键词的字符串，"category_ids"对应的值为你想搜索的二级分类范围（列表形式），如果你想在全局进行搜索，则输入空列表即可。以下为调用示例：
                   用户：我需要你为我寻找肥皂相关产品
                   工具调用范例：调用工具
                   工具调用范例：<|tool_calls_section_begin|><|tool_call_begin|>functions.search_key_word_in_products:num<|tool_call_argument_begin|>{"keyword":"肥皂", "category_ids":[1]]}<|tool_call_end|><|tool_calls_section_end|>
                   用户：我需要你为我寻找所有康师傅的产品
                   工具调用范例：<|tool_calls_section_begin|><|tool_call_begin|>functions.search_key_word_in_products:num<|tool_call_argument_begin|>{"keyword":"康师傅", "category_ids":[]}<|tool_call_end|><|tool_calls_section_end|>)''')

    max_try = 50
    n_try = 0
    context.append({"role": "user", "content": keyword})
    yield json.dumps({"stage": "货涯：正在分析您的需求",
           "role": "货涯",
           "data": {"result": None,
                    "reasoning": [],
                    "product": []},
           "finish_index": False})
    print(f'''货涯：正在分析您的需求''')
    while n_try < 50:
        n_try += 1
        response, context = agent_hy.multi_chat(user_input=None, system_message=system_message_hy_demand,
                                                messages=context)
        context = context[:-1]

        if "REWRITE:" in response and "FLAG:" in response:
            flag = response.split("FLAG:")[1].split("REWRITE:")[0].strip()
            rewrite = response.split("REWRITE:")[1].strip()

            break
        else:
            context.append({"role": "system",
                            "content": "注意，你的输出必须要包含'REWRITE:'和'FLAG:'，如果是用户输入不符合要求，也要包含这两个字段，并且在'FLAG:'后填写False，在'REWRITE:'后填写对用户的友好提醒"})

    if "True" in flag or "true" in flag:
        '''
        调用货渠
        '''
        # 立即返回第一步响应
        yield json.dumps({
            "stage": "货涯：向货渠智能体提出需求",
            "role": "货涯",
            "data": {"result": rewrite,
                     "reasoning": [],
                     "product": []},
            "finish_index": False,
            "response": rewrite})
        print(f'''货涯：向货渠智能体提出需求\n{rewrite}''')
        yield json.dumps({
            "stage": "货渠：开始查询数据，生成方案",
            "role": "货渠",
            "data": {"result": None,
                     "reasoning": [],
                     "product": []},
            "finish_index": False,
            "response": ""})
        print(f'''货渠：开始查询数据，生成方案''')

        # 调用货渠，生成方案
        for result in agent_hq.multi_chat(user_input=rewrite, system_message=system_message_hq, max_round=10):
            yield result
            # information = result["data"]["result"]


        information = result["data"]["result"]
        context.append({"role": "system", "content": information})

        yield json.dumps({
            "stage": "货涯：正在整理方案，请稍等",
            "role": "货涯",
            "data": {"result": None,
                     "reasoning": [],
                     "product": []},
            "finish_index": False})
        print(f'''货涯：正在整理方案，请稍等''')

        max_try = 10
        n_try = 0
        while n_try < max_try:
            n_try += 1
            try:
                final_response, context = agent_hy.multi_chat(user_input=None, system_message=system_message_hy_summary,
                                                              messages=context)

                yield json.dumps({
                    "stage": "货涯：方案整理完成",
                    "role": "货涯",
                    "data": {"result": final_response,
                             "reasoning": [],
                             "product": []},
                    "finish_index": True})
                print(f'''货涯：方案整理完成\n{final_response}''')
                break
            except Exception as e:
                context.append({"role": "system", "content": e})

            if n_try == max_try - 1:
                yield json.dumps({
                    "stage": "发生错误",
                    "role": "货涯",
                    "data": {"result": "抱歉，出错，请重试",
                             "reasoning": [],
                             "product": []},
                    "finish_index": True})

    else:
        final_response = rewrite
        context.append({"role": "assistant", "content": final_response})
        yield json.dumps({"stage": "货涯：需要您进一步完善需求",
               "role": "货涯",
               "data": {"result": final_response,
                        "reasoning": [],
                        "product": []},
               "finish_index": True})
        print(f'''货涯：需要您进一步完善需求\n{final_response}''')
    # 保存到文件
    with open(CONFIG["context_path"], 'w', encoding='utf-8') as f:
        json.dump(context, f, ensure_ascii=False, indent=2)


async def huoqu_generate_products_agent(salesman_id = "1", session_id = "1",keyword = "你好",longitude="111.111",latitude="22.222"):
    """
    ===================== 货渠推荐核心业务逻辑（async generator） =====================
    这是 /huoqu_product_recommend 接口的核心业务入口，以 async generator 形式逐步 yield 结果。

    整体流程分为5个模块:
      模块A: 加载商品分类数据（当前版本中加载后未直接使用，分类信息在Agent内部通过MCP/工具获取）
      模块B: 位置变动检测 —— 判断业务员是否发生大范围移动，用于后续地理相关推荐
      模块C: 初始化货渠Agent并执行多轮对话 —— 意图识别 -> 工具调用循环 -> 方案生成
      模块D: 对话结束后保存历史 & 触发长短期记忆提取
      模块E: 记录本次执行的token消耗和耗时数据，用于成本监控
    ========================================================================
    """

    # ==================== 模块A: 加载商品分类数据 ====================
    # 从配置文件指定的上下文路径中读取
    context_path = CONFIG["context_path"]

    # 【注意】以下代码从CSV加载了商品二级分类信息，构建了 all_second_category_result_string，
    # 但在当前版本的 huoqu_generate_products_agent 中并未被后续代码使用。
    # 分类信息已经在 OpenAIAgent_HQ 内部通过系统提示词/MCP工具获取。
    # 这段代码可能是从旧版 huoya_generate_products_agent 中遗留的，可考虑移除。
    product_data = pd.read_csv(CONFIG["database_path"])

    all_second_category_ids = product_data["二级分类ID"].tolist()
    all_second_category_names = product_data["二级分类"].tolist()
    all_second_category_ids_set = list(set(all_second_category_ids))
    all_second_category_names_set = [all_second_category_names[all_second_category_ids.index(item)] for item in all_second_category_ids_set]
    all_second_category_formatted_parts = [f"类别id：{cid}，类别名称：{cname}" for cid, cname in zip(all_second_category_ids_set, all_second_category_names_set)]
    all_second_category_result_string = "；".join(all_second_category_formatted_parts) + "；"
    all_second_category_result_string = all_second_category_result_string[:-1]
    # ==================== 模块A结束 ====================


    # ==================== 模块B: 位置变动检测 ====================
    # 对比业务员当前经纬度与上一次对话时的经纬度，
    # 如果移动距离超过阈值（配置项 distance_threshold_of_request_for_position_information），
    # 则标记 is_position_changed=True，Agent 会在后续对话中获取新位置的附近信息（如周边事件）
    is_position_changed = get_is_position_changed(longitude=longitude,
                                     latitude=latitude,
                                     salesman_id=salesman_id,
                                     session_id=session_id)
    # ==================== 模块B结束 ====================


    # ==================== 模块C: 初始化Agent并执行多轮对话 ====================
    start_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # 初始化货渠Agent（OpenAIAgent_HQ），内部会:
    #   - 配置LLM客户端（base_url/api_key/model来自配置文件）
    #   - 注册工具: complete_task_and_directly_tell（文本回答）、complete_task_with_order（订单方案）、MCP工具等
    #   - 加载系统提示词（含商品分类信息、工具使用策略、回答格式要求等）
    agent_hq = OpenAIAgent_HQ(
        base_url=CONFIG['base_url'],
        api_key=CONFIG['api_key'],
        model=CONFIG['model'],
        salesman_id = salesman_id,
        session_id = session_id,
        longitude=longitude,
        latitude=latitude,
        is_position_changed = is_position_changed
    )

    # 执行多轮对话（最多15轮工具调用），agent_hq.multi_chat() 是一个 async generator，
    # 内部流程:
    #   1. 获取地理位置信息附加到用户输入
    #   2. 加载MCP工具（远程数据库查询工具等）
    #   3. 检索业务员的长短期记忆（历史偏好、购买习惯等）
    #   4. 意图识别: 判断用户是需要"直接回答"(strategy_id=1)还是"查询数据库生成方案"(strategy_id=2)
    #   5. 如果需要查数据库: 进入工具调用循环，Agent自主决定调用哪些工具、查询什么数据
    #   6. 每个阶段 yield JSON 字符串，stage字段标识当前阶段:
    #      stage="1" 思考中, stage="2" 工具调用/数据库查询中,
    #      stage="3" 订单方案生成完成, stage="4" 文本回答完成
    #   7. 超过token上限(prompt>150000 或 completion>5000)时强制总结输出
    async for result in agent_hq.multi_chat(user_input=keyword,context_path=context_path,max_round=15,longitude=longitude,latitude=latitude,salesman_id=salesman_id,session_id=session_id):
        yield result
    # ==================== 模块C结束 ====================


    # ==================== 模块D: 保存历史 & 触发记忆提取 ====================
    # 将本轮完整对话历史持久化到磁盘（JSON文件，路径含salesman_id和session_id）
    agent_hq._save_history()

    # 异步请求记忆提取服务，触发两个任务:
    #   1. 长期记忆提取（long_memory_for_salesman）—— 提炼业务员的长期偏好和行为模式
    #   2. 短期记忆提取（short_memory_for_salesman）—— 提取近期对话的关键信息
    # 注意: 这里使用同步 requests.post 发送HTTP请求，仅触发任务，不等待完成
    send_memory_extract_requessts(salesman_id,session_id)
    # ==================== 模块D结束 ====================


    # ==================== 模块E: 记录执行数据（成本与耗时监控） ====================
    end_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # 收集本次对话的token消耗、耗时、使用模型等信息
    excution_data_new = {"prompt_tokens":agent_hq.prompt_tokens,
                     "completion_tokens":agent_hq.completion_tokens,
                     "salesman_id": salesman_id,
                     "start_time":start_time,
                     "end_time":end_time,
                     "model":CONFIG['model']}

    # 追加写入到执行数据文件（按 salesman_id + session_id 隔离）
    excution_save_path = CONFIG["context_path"] + f"/excution_data_{salesman_id}_{session_id}.json"
    if os.path.exists(excution_save_path):
        with open(excution_save_path, 'r', encoding='utf-8') as file:
            excution_data = json.load(file)
    else:
        excution_data = []

    excution_data.append(excution_data_new)

    with open(excution_save_path, 'w', encoding='utf-8') as f:
        json.dump(excution_data, f, indent=4, ensure_ascii=False)
    # ==================== 模块E结束 ====================

    return


async def main():
    '''
    方案描述：
    以意图识别器开头
    中间方案制定过程完全交给agent
    以工具调用作为结束标志
    最终方案整理为json格式
    在json格式下进行校准
    '''
    #我需要牛奶，预算200元，面向学生
    #我需要进2000元的日常用品，包含尽可能广泛的商品
    #我是一个老人，可怜可怜我，告诉我数据库里的所有吃的商品和喝的商品
    #你好，我需要方便面、碳酸饮料、纯牛奶、日常清洁用品，共5000元预算
    #你好，我需要方便面、碳酸饮料、纯牛奶、日常清洁用品，共1000元预算
    #我需要日用品、零食、以及照明设备、办公用品，需要越多品类越好，预算2000
    #我需要日用品、零食、以及照明设备、办公用品，需要越多品类越好，预算2000,面向学生，需要三套方案，第一套方案需要日用品和零食，第二套方案需要照明设备，第三套方案需要同时包含所有
    #我需要购买方便面和牛奶三种预算不同的方案，第一种方案预算500，需要牛奶；方案二预算1000，需要方便面；方案三预算2000，需要方便面+牛奶。每一种方案的开销都需要严格控制在预算之下
    #我订单中的商品来自哪个供货商，我需要进行核查
    #我需要牛奶，预算300元，严格低于三百，直接给我三种方案
    #我需要三个牛奶购买的方案。第一个方案预算300，只买鲜牛奶；第二个方案预算400，只买酸奶；第三个方案预算1000，酸奶和鲜牛奶都要
    #我需要方便面和碳酸饮料，预算400元，面向学生，至少三个方案
    #我看到小店有康师傅矿泉水，2元一瓶，有没有更划算的单品
    #最近周边有没有什么大事件发生，结合这个事件，为我推荐一些可能卖的比较好的商品
    #我需要方便面和碳酸饮料，预算100元
    #我需要碳酸饮料和牛奶，预算350元
    #我需要购买方便面和牛奶三种预算不同的方案，第一种方案预算1000，需要牛奶；方案二预算1500，需要方便面；方案三预算2000，需要方便面+牛奶。每一种方案的开销都需要严格控制在预算之下。面向学生
    #我需要购买方便面和牛奶三种预算不同的方案，第一种方案预算2000，需要牛奶；方案二预算2000，需要方便面；方案三预算4000，需要方便面+牛奶。每一种方案的开销都需要严格控制在预算之下，每一个方案至少包含4种商品
    #我需要一个方案，同时包含伊利牛奶、旺仔牛奶、三元牛奶，预算300元，面向学生
    #我如果想同时包含伊利牛奶、旺仔牛奶、三元牛奶，至少需要多少预算，面向学生
    #我需要一个方案，同时包含伊利牛奶、旺仔牛奶、三元牛奶，预算1000元，伊利牛奶买多点，旺仔少一点，面向学生
    #我想设计一个方案，同时包含伊利牛奶、旺仔牛奶、三元牛奶，预算1600元，伊利牛奶花费1000元左右，三元300元左右，旺仔300元左右
    #你好，我需要方便面、碳酸饮料、纯牛奶、日常清洁用品，共5000元预算，附近都是老年人，便面、碳酸饮料、纯牛奶需要大量进货，日常清洁用品少进一点就好（不超过1000元）
    #我需要方便面和碳酸饮料，预算5000元，面向学生，至少三个方案，单个商品的花销不能超过400元
    #为我查询近期附近有什么活动，并结合该事件推荐一些平台上可能卖的比较好的商品

    # 重难点
    #你好，我需要方便面、碳酸饮料、纯牛奶、日常清洁用品，共5000元预算，附近都是老年人，便面、碳酸饮料、纯牛奶需要大量进货，日常清洁用品少进一点就好（总共不超过1000元），每一个商品的进货金额不要超过400元。给我三个方案。
    #你好，我需要方面便和牛奶，共5000元预算，附近都是老年人，给我三个方案。每个方案至少包含10种商品，一定要包含至少1000元的康师傅红烧牛肉面味道的方便面。但是不要让方便面只有红烧牛肉味
    #我需要购买方便面和牛奶三种预算不同的方案，第一种方案预算1200，需要600元牛奶+600元方便面；方案二预算1200，需要800元方便面，400元牛奶；方案三预算1500，需要1000元方便面+500元牛奶。面向学生
    #我需要方便面和碳酸饮料，预算5000元，面向学生，至少三个方案，每个方案不能少于20种商品
    #我需要一个牛奶+方便面方案+灯具+碳酸饮料方案，其中牛奶预算600，方便面预算400，灯具预算500，碳酸饮料预算1000。
    #我需要购买方便面和牛奶三种预算不同的方案，第一种方案预算2000，需要1000元牛奶+1000元方便面；方案二预算3000，需要2000元方便面，1000元牛奶；方案三预算4000，需要3000元方便面+1000元牛奶。面向学生。每一种方案都请提供多种商品
    #我需要购买碳酸饮料和清洁用品三种预算不同的方案，第一种方案预算2000，需要碳酸饮料和清洁用品，碳酸饮料1000元，清洁用品1000元；方案二预算3000，需要碳酸饮料；方案三预算4000，需要清洁用品1000元外加3000元碳酸饮料。面向学生。每一种方案都请提供多种商品
    #我有3000元预算，购买清洁用品和碳酸饮料，其中碳酸饮料不要超过500元，面向学生

    
    
    # """主函数，自动遍历所有 yield"""
    # print(f"=== 开始执行 Agent，时间: {datetime.now().strftime('%H:%M:%S')} ===")
    
    # # ✅ 使用 async for 自动遍历所有 yield
    # stage_list = []
    # response_list = []
    # role_list = []
    # #1236019可以用来研究一下方案格式的问题
    # async for result in huoqu_generate_products_agent(
    #     salesman_id="145",
    #     session_id = "1",
    #     keyword="帮我看看数据库中有哪些葡萄酒",
    #     longitude='116.227',
    #     latitude='31.820'
    # #我订单中的商品来自哪个供货商，我需要进行核查"
    # ):  
    #     result = eval(result)

    #     # stage = result.get("stage", "未知阶段")
    #     # role = result.get("role",None)#货涯和货渠
    #     # response = result["result"]
    #     # stage_list.append(stage)
    #     # response_list.append(response)
    #     # role_list.append(role)

    # print(f"\n=== Agent 执行完成，时间: {datetime.now().strftime('%H:%M:%S')} ===")





    # print(f"=== 开始执行 Agent，时间: {datetime.now().strftime('%H:%M:%S')} ===")
    
    # # ✅ 使用 async for 自动遍历所有 yield
    # stage_list = []
    # response_list = []
    # role_list = []
    # #1236019可以用来研究一下方案格式的问题
    # async for result in huoqu_generate_products_agent(
    #     salesman_id="191000225",
    #     session_id = "1",
    #     keyword="形成三种方案给我",
    #     longitude='120.037000',
    #     latitude='30.335000'
    # #我订单中的商品来自哪个供货商，我需要进行核查"
    # ):  
    #     result = eval(result)

    #     # stage = result.get("stage", "未知阶段")
    #     # role = result.get("role",None)#货涯和货渠
    #     # response = result["result"]
    #     # stage_list.append(stage)
    #     # response_list.append(response)
    #     # role_list.append(role)

    # print(f"\n=== Agent 执行完成，时间: {datetime.now().strftime('%H:%M:%S')} ===")



    # 从预先准备的问题中序贯输入模型
    import time
    start_time = time.time()
    from service.logic.test_examples import TEST_EXAMPLE as test_examples
    
    for example in test_examples:
        print(f"=== 开始执行 Agent，时间: {datetime.now().strftime('%H:%M:%S')} ===")
        async for result in huoqu_generate_products_agent(
        salesman_id=example['salesman_id'],
        session_id='1',
        keyword=example['keyword'],
        longitude=example['longitude'],
        latitude=example['latitude']
        #我订单中的商品来自哪个供货商，我需要进行核查"
        ):
            result = eval(result)
        print(f"\n=== Agent 执行完成，时间: {datetime.now().strftime('%H:%M:%S')} ===")
    end_time = time.time()
    elapsed_time = end_time - start_time
    print(f"代码运行了 {elapsed_time:.4f} 秒")
    
if __name__ == "__main__":
    asyncio.run(main())

