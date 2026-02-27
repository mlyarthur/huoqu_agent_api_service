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
    timeout: int = 10
) -> dict:
    """
    异步计算商品佣金
    
    Args:
        products_id: 商品ID列表
        salesman_id: 业务员ID（可选）
        salesman_longitude: 业务员经度（可选）
        salesman_latitude: 业务员纬度（可选）
        timeout: 请求超时时间（秒）
    
    Returns:
        佣金计算结果字典
    """
    url = f"http://{CONFIG['url_database_server']}:{CONFIG['url_database_port']}/algo/commission_cal"
    
    payload = {
        "products_id": [str(id) for id in products_id if id is not None],
        "salesman_id": salesman_id,
        "salesman_longitude": salesman_longitude,
        "salesman_latitude": salesman_latitude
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
    products_id = ["197","198","199"]
    salesman_id = "127"
    salesman_longitude = "116.397128"
    salesman_latitude = "39.916527"

    response = asyncio.run(calculate_commission(products_id, salesman_id, salesman_longitude, salesman_latitude)) 

    print(response)

if __name__ == "__main__":
    main()