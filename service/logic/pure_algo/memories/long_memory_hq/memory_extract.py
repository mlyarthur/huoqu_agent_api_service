import os
import json
from service.logic.config.load_config import load_config
from typing import List, Dict, Any, Optional, Tuple
from openai import AsyncOpenAI
from service.logic.pure_algo.prompts import SystemPrompts
from utils.logger import logger
from datetime import datetime
import re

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

def validate_memory_json(data):
    """
    验证记忆JSON格式是否符合要求
    
    Args:
        data: 要验证的JSON数据（字典格式或JSON字符串）
    
    Returns:
        tuple: (是否验证通过, 原因说明)
    """
    try:
        # 如果输入是字符串，先尝试解析为字典
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except json.JSONDecodeError:
                return False, "输入不是有效的JSON格式"
        
        # 检查必需的主键
        required_keys = {"personal_memory", "position_memory", "end_index"}
        if not isinstance(data, dict):
            return False, "根元素必须是字典对象"
        
        missing_keys = required_keys - set(data.keys())
        if missing_keys:
            return False, f"缺少必需的键: {missing_keys}"
        
        # 检查end_index的类型
        if not isinstance(data["end_index"], bool):
            return False, "end_index必须是布尔值(true/false)"
        
        # 检查personal_memory的类型和内容
        if not isinstance(data["personal_memory"], list):
            return False, "personal_memory必须是列表"
        
        for i, memory in enumerate(data["personal_memory"]):
            if not isinstance(memory, str):
                return False, f"personal_memory第{i+1}个元素必须是字符串"
            if not memory.strip():
                return False, f"personal_memory第{i+1}个元素不能为空字符串"
        
        # 检查position_memory的类型和内容
        if not isinstance(data["position_memory"], list):
            return False, "position_memory必须是列表"
        
        for i, position in enumerate(data["position_memory"]):
            if not isinstance(position, dict):
                return False, f"position_memory第{i+1}个元素必须是字典"
            
            # 检查必需的位置记忆字段
            pos_required_keys = {"memory", "longitude", "latitude"}
            pos_missing_keys = pos_required_keys - set(position.keys())
            if pos_missing_keys:
                return False, f"position_memory第{i+1}个元素缺少键: {pos_missing_keys}"
            
            # 检查memory字段
            if not isinstance(position["memory"], str):
                return False, f"position_memory第{i+1}个元素的memory必须是字符串"
            if not position["memory"].strip():
                return False, f"position_memory第{i+1}个元素的memory不能为空"
            
            # 检查longitude字段（经度）
            if not isinstance(position["longitude"], str):
                return False, f"position_memory第{i+1}个元素的longitude必须是数字"
            
            # 检查latitude字段（纬度）
            if not isinstance(position["latitude"], str):
                return False, f"position_memory第{i+1}个元素的latitude必须是数字"
            
            pattern = r'^-?\d+\.\d{6}$'  # 定义匹配模式
    
            # 检查经度
            if not re.match(pattern, position['longitude']):
                return False, f"经度格式错误: {position['longitude']}，应为保留6位小数的格式（例如：120.036295）"
            
            # 检查纬度
            if not re.match(pattern, position['latitude']):
                return False, f"纬度格式错误: {position['latitude']}，应为保留6位小数的格式（例如：30.334034）"
                    
            # 检查坐标范围（经度：-180到180，纬度：-90到90）
            if not (-180 <= float(position['longitude']) <= 180):
                return False, f"position_memory第{i+1}个元素的longitude必须在-180到180之间"
            
            if not (-90 <= float(position['latitude']) <= 90):
                return False, f"position_memory第{i+1}个元素的latitude必须在-90到90之间"
        
        return True, "成功通过验证"
        
    except Exception as e:
        return False, f"验证过程中发生错误: {str(e)}"

