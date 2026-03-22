import os
import json
from service.logic.config.load_config import load_config
from typing import List, Dict, Any, Optional, Tuple
from openai import AsyncOpenAI
from utils.logger import logger
from datetime import datetime
import re
import copy
import portalocker
from service.logic.pure_algo.memories.long_memory_hq.embeding_model import TextEmbedder
import numpy as np
from service.logic.pure_algo.utils.safe_deal_json import safe_read_json
import time
import asyncio
CONFIG = load_config()

#embedder = TextEmbedder(model_path=CONFIG["embeding_model_path"])

_positional_memory_lock = None

def _get_positional_memory_lock():
    global _positional_memory_lock
    if _positional_memory_lock is None:
        _positional_memory_lock = asyncio.Lock()
    return _positional_memory_lock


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
            api_key=CONFIG['api_key_for_subagent'],
            base_url=CONFIG['base_url_for_subagent']
        )
        if "qwen" in CONFIG["model_for_memory_system"]:
            response = await asyncio.wait_for(
                client.chat.completions.create(
                    model=CONFIG["model_for_memory_system"],
                    messages=messages,
                    max_tokens=8000,
                    extra_body={"enable_thinking":False}
                ),
                timeout=120.0  # 超时时间，单位是秒（浮点数）
                )
        else:
            response = await asyncio.wait_for(
                client.chat.completions.create(
                    model=CONFIG["model_for_memory_system"],
                    messages=messages,
                    max_tokens=8192
                ),
                timeout=120.0  # 超时时间，单位是秒（浮点数）
            )
        return response.choices[0].message.content
    except Exception as e:
        return f"API调用错误: {str(e)}"
 
def batch_cosine_similarity(new_memories, old_memories):
    """
    批量计算新旧记忆之间的余弦相似度
    
    参数:
        new_memories: 新记忆嵌入向量 (n维向量或n×d矩阵)
        old_memories: 旧记忆嵌入向量 (m×d矩阵)
    
    返回:
        相似度矩阵或单个相似度值
    """
    # 确保输入为numpy数组
    new_memories = np.asarray(new_memories)
    old_memories = np.asarray(old_memories)
    
    # 如果新记忆是单个向量，扩展为二维
    if new_memories.ndim == 1:
        new_memories = new_memories.reshape(1, -1)
    
    # 计算点积
    dot_products = np.dot(new_memories, old_memories.T)
    
    # 计算范数
    norms_new = np.linalg.norm(new_memories, axis=1, keepdims=True)
    norms_old = np.linalg.norm(old_memories, axis=1, keepdims=True)
    
    # 计算余弦相似度
    similarities = dot_products / (norms_new * norms_old.T)
    
    # 处理可能的除零情况
    similarities = np.nan_to_num(similarities, nan=0.0, posinf=0.0, neginf=0.0)
    
    return similarities


