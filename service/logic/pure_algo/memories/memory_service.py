# memory_service.py
import sys

from fastapi import FastAPI, HTTPException, BackgroundTasks
from pydantic import BaseModel
import uvicorn
import json
import asyncio
from typing import Optional
import logging
from utils.logger import logger
# 导入你现有的函数和配置
from service.logic.pure_algo.memories.long_memory_hq.memory_extract import long_memory_extract
from service.logic.pure_algo.memories.long_memory_hq.memory_retrieve import retrieve_memory
from service.logic.pure_algo.memories.short_memory.incremental_summary import incremental_summary
from service.logic.config.load_config import load_config
from service.logic.pure_algo.memories.long_memory_hq.embeding_model import TextEmbedder
CONFIG = load_config()

embedder = TextEmbedder(model_path=CONFIG["embeding_model_path"])
app = FastAPI(title="记忆提取服务", version="1.0.0")

# 按 salesman_id 的 asyncio.Lock，保证同一用户的长期记忆提取任务串行执行
_salesman_locks = {}

def _get_salesman_lock(salesman_id: str) -> asyncio.Lock:
    if salesman_id not in _salesman_locks:
        _salesman_locks[salesman_id] = asyncio.Lock()
    return _salesman_locks[salesman_id]

class ExtractRequest(BaseModel):
    salesman_id: str
    session_id: str
    longitude:str
    latitude:str
    memory_type: str
    query: str
    time:str
    priority: Optional[str] = "normal"

class ExtractResponse(BaseModel):
    task_id: str
    status: str
    message: str

# 存储任务状态的内存字典
task_status = {}

@app.post("/memory/extract", response_model=ExtractResponse)
async def trigger_memory_extract(request: ExtractRequest, background_tasks: BackgroundTasks):
    """触发记忆提取任务"""
    task_id = f"{request.salesman_id}_{request.session_id}_{request.memory_type}_{request.time}_{hash(str(request))}"
    
    if task_id in task_status and task_status[task_id] == "running":
        raise HTTPException(status_code=409, detail="相同任务正在执行中")
    
    task_status[task_id] = "running"
    
    # 后台执行记忆提取任务
    background_tasks.add_task(
        execute_memory_extract, 
        request.salesman_id, 
        request.session_id, 
        request.memory_type,
        task_id
    )
    
    if request.memory_type == "long_memory_for_salesman":
        return ExtractResponse(
            task_id=task_id,
            status="started",
            message="长期记忆提取任务已开始执行"
        )
    if request.memory_type == "short_memory_for_salesman":
        return ExtractResponse(
            task_id=task_id,
            status="started",
            message="短期记忆提取任务已开始执行"
        )

@app.post("/memory/retrieve", response_model=ExtractResponse)
async def trigger_memory_retrieve(request: ExtractRequest, background_tasks: BackgroundTasks):
    """触发记忆提取任务"""
    task_id = f"{request.salesman_id}_{request.session_id}_{request.memory_type}_{request.time}_{hash(str(request))}"
    
    if task_id in task_status and task_status[task_id] == "running":
        raise HTTPException(status_code=409, detail="相同任务正在执行中")
    
    task_status[task_id] = "running"
    
    # 后台执行记忆提取任务
    memory = await execute_memory_retrieve( 
        request.salesman_id, 
        request.session_id, 
        request.longitude,
        request.latitude,
        request.query,
        request.memory_type,
        task_id)

    
    return ExtractResponse(
        task_id=task_id,
        status="started",
        message=memory
    )
    

@app.get("/memory/status/{task_id}")
async def get_extract_status(task_id: str):
    """获取任务执行状态"""
    status = task_status.get(task_id, "not_found")
    return {
        "task_id": task_id,
        "status": status,
        "timestamp": json.dumps(str(asyncio.get_event_loop().time()))
    }

@app.get("/memory/result/{salesman_id}/{session_id}")
async def get_extract_result(salesman_id: str, session_id: str):
    """获取记忆提取结果"""
    try:
        # 这里需要根据你的存储方式实现结果查询
        # 例如从数据库或文件系统中读取结果
        config = load_config()
        result_path = f"{config['personal_memory_path']}personal_memory_related_to_position_{salesman_id}.json"
        
        # 读取并返回结果
        with open(result_path, 'r', encoding='utf-8') as f:
            result = json.load(f)
            
        return {
            "salesman_id": salesman_id,
            "session_id": session_id,
            "data": result,
            "status": "completed"
        }
        
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="未找到相关记忆数据")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"读取结果失败: {str(e)}")

async def execute_memory_extract(salesman_id: str, session_id: str,memory_type: str, task_id: str):
    """执行记忆提取的核心逻辑"""
    if memory_type == "long_memory_for_salesman":

        async with _get_salesman_lock(salesman_id):
            try:
                logger.info(f"开始执行长期记忆提取任务: {task_id}")

                # 调用你现有的memory_extract函数
                await long_memory_extract(salesman_id, session_id,embedder)

                task_status[task_id] = "completed"
                logger.info(f"长期记忆提取任务完成: {task_id}")

            except Exception as e:
                task_status[task_id] = f"failed: {str(e)}"
                logger.error(f"长期记忆提取任务失败 {task_id}: {str(e)}")
    
    if memory_type == "short_memory_for_salesman":
        try:
            logger.info(f"开始执行长期记忆提取任务: {task_id}")
            
            # 调用你现有的memory_extract函数
            await incremental_summary(salesman_id, session_id)
            
            task_status[task_id] = "completed"
            logger.info(f"短期记忆提取任务完成: {task_id}")
            
        except Exception as e:
            task_status[task_id] = f"failed: {str(e)}"
            logger.error(f"短期记忆提取任务失败 {task_id}: {str(e)}")
    
    
async def execute_memory_retrieve(salesman_id: str, session_id: str,longitude:str,latitude:str,query:str,memory_type: str, task_id: str):
    """执行记忆提取的核心逻辑"""


    try:
        logger.info(f"开始执行长期检索提取任务: {task_id}")
        # 调用你现有的memory_extract函数
        memory = await retrieve_memory(salesman_id,latitude,longitude,query,embedder)
        
        task_status[task_id] = "completed"
        logger.info(f"长期记忆检索任务完成: {task_id}")
        return memory
        
    except Exception as e:
        task_status[task_id] = f"failed: {str(e)}"
        logger.error(f"长期记忆提取任务失败 {task_id}: {str(e)}")
        return ""
    
        


@app.get("/")
async def root():
    return {"message": "记忆提取服务运行中", "status": "healthy"}

if __name__ == "__main__":
    # 每个worker会创建多个连接，4个workers可能超过限制
    workers = 1 if sys.platform == 'win32' else 4
    uvicorn.run(
        "memory_service:app",
        host="0.0.0.0",
        port=8010,
        workers=workers,  # Windows下使用单进程，Linux下使用多进程
        # loop="uvloop",  # Windows不支持uvloop，使用默认事件循环
        reload=False,  # 生产模式关闭热重载
        limit_concurrency=1000,  # 限制并发连接数
        timeout_keep_alive=30  # 保持连接超时时间
     )
