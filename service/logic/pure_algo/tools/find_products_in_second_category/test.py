
import asyncio
from fastmcp import Client

async def main():
    # 配置远程服务器地址
    server_url = "http://localhost:8004/sse"  # 替换为实际IP
    
    async with Client(server_url) as client:
        # 列出可用工具
        tools = await client.list_tools()
        print("可用工具:", [t.name for t in tools])
        
        # 调用商品查询工具
        result = await client.call_tool(
            "find_products_in_second_category_scripts", 
            {"category_ids": [1, 2, 3]}  # 替换为实际的分类ID
        )
        # 处理结果
        if result and result.content:
            print("查询结果:", result.content[0].text)

# 运行客户端
asyncio.run(main())