def validate_memory_format(memory_dict):
    """
    验证记忆字典的格式是否符合要求。

    Args:
        memory_dict (dict): 待验证的记忆字典。

    Returns:
        tuple: (bool, str) 验证结果和消息。
    """
    errors = []  # 用于收集所有错误信息

    # 1. 检查根级别必需的键
    required_keys = {
        "personal_memory_not_related_to_position",
        "personal_memory_related_to_position",
        "positional_memory",
        "end_index"
    }
    actual_keys = set(memory_dict.keys())
    missing_keys = required_keys - actual_keys
    extra_keys = actual_keys - required_keys

    if missing_keys:
        errors.append(f"根级别缺少必需的键: {missing_keys}。")
    # if extra_keys:
    #     errors.append(f"根级别存在多余的键: {extra_keys}。")

    # 如果连基本结构都不对，提前返回主要错误
    if missing_keys:
        return False, f"未通过检验的原因: {errors[0]}"

    # 2. 验证 end_index 类型
    end_index = memory_dict["end_index"]
    if not isinstance(end_index, bool):
        errors.append(f"'end_index' 应为 bool 类型，当前是 {type(end_index).__name__}。")

    # 3. 验证三个记忆列表的基本结构
    personal_unrelated = memory_dict["personal_memory_not_related_to_position"]
    personal_related = memory_dict["personal_memory_related_to_position"]
    positional = memory_dict["positional_memory"]

    if not isinstance(personal_unrelated, list):
        errors.append("'personal_memory_not_related_to_position' 应为列表类型。")
    if not isinstance(personal_related, list):
        errors.append("'personal_memory_related_to_position' 应为列表类型。")
    if not isinstance(positional, list):
        errors.append("'positional_memory' 应为列表类型。")

    # 辅助函数：验证 source_id 字段
    def validate_source_id(source_id, context):
        if not isinstance(source_id, list):
            errors.append(f"{context} 的 'source_id' 应为列表类型。")
            return
        for i, item in enumerate(source_id):
            if not isinstance(item, int):
                errors.append(f"{context} 的 'source_id' 索引 {i} 的元素应为整数类型。")

    # 辅助函数：验证经纬度格式
    def validate_coordinate(coord, coord_name, context):
        if not isinstance(coord, str):
            errors.append(f"{context} 的 '{coord_name}' 应为字符串类型。")
            return
        # 检查是否为数字格式（允许负号、数字和小数点）
        if not re.match(r'^-?\d+\.\d+$', coord):
            errors.append(f"{context} 的 '{coord_name}' 格式不正确，应为数字字符串（例如 '121.5858'）。")
        else:
            # 检查小数部分位数
            decimal_part = coord.split('.')[1]
            if len(decimal_part) < 4:
                errors.append(f"{context} 的 '{coord_name}' 应至少保留4位小数，当前为 '{coord}'。")

    # 4. 验证 personal_memory_not_related_to_position 列表中的每个元素
    if isinstance(personal_unrelated, list):
        for i, item in enumerate(personal_unrelated):
            context = f"'personal_memory_not_related_to_position' 列表索引 {i} 的元素"
            if not isinstance(item, dict):
                errors.append(f"{context} 应为字典类型。")
                continue  # 如果不是字典，跳过这个元素的其他检查

            # 检查必需的键
            item_required_keys = {"memory", "source_id"}
            item_actual_keys = set(item.keys())
            item_missing_keys = item_required_keys - item_actual_keys
            item_extra_keys = item_actual_keys - item_required_keys

            if item_missing_keys:
                errors.append(f"{context} 缺少必需的键: {item_missing_keys}。")
            # if item_extra_keys:
            #     errors.append(f"{context} 存在多余的键: {item_extra_keys}。")

            # 验证 memory 字段
            if "memory" in item:
                if not isinstance(item["memory"], str):
                    errors.append(f"{context} 的 'memory' 应为字符串类型。")

            # 验证 source_id 字段
            if "source_id" in item:
                validate_source_id(item["source_id"], context)

    # 5. 验证 personal_memory_related_to_position 列表中的每个元素
    if isinstance(personal_related, list):
        for i, item in enumerate(personal_related):
            context = f"'personal_memory_related_to_position' 列表索引 {i} 的元素"
            if not isinstance(item, dict):
                errors.append(f"{context} 应为字典类型。")
                continue

            # 检查必需的键
            item_required_keys = {"memory", "longitude", "latitude", "source_id"}
            item_actual_keys = set(item.keys())
            item_missing_keys = item_required_keys - item_actual_keys
            item_extra_keys = item_actual_keys - item_required_keys

            if item_missing_keys:
                errors.append(f"{context} 缺少必需的键: {item_missing_keys}。")
            # if item_extra_keys:
            #     errors.append(f"{context} 存在多余的键: {item_extra_keys}。")

            # 验证 memory 字段
            if "memory" in item:
                if not isinstance(item["memory"], str):
                    errors.append(f"{context} 的 'memory' 应为字符串类型。")

            # 验证 environment_information 字段 (允许为 None 或 str)
            if "environment_information" in item:
                env_info = item["environment_information"]
                if env_info is not None and not isinstance(env_info, str):
                    errors.append(f"{context} 的 'environment_information' 应为字符串类型或 null 。")
            if "environment_information" not in item:
                personal_related[i]["environment_information"] = None

            # 验证经纬度字段
            if "longitude" in item:
                validate_coordinate(item["longitude"], "longitude", context)
            if "latitude" in item:
                validate_coordinate(item["latitude"], "latitude", context)

            # 验证 source_id 字段
            if "source_id" in item:
                validate_source_id(item["source_id"], context)

    # 6. 验证 positional_memory 列表中的每个元素
    if isinstance(positional, list):
        for i, item in enumerate(positional):
            context = f"'positional_memory' 列表索引 {i} 的元素"
            if not isinstance(item, dict):
                errors.append(f"{context} 应为字典类型。")
                continue

            # 检查必需的键
            item_required_keys = {"memory", "longitude", "latitude", "source_id"}
            item_actual_keys = set(item.keys())
            item_missing_keys = item_required_keys - item_actual_keys
            item_extra_keys = item_actual_keys - item_required_keys

            if item_missing_keys:
                errors.append(f"{context} 缺少必需的键: {item_missing_keys}。")
            # if item_extra_keys:
            #     errors.append(f"{context} 存在多余的键: {item_extra_keys}。")

            # 验证 shoppers 字段
            if "memory" in item:
                if not isinstance(item["memory"], str):
                    errors.append(f"{context} 的 'memory' 应为字符串类型。")

            if "environment_information" in item:
                env_info = item["environment_information"]
                if env_info is not None and not isinstance(env_info, str):
                    errors.append(f"{context} 的 'environment_information' 应为字符串类型或 null 。")
            if "environment_information" not in item:
                positional[i]["environment_information"] = None

            # 验证经纬度字段
            if "longitude" in item:
                validate_coordinate(item["longitude"], "longitude", context)
            if "latitude" in item:
                validate_coordinate(item["latitude"], "latitude", context)

            # 验证 source_id 字段
            if "source_id" in item:
                validate_source_id(item["source_id"], context)

    # 7. 最终判断
    if errors:
        error_message = "未通过检验的原因: " + " ".join(errors)
        return False, error_message
    else:
        return True, "通过格式检验"

