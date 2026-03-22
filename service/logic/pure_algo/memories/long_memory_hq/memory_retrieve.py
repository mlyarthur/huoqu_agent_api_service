from service.logic.config.load_config import load_config
from service.logic.pure_algo.memories.long_memory_hq.embeding_model import TextEmbedder
import os
import portalocker
import asyncio
import json
import numpy as np
import math
import time
from datetime import datetime, timedelta

CONFIG = load_config()
#embedder = TextEmbedder(model_path=CONFIG["embeding_model_path"])

 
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

def cal_distance(lat1, lng1, lat2, lng2):
    lat1 = float(lat1)
    lng1 = float(lng1)
    lat2 = float(lat2)
    lng2 = float(lng2)
    dx = lng1 - lng2
    dy = lat1 - lat2
    b = (lat1 + lat2) / 2.0

    Lx = math.radians(dx) * 6367.0 * math.cos(math.radians(b))
    Ly = 6367.0 * math.radians(dy)

    return math.sqrt(Lx * Lx + Ly * Ly)

async def read_json_with_lock(file_path):
    """使用线程池执行同步的portalocker文件读取"""
    loop = asyncio.get_event_loop()
    
    def _read():
        with open(file_path, 'r', encoding='utf-8') as f:
            portalocker.lock(f, portalocker.LOCK_EX)  # 加独占锁
            try:
                data = json.load(f)
                return data
            finally:
                portalocker.unlock(f)  # 释放锁
    
    return await loop.run_in_executor(None, _read)



async def retrieve_memory(salesman_id,latitude,longitude,query,embedder):
    query_embeding = await embedder.async_embed_text([query])
    
    # 第一步，提取个人记忆
    num_selected = 3
    personal_memories_not_related_to_position_path = CONFIG["personal_memory_path"] + f"personal_memory_not_related_to_position_{salesman_id}.json"

    if os.path.exists(personal_memories_not_related_to_position_path):
        personal_memories_not_related_to_position = await read_json_with_lock(personal_memories_not_related_to_position_path)
        
        #提取最相关的三个记忆
        embeding_all_memory = np.asarray([item["embeding"] for item in personal_memories_not_related_to_position])
        similarity = batch_cosine_similarity(query_embeding, embeding_all_memory)
        topk = min(similarity.shape[1],num_selected)
        max_indices = np.argpartition(similarity[0], -topk)[-topk:].tolist()
        selected_personal_memories_not_related_to_position = [personal_memories_not_related_to_position[i]["content"] for i in max_indices]
        report_personal_memories_not_related_to_position = "记忆系统记录的该用户个人相关的记忆：\n"+'；'.join([f'{i+1}.{s}' for i, s in enumerate(selected_personal_memories_not_related_to_position)])

        

    else:
        report_personal_memories_not_related_to_position = "记忆系统记录的该用户个人相关的记忆：\n无记忆"

    # 第二步，提取个人地理位置相关的记忆
    distancee_threshold = 0.1
    num_recent = 20
    num_selected = 3
    personal_memories_related_to_position_path = CONFIG["personal_memory_path"] + f"personal_memory_related_to_position_{salesman_id}.json"
    if os.path.exists(personal_memories_related_to_position_path):
        personal_memories_related_to_position = await read_json_with_lock(personal_memories_related_to_position_path)
        distances = [cal_distance(latitude,longitude,item["latitude"],item["longitude"]) for item in personal_memories_related_to_position]
        closed_indices = [i for i in range(len(distances)) if distances[i] < distancee_threshold]

        # 按时间从近到远排序，取前20个
        if len(closed_indices) > 0:
            current_time = datetime.now()
            closed_indices.sort(
                key=lambda i: abs((current_time - datetime.strptime(
                    personal_memories_related_to_position[i]["update_time"], 
                    "%Y-%m-%d %H:%M:%S"
                )).total_seconds()),
                reverse=False  # 时间差越小越靠前（越近）
            )

            recent_indices = closed_indices[:min(num_recent,len(closed_indices))]

            if len(recent_indices) > 0:
                recent_memories = [personal_memories_related_to_position[i] for i in recent_indices]
                # 按照语义相似度排序
                embeding_all_memory = np.asarray([item["embeding"] for item in recent_memories])
                similarity = batch_cosine_similarity(query_embeding, embeding_all_memory)
                topk = min(similarity.shape[1],num_selected)
                max_indices = np.argpartition(similarity[0], -topk)[-topk:].tolist()
                selected_personal_memories_related_to_position = [recent_memories[i]["content"] for i in max_indices]
                report_personal_memories_related_to_position = "记忆系统记录的该用户在当下地理位置附近的记忆：\n"+'；'.join([f'{i+1}.{s}' for i, s in enumerate(selected_personal_memories_related_to_position)])

            else:
                report_personal_memories_related_to_position = "记忆系统记录的该用户在当下地理位置附近的记忆：\n无记忆"
        else:
            report_personal_memories_related_to_position = "记忆系统记录的该用户在当下地理位置附近的记忆：\n无记忆"
            
    else:
        report_personal_memories_related_to_position = "记忆系统记录的该用户在当下地理位置附近的记忆：\n无记忆"

    # 第三步，提取地理位置相关的记忆
    distancee_threshold = 0.1
    num_recent = 20
    num_selected = 3
    positional_memories_path = CONFIG["positional_memory_path"] + f"positional_memory.json"
    if os.path.exists(positional_memories_path):
        positional_memories = await read_json_with_lock(positional_memories_path)
        # 计算7天前的时间点
        seven_days_ago = datetime.now() - timedelta(days=7)
        # 只保留7天内的记忆
        recent_memories = [
            item for item in positional_memories
            if datetime.strptime(item["update_time"], "%Y-%m-%d %H:%M:%S") >= seven_days_ago]

        distances = [cal_distance(latitude,longitude,item["latitude"],item["longitude"]) for item in recent_memories]
        closed_indices = [i for i in range(len(distances)) if distances[i] < distancee_threshold]

        if len(closed_indices) > 0:
            recent_indices = closed_indices[:min(num_recent,len(closed_indices))]
            recent_memories = [positional_memories[i] for i in recent_indices]
            # 按照语义相似度排序
            embeding_all_memory = np.asarray([item["embeding"] for item in recent_memories])
            similarity = batch_cosine_similarity(query_embeding, embeding_all_memory)
            topk = min(similarity.shape[1],num_selected)
            max_indices = np.argpartition(similarity[0], -topk)[-topk:].tolist()
            selected_positional_memories = [recent_memories[i]["memory"] for i in max_indices]
            report_positional_memories = "记忆系统记录的其他用户在当下地理位置附近的记忆：\n"+'；'.join([f'{i+1}.{s}' for i, s in enumerate(selected_positional_memories)])

        else:
            report_positional_memories = "记忆系统记录的其它用户在当下地理位置附近的记忆：\n无记忆"

    else:
        report_positional_memories = "记忆系统记录的其它用户在当下地理位置附近的记忆：\n无记忆"
    
    report_all_memory = "以下是记忆系统的一些相关记忆，你可以进行参考，如果记忆内容和用户的需求发生冲突，则优先遵循用户的需求：\n"+report_personal_memories_not_related_to_position + "\n" + report_personal_memories_related_to_position + "\n" + report_positional_memories

    return report_all_memory


# import asyncio
# asyncio.run(retrieve_memory(salesman_id = "191000225",
# latitude =  "30.334034",
# longitude = "120.036295",
# query = "我一般喜欢你一次给出多少方案"))
