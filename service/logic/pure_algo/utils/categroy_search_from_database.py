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
    n_retry: int = 5,
    timeout: int = 2
) -> dict:
    """
    异步分类搜索（简化重试版）
    """
    url = f"http://{CONFIG['url_database_server']}:{CONFIG['url_database_port']}/algo/product_sort_by_category_single"
    
    payload = {
        "good_first_category_id": str(good_first_category_id) if good_first_category_id is not None else None,
        "good_second_category_id": str(good_second_category_id) if good_second_category_id is not None else None,
        "salesman_id": salesman_id,
        "salesman_longitude": salesman_longitude,
        "salesman_latitude": salesman_latitude
    }
    
    # 5次重试
    for attempt in range(n_retry):
        try:
            timeout_config = aiohttp.ClientTimeout(total=timeout)
            
            async with aiohttp.ClientSession(timeout=timeout_config) as session:
                async with session.post(url, json=payload) as response:
                    result = await response.json()
                    
                    # 如果业务成功，直接返回
                    if result.get("code") == 200:
                        return result
                    
                    if result.get("code") != 200 and len(result['data']['products']) == 0:
                        return result
                    
                    # 如果是最后一次尝试，返回错误
                    if attempt == 2:
                        return result
                    import pdb;pdb.set_trace()
        except (asyncio.TimeoutError, aiohttp.ClientError) as e:
            # 如果是最后一次尝试，返回错误
            if attempt == 2:
                return {
                    "code": 408 if isinstance(e, asyncio.TimeoutError) else 500,
                    "message": f"请求失败: {str(e)} (重试3次)",
                    "data": None
                }
            
            # 等待1秒后重试
            await asyncio.sleep(1)
            
        except Exception as e:
            return {
                "code": 500,
                "message": f"未知错误: {str(e)}",
                "data": None
            }
    
    return {
        "code": 500,
        "message": "重试3次后失败",
        "data": None
    }
def main():
    good_first_category_id = ""
    good_second_category_id ="20"
    salesman_id = "145"
    salesman_longitude = "116.397128"
    salesman_latitude = "39.916527"

    response = asyncio.run(category_search_from_database(salesman_id, salesman_longitude, salesman_latitude,good_first_category_id, good_second_category_id))

    print(response)

if __name__ == "__main__":
    main()