async def memory_extract(salesman_id):
    #读取记忆
    #salesman_id = '191000225'
    
    context_path = CONFIG["context_path"].split("context_data.json")[0] + f"full_context_data_hq_{salesman_id}.json"
    if os.path.exists(context_path):
        with open(context_path, 'r', encoding='utf-8') as f:
            context = json.load(f)
    
        messages = [item for item in context if item['position'] in ['query','response']]
        for i in range(len(messages)):
            if messages[i]['role'] == 'assistant' and 'function' in messages[i]['content']:
                messages[i]['content'] = '此处为agent的回答，由于其对提取记忆没有帮助，所以不予展示。'
            if messages[i]['role'] == 'user':
                if messages[i]['longitude'] is not None and messages[i]['latitude'] is not None:
                    messages[i]['content'] = f'当前位置：(longitude:{messages[i]["longitude"]}, latitude:{messages[i]["latitude"]})\n' + messages[i]['content']

        user_indice = [i for i in range(len(messages)) if messages[i]['role'] == 'user']
        if len(user_indice) >= CONFIG['k_for_long_memory_extract'] and len(user_indice) % CONFIG['k_for_long_memory_extract'] == 0:
            messages = messages[user_indice[-CONFIG['k_for_long_memory_extract']]:]
            
            logger.info('触发长期记忆的提取')

            #提取长期记忆
            memory_extract_loop_prompt = '''你是一个长期记忆提取助手，你看到的历史对话为零售商品推销业务员和商城平台的智能助手之间的对话，现在你需要从历史对话中提取两类记忆：地理位置相关记忆和业务员个人相关记忆。
            地理位置相关记忆为与具体的经纬度坐标直接相关的历史记忆，其内容包括：
            （1）具体地理位置下的主要购物人群，如老年人、学生等
            （2）周边环境信息，如周边为商圈、养老院、学校等场所。
            但是个人画像类的记忆不用过于详细，不要冗余！

            业务员个人相关记忆为直接和该业务员个人画像相关的信息，主要包括：
            （1）业务员的主要业务范围
            （2）业务员专注的产品

            现在需要你对历史信息进行总结，并获取以上记忆，记忆的记录格式为json格式，其中包含"personal_memory"、"position_memory"以及"end_index"三个key，"personal_memory对应的value为业务员个人画像相关的记忆列表；position_memory"对应的value为和具体的地理位置相关的记忆的列表，列表中每一个元素唯一个字典，字典中包含"memory"（记忆内容）,"longitude"（纬度，字符串，字符串必须保留六位小数）,"latitude"（经度，字符串，字符串必须保留六位小数），格式如下，你需要严格按照此格式进行记录：
            {"personal_memory":[个人画像相关的记忆（字符串）的列表],"position_memory":[{"memory":记忆内容,"longitude":纬度,"latitude":经度},剩下的地理位置相关的记忆（字典）...],"end_index":false}

            如果你认为目前总结的记忆已经足够全面了，请输出：
            {"personal_memory":[个人画像相关的记忆（字符串）的列表],"position_memory":[{"memory":记忆内容,"longitude":纬度,"latitude":经度},剩下的地理位置相关的记忆（字典）...],"end_index":true}

            以下为一个输出的例子：
            {
            "personal_memory": [
                "业务员主要销售牛奶相关产品",
                "业务员喜欢每次让智能体提供多个方案"
            ],
            "position_memory": [
                {
                "memory": "该地理位置下的主要购物人群包括学生和老人群体",
                "longitude": "121.585815",
                "latitude": "31.204265"
                },
                {
                "memory": "该地理位置附近为工地",
                "longitude": "121.509125",
                "latitude": "30.889543"
                }
            ],
            "end_index": true
            }
            
            回答时的注意事项：
            注意！每一次输出的json文件会覆盖上一次的json文件，如果你认为有需要进行补充的地方，请不要遗漏记忆，在输出已经总结了的记忆基础上，去做记忆的删改或者增加。如果你认为本轮总结已经十分充足了，请将json文件的"end_index"设置为true
            如果无法找到有效的个人记忆，"personal_memory"为空即可
            如果无法找到有效的地理位置信息的记忆，"position_memory"为空即可
            经纬度必须细化到小数点后六位！
            每一个用户的提问前都会附带其所属的地理位置，但是不代表只能提取地理位置信息，当同时存在可提取的地理位置记忆和个人记忆时，请同时提取，不要只提取一种。
            你需要准确识别属于业务员和agent的文本，不要把业务员的话当场agent说的，也不要把agent的话当场业务员说的。
            除非用户明确说某个地理位置下的用户主要为某种人群，某则不要推断说某个地理位置下的购物人群主要是某种人群。
            注意，你所归纳的地理位置相关的记忆必须严格和产生对话的地理位置挂钩，不能擅自将某个地理位置的记忆归纳到相近的地区。

            回答的风格：
            你需要保持中立，如实反馈信息，不得增加任何个人理解。

            回答格式要求：你的回答除了json文件外，不允许输出任何多余的文本或者符号！
            '''

            memory = {"personal_memory":[],"position_memory":[],"end_index":False}
            memory_already_extracted = '''{"personal_memory":[],"position_memory":[],"end_index":false}'''
            for i in range(CONFIG['n_loop_for_long_memory_extract']):
                try:
                    adjusted_memory_extract_loop_prompt = memory_extract_loop_prompt + '\n目前已经提取的记忆如下：' + memory_already_extracted
                    messages_prompted = messages.copy()
                    messages_prompted.append({'role':'system','content':adjusted_memory_extract_loop_prompt})
                    memory = await _call_openai_api(messages_prompted)
                    logger.info(memory)
                    memory = json.loads(memory)
                    assert validate_memory_json(memory)[0]
                    if memory['end_index']:
                        if len(memory["personal_memory"]) > 0:
                            #先整理成约定的格式
                            date_time_now = datetime.now()
                            new_personal_memories = [{"salesman_id":salesman_id,
                                                    "shop_id":None,
                                                    "update_time":date_time_now.strftime("%Y-%m-%d %H:%M:%S"),
                                                    "record_time":date_time_now.strftime("%Y-%m-%d %H:%M:%S"),
                                                    "memory_id":salesman_id + "_"+date_time_now.strftime("%Y%m%d%H%M%S") + "_" + str(i),
                                                    "content":memory["personal_memory"][i]} for i in range(len(memory["personal_memory"]))]

                            personal_memory_path = CONFIG['personal_memory_path'] + 'personal_memory_' + salesman_id + '.json'
                            if os.path.exists(personal_memory_path):
                                with open(personal_memory_path, 'r', encoding='utf-8') as f:
                                    personal_memories = json.load(f)
                            else:
                                personal_memories  = []
                            
                            personal_memories += new_personal_memories
                            with open(personal_memory_path, 'w', encoding='utf-8') as f:
                                json.dump(personal_memories, f, ensure_ascii=False, indent=2)

                        else:
                            logger.info('无个人记忆被提取出')

                        if len(memory["position_memory"]) > 0:
                            #先整理成约定的格式
                            date_time_now = datetime.now()
                            new_position_memories = [{"salesman_id":salesman_id,
                                                    "shop_id":None,
                                                    "update_time":date_time_now.strftime("%Y-%m-%d %H:%M:%S"),
                                                    "record_time":date_time_now.strftime("%Y-%m-%d %H:%M:%S"),
                                                    "memory_id":salesman_id + "_"+date_time_now.strftime("%Y%m%d%H%M%S") + "_" + str(i),
                                                    "longitude":memory["position_memory"][i]["longitude"],
                                                    "latitude":memory["position_memory"][i]["latitude"],
                                                    "content":memory["position_memory"][i]["memory"]} for i in range(len(memory["position_memory"]))]
                            position_memory_path = CONFIG['positional_memory_path'] + 'positional_memory.json'
                            if os.path.exists(position_memory_path):
                                with open(position_memory_path, 'r', encoding='utf-8') as f:
                                    position_memories = json.load(f)
                            else:
                                position_memories  = []
                            
                            position_memories += new_position_memories
                            with open(position_memory_path, 'w', encoding='utf-8') as f:
                                json.dump(position_memories, f, ensure_ascii=False, indent=2)
                        else:
                            logger.info('无地理位置记忆被提取出')

                        break
                    
                except Exception as e:
                    logger.warning(f"记忆提取时出错:{e}")

import asyncio
asyncio.run(memory_extract('191000225'))














