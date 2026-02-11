import portalocker
import json
import os

def safe_read_json(json_file_path:str):
    if os.path.exists(json_file_path):
        with open(json_file_path, 'r', encoding='utf-8') as f:
            # 获取共享锁（允许多个进程同时读取）[6](@ref)
            portalocker.lock(f, portalocker.LOCK_SH)
            try:
                context = json.load(f)
                return context
            finally:
                portalocker.unlock(f)
    else:
        return []
    