# 将message转换为纯文本
def format_messages_to_text(messages):
    """
    将消息列表转换为特定格式的文本
    
    Args:
        messages: 包含对话消息的列表，每个消息为字典格式
        
    Returns:
        str: 格式化后的文本内容
    """
    formatted_lines = []
    
    for message in messages:
        role = message.get('role', '')
        content = message.get('content', '')
        
        if role == 'user':
            # 提取用户信息
            longitude = message.get('longitude', 'N/A')
            latitude = message.get('latitude', 'N/A')
            chat_id = message.get('chat_id', 'N/A')
            
            # 格式化用户行
            user_line = f"user（地理位置 [longitude: {longitude}; latitude: {latitude}]，对话id：{chat_id}）: {content}"
            formatted_lines.append(user_line)
            
        elif role == 'assistant':
            # 格式化助手行
            assistant_line = f"assistant: {content}"
            formatted_lines.append(assistant_line)
    
    # 使用join方法将列表转换为文本[1,2](@ref)
    return '\n'.join(formatted_lines)



async def long_memory_extract(salesman_id,session_id,embedder):
    #读取记忆
    #salesman_id = '191000225'
    
    context_path = CONFIG["context_path"] + f"/full_context_data_hq_{salesman_id}_{session_id}.json"
    if os.path.exists(context_path):
        # 读取JSON文件时添加进程锁
        with open(context_path, 'r', encoding='utf-8') as f:
            # 获取共享锁（读锁），允许其他进程同时读取但阻止写入[1,2](@ref)
            portalocker.lock(f, portalocker.LOCK_SH)
            try:
                context = json.load(f)
            finally:
                portalocker.unlock(f)  # 读取完成后立即释放锁[1](@ref
        messages = [item for item in context if item['position'] in ['query','response']]

        # 无意义内容掩盖
        for i in range(len(messages)):
            if messages[i]['role'] == 'assistant' and 'function' in messages[i]['content']:
                messages[i]['content'] = '此处为agent的回答，由于其对提取记忆没有帮助，所以不予展示。'

        

        user_indice = [i for i in range(len(messages)) if messages[i]['role'] == 'user']
        if len(user_indice) >= CONFIG['k_for_long_memory_extract'] and len(user_indice) % CONFIG['k_for_long_memory_extract'] == 0:
        #if len(user_indice) > 0:
            messages = messages[user_indice[-CONFIG['k_for_long_memory_extract']]:]
            
            logger.info('触发长期记忆的提取')

            #提取长期记忆
            memory_extract_loop_prompt = '''你是一个长期记忆提取助手，你看到的历史对话为用户和商城平台的智能助手之间的对话，现在你需要从历史对话中提取三类记忆：用户个人偏好记忆（与地理位置无关），用户个人和地理位置有关的偏好记忆（与地理位置密切相关），地理位置相关的记忆（和用户个人无关）。
            用户个人偏好记忆为直接和该用户个人画像相关的信息，主要包括：
            （1）用户的主要业务范围
            （2）用户专注的产品
            （3）用户的日常习惯

            用户个人和地理位置有关的偏好记忆，为用户在某个地理位置下的行为习惯，其内容包括：
            （1）用户在此位置周边更加关心的商品方案
            （2）用户在此位置周边重复出现的行为习惯
            
            地理位置相关的记忆为和地理位置紧密相关的记忆，其内容包括：
            （1）地理位置周边的主要消费人群
            （2）地理位置周边受欢迎的商品
            （3）地理位置周边的画像（如，周边主要是工厂、周边主要是学校）

            记忆总结时的格式要求：
            现在需要你对历史信息进行总结，并获取以上记忆，记忆的记录格式为json格式，其中包含"personal_memory_not_related_to_position"、"personal_memory_related_to_position"、"positional_memory"以及"end_index"四个key。
            （1）"personal_memory_not_related_to_position"对应的value为用户个人画像相关的记忆列表；列表中每一个元素为一个字典，字典中"memory"为用户的个人偏好的记忆内容（str格式）；"source_id"为该记忆所来源的对话的id编号的列表（List(int)格式）。当对话中无法提取出"personal_memory_related_to_position"记忆时，将其直接设置为空列表即可。
            （2）"personal_memory_related_to_position"对应的value为用户个人和地理位置紧密相关的记忆的列表：列表中的每一个元素为一个字典，字典中"memory"为某个地理位置下记忆的具体内容（str格式）；"environment_information"为从对话中总结出的该地理位置周边的特点（如周边为学校、周边为工地），如果对话中没有此类信息，则"environment_information"为null即可；"longitude"和"latitude"分别为该地理位置的经纬度（至少保留三位小数，遇到整值请补0）；"source_id"为该记忆所来源的对话的id编号的列表（List(int)格式）。当对话中无法提取出"personal_memory_related_to_position"记忆时，将其直接设置为空列表即可。
            （3）"positional_memory"为和用户个人无关，但是和地理位置紧密相关的记忆的列表。列表中每个元素为一个字典，字典中"memory"为该地理位置下的画像信息，比如主要购物人群以及他们所需要或者欢迎的商品信息（str格式）；"longitude"和"latitude"分别为该地理位置的经纬度（至少保留三位小数，遇到整值请补0）；"source_id"为该记忆所来源的对话的id编号的列表（List(int)格式）。
            （4）"end_index"为终止标志（bool型，true或者false二选其一）。
            
            如果你认为目前总结的记忆已经足够全面了，请输出：
            {"personal_memory_related_to_position":[...],"personal_memory_related_to_position":[...],"positional_memory":[...],"end_index":true}

            以下为一个输出的例子：
            {
            "personal_memory_not_related_to_position": [
                {"memory":"在寻求商品订单方案时，用户喜欢更具多样性的商品方案",
                "source_id":[该记忆所来源的对话id的列表]},
                {"memory":"用户喜欢每次让智能体提供至少3个方案",
                "source_id":[该记忆所来源的对话id的列表]},
            ],
            "personal_memory_related_to_position": [
                {
                "memory": "用户在此位置周边更加关心牛奶类的商品方案",
                "environment_information":"此地理位置周边主要是学校和居民区",
                "longitude": "121.585815",
                "latitude": "31.204265",
                "source_id":[该记忆所来源的对话id的列表]}
                },
                {
                "memory": "用户在此位置周边更加关心适合老人的商品",
                "environment_information":"此地理位置周边主要是老居民区",
                "longitude": "121.585821",
                "latitude": "31.204261",
                "source_id":[该记忆所来源的对话id的列表]}
                }
            ],
            "positional_memory": [
                {
                "memory": "该地理位置下的主要购物人群为学生，此人群需要碳酸饮料和方便面商品",
                "environment_information":null,
                "longitude": "121.585815",
                "latitude": "31.204265",
                "source_id":[该记忆所来源的对话id的列表]}
                },
                {
                "memory":"该地理位置下的主要购物人群为工人，此类消费者更加关心商品的性价比，且更加需要矿泉水和日常清洁用品",
                "environment_information":"此地理位置周边主要是经济开发区",
                "longitude": "121.585817",
                "latitude": "31.204264",
                "source_id":[该记忆所来源的对话id的列表]}
                }
            ],
            "end_index": true
            }
            
            回答时的注意事项：
            注意！每一次输出的json文件会覆盖上一次的json文件，如果你认为有需要进行补充的地方，请不要遗漏记忆，在输出已经总结了的记忆基础上，去做记忆的删改或者增加。如果你认为本轮总结已经十分充足了，请将json文件的"end_index"设置为true
            如果无法找到有效的"personal_memory_not_related_to_position"记忆，将其设置为空即可
            如果无法找到有效的"personal_memory_related_to_position"，将其设置为空即可
            如果无法找到有效的"positional_memory"，将其设置为空即可
            经纬度必须至少细化到小数点后四位！
            每一个用户的提问前都会附带其所属的地理位置，但是不代表只能提取地理位置信息，当同时存在可提取的地理位置记忆和个人记忆时，请同时提取，不要只提取一种。
            你需要准确识别属于用户和agent的文本，不要把用户的话当场agent说的，也不要把agent的话当场用户说的。
            除非用户明确说某个地理位置下的用户主要为某种人群，某则不要推断说某个地理位置下的购物人群主要是某种人群。
            注意，你所归纳的地理位置相关的记忆必须严格和产生对话的地理位置挂钩，不能擅自将某个地理位置的记忆归纳到相近的地区。
            在构建"positional_memory"的"memory"时，不要使用过于肯定或者命令的语气，比如：“如果主要购物人群为学生，则推荐可乐”，此即为一个反例，这会导致记忆有时偏颇，因为也有学生并不喜欢可乐，此处的记忆应该是提供一种参考，应该表达为"该地理位置下的主要购物人群为学生，可乐比较受学生的欢迎。"或者"该地理位置下的主要购物人群为学生，此人群常需..."

            非常注意：
            不要忘记"positional_memory"和"personal_memory_related_to_position"记忆中每个字典中都要有"environment_information"键值对（在无法提取附近地理位置信息时，其值需要为null，不能写"暂无环境特征描述"）。

            回答的风格：
            你需要保持中立，如实反馈信息，不得增加任何个人理解。

            原则：
            尽可能一次提取成功，能一次提取完成就不要提取两次。尽可能一次就实现"end_index"为true。

            回答格式要求：你的回答除了json文件外，不允许输出任何多余的文本或者符号！
            '''

            memory = {"personal_memory_not_related_to_position":[],
                      "personal_memory_related_to_position":[],
                      "positional_memory":[],
                      "end_index":False}
            memory_already_extracted = '''{"personal_memory_not_related_to_position":[],
                      "personal_memory_related_to_position":[],
                      "positional_memory":[],
                      "end_index":False}'''
            last_error = "还未开始记忆检索，未见错误，请开始提取记忆"
            for i in range(CONFIG['n_loop_for_long_memory_extract']):
                try:
                    adjusted_memory_extract_loop_prompt = memory_extract_loop_prompt + '\n目前已经提取的记忆如下：' + memory_already_extracted + f"\n老记忆存在的问题为：{last_error}"
                    messages_prompted = ([{'role':'system','content':adjusted_memory_extract_loop_prompt},
                                          {'role':'user','content':format_messages_to_text(messages)}])
                    memory = await _call_openai_api(messages_prompted)
                   
                    memory_already_extracted = copy.deepcopy(memory)
                    #import pdb;pdb.set_trace()
                    logger.info(memory)
                    memory = json.loads(memory)
                    is_valid,reason = validate_memory_format(memory)

                    if not is_valid:
                        last_error = reason
                        logger.warning(last_error)
                    if is_valid:
                        if memory['end_index'] or i == CONFIG['n_loop_for_long_memory_extract']-1:
                            await extract_personal_memory_not_related_to_position(memory,salesman_id,session_id,embedder)

                            await extract_personal_memory_related_to_position(memory,salesman_id,session_id,embedder)

                            await extract_positional_memory(memory,salesman_id,session_id,embedder)
                            

                            break
                    
                except Exception as e:
                    logger.warning(f"记忆提取时出错:{e}")

