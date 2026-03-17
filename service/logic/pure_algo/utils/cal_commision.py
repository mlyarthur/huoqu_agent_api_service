import aiohttp
import asyncio
from typing import List, Optional
from service.logic.config.load_config import load_config

CONFIG = load_config()

async def calculate_commission(
    products_id: List[int],
    salesman_id: Optional[str] = None,
    salesman_longitude: Optional[float] = None,
    salesman_latitude: Optional[float] = None,
    timeout: int = 10,
    max_retries: int = 3
) -> dict:
    """
    简单重试机制的佣金计算
    """
    url = f"http://{CONFIG['url_database_server']}:{CONFIG['url_database_port']}/algo/commission_cal"
    
    payload = {
        "products_id": [str(id) for id in products_id if id is not None],
        "salesman_id": salesman_id,
        "salesman_longitude": salesman_longitude,
        "salesman_latitude": salesman_latitude
    }
    
    for attempt in range(max_retries):
        try:
            timeout_config = aiohttp.ClientTimeout(total=timeout)
            
            async with aiohttp.ClientSession(timeout=timeout_config) as session:
                async with session.post(url, json=payload) as response:
                    result = await response.json()
                    
                    # 检查业务逻辑是否成功
                    if result.get("code") == 200:
                        return result
                    
                    # 如果是最后一次尝试，返回错误
                    if attempt == max_retries - 1:
                        return result
                    
        except (asyncio.TimeoutError, aiohttp.ClientError) as e:
            # 如果是最后一次尝试，返回错误
            if attempt == max_retries - 1:
                return {
                    "code": 500 if isinstance(e, aiohttp.ClientError) else 408,
                    "message": f"请求失败: {str(e)} (重试{max_retries}次)",
                    "data": None
                }
            
            # 等待后重试
            await asyncio.sleep(1 * (attempt + 1))
            
        except Exception as e:
            return {
                "code": 500,
                "message": f"未知错误: {str(e)}",
                "data": None
            }
    
    return {
        "code": 500,
        "message": f"重试{max_retries}次后失败",
        "data": None
    }
def main():
    products_id = ["197","198","199"]
    salesman_id = "127"
    salesman_longitude = "116.397128"
    salesman_latitude = "39.916527"

    response = asyncio.run(calculate_commission(products_id, salesman_id, salesman_longitude, salesman_latitude)) 

    print(response)

if __name__ == "__main__":
    main()