import datetime
import requests
from service.logic.config.load_config import load_config
from utils.logger import logger
CONFIG = load_config()

# 发送整理长短期记忆的请求，让记忆系统对salesman_id,session_id整理长短期记忆
def send_memory_extract_requessts(salesman_id,session_id):
    #进行短期记忆提取
    #await incremental_summary(salesman_id)
    # await memory_extract(salesman_id)
    try:
        datetime_now = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
        logger.info('发送长期记忆请求')
        payload = {"salesman_id": salesman_id, "session_id": session_id,"longitude":"","latitude":"","memory_type":"long_memory_for_salesman",
        "query":"","time":datetime_now}
        trigger_response = requests.post(f"{CONFIG['memory_url']}/memory/extract", json=payload, timeout=30)
        trigger_response.raise_for_status() # 如果状态码不是200，将抛出异常
        trigger_data = trigger_response.json()
        task_id = trigger_data['task_id']
        logger.info(f"✅ 任务已触发，任务ID: {task_id}")
        
    except requests.exceptions.RequestException as e:
        logger.warning(f"❌ 触发任务时发生错误: {e}")
        

    try:
        datetime_now = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
        logger.info('发送短期记忆请求')
        payload = {"salesman_id": salesman_id, "session_id": session_id,"longitude":"","latitude":"","memory_type":"short_memory_for_salesman","query":"","time":datetime_now}
        trigger_response = requests.post(f"{CONFIG['memory_url']}/memory/extract", json=payload, timeout=30)
        trigger_response.raise_for_status() # 如果状态码不是200，将抛出异常
        trigger_data = trigger_response.json()
        task_id = trigger_data['task_id']
        logger.info(f"✅ 任务已触发，任务ID: {task_id}")
        
    except requests.exceptions.RequestException as e:
        logger.warning(f"❌ 触发任务时发生错误: {e}")


        