# import asyncio
# asyncio.run(long_memory_extract('191000225','1'))


async def extract_personal_memory_not_related_to_position(memory,salesman_id,session_id,embedder):
    if len(memory["personal_memory_not_related_to_position"]) > 0:
        #循环整理记忆，决定记忆的去留
        personal_memory_path = CONFIG['personal_memory_path'] + 'personal_memory_not_related_to_position' + "_" + salesman_id + '.json'
        
        if os.path.exists(personal_memory_path):
            with open(personal_memory_path, 'r', encoding='utf-8') as f:
                personal_memories = json.load(f)
        else:
            personal_memories  = []

        if len(personal_memories) == 0:
            embeding_new_memory_np = await embedder.async_embed_text([item["memory"] for item in memory["personal_memory_not_related_to_position"]])
            embeding_new_memory_list = embeding_new_memory_np.tolist()
            #先整理成约定的格式
            date_time_now = datetime.now()
            new_personal_memories = [{"salesman_id":salesman_id,
                                    "shop_id":None,
                                    "update_time":date_time_now.strftime("%Y-%m-%d %H:%M:%S"),
                                    "record_time":date_time_now.strftime("%Y-%m-%d %H:%M:%S"),
                                    "memory_id":salesman_id + "_"+date_time_now.strftime("%Y%m%d%H%M%S%f") + "_" + str(i),
                                    "content":memory["personal_memory_not_related_to_position"][i]["memory"],
                                    "embeding":embeding_new_memory_list[i]} for i in range(len(memory["personal_memory_not_related_to_position"]))]


            with open(personal_memory_path, 'w', encoding='utf-8') as f:
                json.dump(new_personal_memories, f, ensure_ascii=False, indent=2)
        
        else:#进行多轮的记忆对比和替换
            embeding_new_memory_np = await embedder.async_embed_text([item["memory"] for item in memory["personal_memory_not_related_to_position"]])
            embeding_old_memory_np = np.asarray([item["embeding"] for item in personal_memories])
            sim_matrix = batch_cosine_similarity(embeding_new_memory_np,embeding_old_memory_np)


            for i in range(len(embeding_new_memory_np)):
                date_time_now = datetime.now()
                sim_matrix = batch_cosine_similarity(embeding_new_memory_np,embeding_old_memory_np)
                topk = min(5,len(embeding_old_memory_np))
                top_sim_memories_id = np.argsort(sim_matrix[i])[-topk:][::-1].tolist()
                top_sim_memories = [personal_memories[i]["content"] for i in top_sim_memories_id]
                old_memories_string = ""
                for id, mem in enumerate(top_sim_memories):
                    old_memories_string += f"id：{int(top_sim_memories_id[id])}\n{mem}\n\n"
                user_prompt = f'''以下为老记忆及其对应的id：\n{old_memories_string}\n\n以下为新记忆:\n{memory["personal_memory_not_related_to_position"][i]["memory"]}'''
                
                #对每一条新的记忆检索相似度最高的5个老记忆
                #调用llm，让其决定是用新记忆更换老记忆
                system_prompt = '''你是一个记忆整理助手，你将看到新记忆和这条新记忆有潜在联系的老记忆，你有三种操作手段：
（1）用新记忆替换老记忆
你可以将指定的老记忆替换为新记忆，你若如此做，输出格式需要严格遵守如下格式：
<replace><old_memory_id>老记忆的id(int格式)<old_memory_id>
例如：<replace><old_memory_id>1024<old_memory_id>
（2）重写老记忆
你可以将指定id的老记忆进行重写，输出的老记忆的列表的长度需要等于输入的老记忆id列表的长度，输出格式需要严格遵守如下格式：
<rewrite><old_memories_id>老记忆的id列表(List(int)格式)<old_memories_id><new_memories>重写后的记忆的内容的列表（List(str)格式）<new_memories>
例如：<rewrite><old_memories_id>[1024, 2048]<old_memories_id><new_memories>["用户喜欢在周末早晨喝美式咖啡", "用户通常使用便携式咖啡机"]<new_memories>
（3）删除不合适的老记忆
你可以删除指定id的老记忆，输出格式需要严格遵守如下格式：
<delete><old_memories_id>老记忆的id列表(List(int)格式)<old_memories_id>
例如：<delete><old_memories_id>[3072, 4096]<old_memories_id>
（4）新增新记忆
你可以将本条新记忆直接加入到记忆列表中，输出格式需要严格遵守如下格式：
<add>
例如：<add>
非常注意，你需要严格按照以上规定的格式运行！不能加入任何额外的字符或修改任何格式！

                '''

                messages = [{"role":"system","content":system_prompt},
                            {"role":"user","content":user_prompt}]
                
                max_try = 3
                for n_try in range(max_try):
                    try:
                        response = await _call_openai_api(messages)
                    except:
                        logger.warning("个人记忆整理阶段网络出错，api返回结果异常，准备重试")
                        time.sleep(2)

                        continue
                    try:
                        if "<rewrite>" in response:
                            pattern = re.compile(r'<old_memories_id>(.*?)<old_memory_id>')
                            match = pattern.search(response)
                            if match:
                                old_memories_ids = eval(match.group(1))
                                assert isinstance(old_memories_ids, list)
                                assert all(isinstance(item, int) for item in old_memories_ids)


                                pattern = re.compile(r'<new_memories>(.*?)<new_memories>')
                                match = pattern.search(response)
                                rewrite_memories = eval(match.group(1))
                                assert isinstance(rewrite_memories, list)
                                assert all(isinstance(item, str) for item in rewrite_memories)

                                assert len(old_memories_ids) == len(rewrite_memories)
                                assert all(item in top_sim_memories_id for item in old_memories_ids)

                                for id in range(len(old_memories_ids)):
                                    personal_memories[old_memories_ids[id]]['content'] = rewrite_memories[id]
                                    personal_memories[old_memories_ids[id]]['update_time'] = date_time_now.strftime("%Y-%m-%d %H:%M:%S")
                                
                                # 对更新后的老记忆重新计算embeding
                                embeding_old_memory_np = await embedder.async_embed_text([item["content"] for item in personal_memories])
                                logger.info(f'成功重写记忆ID: {old_memories_ids}')
                                break

                    except:
                        logger.warning(f'进行记忆重写时出错，放弃对该记忆进行调整，错误的格式为：\n{response}') 
                        continue

                    try:
                        if "<replace>" in response:
                            # 提取要替换的老记忆ID
                            pattern = re.compile(r'<old_memory_id>(.*?)<old_memory_id>')
                            match = pattern.search(response)
                            if match:
                                old_memory_id = int(match.group(1))
                                
                                # 验证ID有效性
                                assert 0 <= old_memory_id < len(personal_memories)
                                assert old_memory_id in top_sim_memories_id
                                
                                # 执行替换操作
                                personal_memories[old_memory_id]['content'] = memory["personal_memory_not_related_to_position"][i]["memory"]
                                personal_memories[old_memory_id]['update_time'] = date_time_now.strftime("%Y-%m-%d %H:%M:%S")
                                
                                # 重新计算嵌入向量
                                embeding_old_memory_np = await embedder.async_embed_text([item["content"] for item in personal_memories])

                                logger.info(f'成功替换记忆ID: {old_memory_id}')
                                break

                    except:
                        logger.warning(f'进行记忆替换时出错，错误的格式为：\n{response}') 
                        continue

                    try:
                        if "<delect>" in response:
                            # 提取要删除的老记忆ID列表
                            pattern = re.compile(r'<old_memories_id>(.*?)<old_memory_id>')
                            match = pattern.search(response)
                            if match:
                                old_memories_ids = eval(match.group(1))
                                
                                # 验证ID列表的有效性
                                assert isinstance(old_memories_ids, list)
                                assert all(isinstance(item, int) for item in old_memories_ids)
                                assert all(0 <= item < len(personal_memories) for item in old_memories_ids)
                                assert all(item in top_sim_memories_id for item in old_memories_ids)
                                
                                # 按索引从大到小排序，避免删除时索引错位
                                old_memories_ids.sort(reverse=True)
                                
                                # 执行删除操作
                                for memory_id in old_memories_ids:
                                    del personal_memories[memory_id]  # 使用del语句删除指定索引的元素[1,2](@ref)
                                
                                # 重新计算嵌入向量
                                embeding_old_memory_np = await embedder.async_embed_text([item["content"] for item in personal_memories])

                                logger.info(f'成功删除记忆ID: {old_memories_ids}')
                                break

                    except:
                        logger.warning(f'进行记忆替换时出错，错误的格式为：\n{response}') 
                        continue
                    try:
                        if "<add>" in response:
                            # 创建新记忆对象
                            date_time_now = datetime.now()
                            new_memory = {
                                "salesman_id": salesman_id,
                                "shop_id": None,
                                "update_time": date_time_now.strftime("%Y-%m-%d %H:%M:%S"),
                                "record_time": date_time_now.strftime("%Y-%m-%d %H:%M:%S"),
                                "memory_id": salesman_id + "_" + date_time_now.strftime("%Y%m%d%H%M%S%f") + "_" + str(i),
                                "content": memory["personal_memory_not_related_to_position"][i]["memory"],
                                "embeding": embeding_new_memory_np[i].tolist()  # 使用当前索引对应的嵌入向量
                            }
                            
                            # 将新记忆添加到记忆列表
                            personal_memories.append(new_memory)
                            
                            # 重新计算所有记忆的嵌入向量
                            embeding_old_memory_np = await embedder.async_embed_text([item["content"] for item in personal_memories])
                            
                            # 更新嵌入向量到记忆对象
                            for idx, memory_item in enumerate(personal_memories):
                                memory_item["embeding"] = embeding_old_memory_np[idx].tolist()
                            
                            logger.info(f'成功新增记忆，记忆ID: {new_memory["memory_id"]}')
                            break
                    except:
                        logger.warning(f'进行记忆替换时出错，错误的格式为：\n{response}') 
                        continue
            with open(personal_memory_path, 'w', encoding='utf-8') as f:
                json.dump(personal_memories, f, ensure_ascii=False, indent=2)

    else:
        logger.info('无个人偏好记忆被提取出')



