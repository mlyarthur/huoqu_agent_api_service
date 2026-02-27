import aiohttp
import asyncio
from typing import List, Optional
from service.logic.config.load_config import load_config

CONFIG = load_config()
async def category_search_from_database(
    salesman_id: Optional[str] = None,
    salesman_longitude: Optional[float] = None,
    salesman_latitude: Optional[float] = None,
    good_first_category_id: Optional[str] = None,
    good_second_category_id: Optional[str] = None,
    timeout: int = 20
) -> dict:
    """
    异步搜索关键词

    Args:
        salesman_id: 业务员ID（可选）
        salesman_longitude: 业务员经度（可选）
        salesman_latitude: 业务员纬度（可选）
        timeout: 请求超时时间（秒）
    
    Returns:
        关键词推荐结果
    """
    url = f"http://{CONFIG['url_database_server']}:{CONFIG['url_database_port']}/algo/product_sort_by_category"
    
    payload = {
      "good_first_category_id": str(good_first_category_id) if good_first_category_id is not None else None,
      "good_second_category_id": str(good_second_category_id) if good_second_category_id is not None else None,
      "salesman_id": salesman_id,      # 业务员ID（可选）
      "salesman_longitude": salesman_longitude,  # 经度（必填）
      "salesman_latitude": salesman_latitude    # 纬度（必填）
    }
    
    # 创建超时配置
    timeout_config = aiohttp.ClientTimeout(total=timeout)
    
    try:
        async with aiohttp.ClientSession(timeout=timeout_config) as session:
            async with session.post(url, json=payload) as response:
                # 检查HTTP状态码

                #response.raise_for_status()
                # 解析JSON响应
                result = await response.json()
                return result
                
    except asyncio.TimeoutError:
        return {
            "code": 408,
            "message": f"请求超时（{timeout}秒）",
            "data": None
        }
    except aiohttp.ClientError as e:
        return {
            "code": 500,
            "message": f"HTTP请求错误: {str(e)}",
            "data": None
        }
    except Exception as e:
        return {
            "code": 500,
            "message": f"未知错误: {str(e)}",
            "data": None
        }

def main():
    good_first_category_id = ""
    good_second_category_id ="568"
    salesman_id = "127"
    salesman_longitude = "116.397128"
    salesman_latitude = "39.916527"

    response = asyncio.run(category_search_from_database(salesman_id, salesman_longitude, salesman_latitude,good_first_category_id, good_second_category_id))

    print(response)

if __name__ == "__main__":
    main()