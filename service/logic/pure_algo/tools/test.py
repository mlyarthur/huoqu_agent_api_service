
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
            "optimal_order_plan", 
            {"content":[{"product_plan":"鲜牛奶方案","user_budget":700,"advantage":"只购买高品质鲜牛奶，保证新鲜与学生营养。","product":[{"product_id":294,"product_name":"卡士鲜奶","product_weight":1,"product_cost":32,"must_buy":True},{"product_id":295,"product_name":"卡士鲜奶","product_weight":0.8,"product_cost":27,"must_buy":False},{"product_id":296,"product_name":"卡士鲜奶","product_weight":0.6,"product_cost":27,"must_buy":False}]},{"product_plan":"酸奶方案","user_budget":500,"advantage":"精选热门低温及常温酸奶，多样口味适合学生群体。","product":[{"product_id":216,"product_name":"冠益乳酸奶","product_weight":1,"product_cost":40,"must_buy":True},{"product_id":291,"product_name":"卡士酸奶","product_weight":0.8,"product_cost":30,"must_buy":False},{"product_id":366,"product_name":"君乐宝简醇","product_weight":0.7,"product_cost":38,"must_buy":False},{"product_id":483,"product_name":"如实酸奶","product_weight":0.7,"product_cost":23,"must_buy":False},{"product_id":1197,"product_name":"畅轻酸奶","product_weight":0.6,"product_cost":32,"must_buy":False}]},{"product_plan":"鲜奶+酸奶混合方案","user_budget":1000,"advantage":"鲜牛奶与多口味酸奶兼顾，满足学生多元需求。","product":[{"product_id":294,"product_name":"卡士鲜奶","product_weight":0.8,"product_cost":32,"must_buy":True},{"product_id":216,"product_name":"冠益乳酸奶","product_weight":0.8,"product_cost":40,"must_buy":True},{"product_id":366,"product_name":"君乐宝简醇","product_weight":0.7,"product_cost":38,"must_buy":False},{"product_id":1197,"product_name":"畅轻酸奶","product_weight":0.6,"product_cost":32,"must_buy":False}]}]}  # 替换为实际的分类ID
        )
        # 处理结果
        if result and result.content:
            print("查询结果:", result.content[0].text)

# 运行客户端
asyncio.run(main())