async def extract_personal_memory_related_to_position(memory,salesman_id,session_id,embedder):
    if len(memory["personal_memory_related_to_position"]) > 0:
        #先整理成约定的格式
        date_time_now = datetime.now()
        embeding_new_memory_np = await embedder.async_embed_text([item["memory"] for item in memory["personal_memory_not_related_to_position"]])
        new_personal_memories = [{"salesman_id":salesman_id,
                                "shop_id":None,
                                "session_id":session_id,
                                "update_time":date_time_now.strftime("%Y-%m-%d %H:%M:%S"),
                                "record_time":date_time_now.strftime("%Y-%m-%d %H:%M:%S"),
                                "latitude":memory["personal_memory_related_to_position"][i]["latitude"],
                                "longitude":memory["personal_memory_related_to_position"][i]["longitude"],
                                "environment_information":memory["personal_memory_related_to_position"][i]["environment_information"],
                                "memory_id":salesman_id + "_"+date_time_now.strftime("%Y%m%d%H%M%S%f") + "_" + str(i),
                                "content":memory["personal_memory_related_to_position"][i]["memory"],
                                "source_chat_id":memory["personal_memory_related_to_position"][i]["source_id"],
                                "embeding":embeding_new_memory_np[i].tolist()} for i in range(len(memory["personal_memory_related_to_position"]))]

        personal_memory_path = CONFIG['personal_memory_path'] + 'personal_memory_related_to_position_' + salesman_id + '.json'
        if os.path.exists(personal_memory_path):
            with open(personal_memory_path, 'r', encoding='utf-8') as f:
                personal_memories = json.load(f)
        else:
            personal_memories  = []
        
        personal_memories += new_personal_memories
        with open(personal_memory_path, 'w', encoding='utf-8') as f:
            json.dump(personal_memories, f, ensure_ascii=False, indent=2)

    else:
        logger.info('无和地理位置相关的个人记忆被提取出')


