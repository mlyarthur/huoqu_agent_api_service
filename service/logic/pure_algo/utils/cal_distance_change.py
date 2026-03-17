import portalocker
import json
import os
from service.logic.config.load_config import load_config
import math
CONFIG = load_config()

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

def get_last_position(salesman_id,session_id):
    try:
        json_file_path = CONFIG["context_path"] + f"/context_data_hq_{salesman_id}_{session_id}.json"
        
        context_data = safe_read_json(json_file_path)
        context_have_position = [item for item in context_data if item["latitude"] != None and item["longitude"] != None]
        if len(context_have_position) == 0:
            return None
        else:
            return {"latitude":context_have_position[-1]["latitude"],
                    "longitude":context_have_position[-1]["longitude"]}
    except:
        return None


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


def get_is_position_changed(longitude,latitude,salesman_id,session_id):
    try:
        last_position = get_last_position(salesman_id,session_id)

        if last_position:


            distance_change = cal_distance(latitude, longitude, last_position["latitude"], last_position["longitude"])
            
            if distance_change > CONFIG["distance_threshold_of_request_for_position_information"]:
                return True
            else:
                return False
        else:
            return False
    except:
        return False






# is_position_changed('120.037000','30.335000',"191000225","1")