async def extract_positional_memory(memory,salesman_id,session_id,embedder):
    if len(memory["positional_memory"]) > 0:
        #先整理成约定的格式
        embeding_new_memory_np = await embedder.async_embed_text([item["memory"] for item in memory["positional_memory"]])
        date_time_now = datetime.now()
        new_position_memories = [{"salesman_id":salesman_id,
                                "shop_id":None,
                                "session_id":session_id,
                                "update_time":date_time_now.strftime("%Y-%m-%d %H:%M:%S"),
                                "record_time":date_time_now.strftime("%Y-%m-%d %H:%M:%S"),
                                "latitude":memory["positional_memory"][i]["latitude"],
                                "longitude":memory["positional_memory"][i]["longitude"],
                                "environment_information":memory["positional_memory"][i]["environment_information"],
                                "memory_id":salesman_id + "_"+date_time_now.strftime("%Y%m%d%H%M%S%f") + "_" + str(i),
                                "longitude":memory["positional_memory"][i]["longitude"],
                                "latitude":memory["positional_memory"][i]["latitude"],
                                "memory":memory["positional_memory"][i]["memory"],
                                "source_chat_id":memory["positional_memory"][i]["source_id"],
                                "embeding":embeding_new_memory_np[i].tolist()} for i in range(len(memory["positional_memory"]))]
        position_memory_path = CONFIG['positional_memory_path'] + 'positional_memory.json'
        async with _get_positional_memory_lock():
            if os.path.exists(position_memory_path):
                with open(position_memory_path, 'r+', encoding='utf-8') as f:
                    portalocker.lock(f, portalocker.LOCK_EX)
                    try:
                        position_memories = json.load(f)
                        position_memories += new_position_memories
                        f.seek(0)
                        f.truncate()
                        json.dump(position_memories, f, ensure_ascii=False, indent=2)
                        f.flush()
                    finally:
                        portalocker.unlock(f)
            else:
                with open(position_memory_path, 'w', encoding='utf-8') as f:
                    portalocker.lock(f, portalocker.LOCK_EX)
                    try:
                        json.dump(new_position_memories, f, ensure_ascii=False, indent=2)
                        f.flush()
                    finally:
                        portalocker.unlock(f)
    else:
        logger.info('无地理位置记忆被提取出')



# import asyncio
# asyncio.run(long_memory_extract("191000225","1"))

