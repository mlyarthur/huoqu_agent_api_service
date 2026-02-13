import asyncio
from openai import AsyncOpenAI
from service.logic.config.load_config import load_config

async def test_openai_connection():
    """测试OpenAI接口连接性"""
    try:
        # 加载配置
        CONFIG = load_config()
        base_url = CONFIG['base_url']
        api_key = CONFIG['api_key']  # 修正：应该是api_key而不是base_url
        model = CONFIG['model'] 
        # 创建异步客户端
        client = AsyncOpenAI(
            base_url=base_url,
            api_key=api_key
        )
        
        # 发送测试请求
        response = await client.chat.completions.create(
            model=model,  # 可根据实际情况调整模型
            messages=[
                {"role": "system", "content": "你是一个有用的助手。"},
                {"role": "user", "content": "请用一句话介绍人工智能。"}
            ],
            max_tokens=100,
            temperature=0.7
        )
        
        # 打印结果
        print("✅ API请求成功！")
        print(f"🤖 模型回复: {response.choices[0].message.content}")
        print(f"📊 使用token数: {response.usage.total_tokens}")
        
        return True
        
    except Exception as e:
        print(f"❌ API请求失败: {str(e)}")
        return False

# 同步版本（如果不需要异步）
def test_openai_sync():
    """同步版本的测试函数"""
    from openai import OpenAI
    
    try:
        CONFIG = load_config()
        base_url = CONFIG['base_url']
        api_key = CONFIG['api_key']  # 修正这里
        
        client = OpenAI(
            base_url=base_url,
            api_key=api_key
        )
        
        response = client.chat.completions.create(
            model=CONFIG["model"],
            messages=[
                {"role": "user", "content": "你好，请简单介绍一下你自己。"}
            ],
            max_tokens=50
        )
        
        print("✅ 同步测试成功！")
        print(f"回复: {response.choices[0].message.content}")
        return True
        
    except Exception as e:
        print(f"错误: {str(e)}")
        return False

if __name__ == "__main__":
    # 运行异步测试
    print("🧪 开始异步测试...")
    asyncio.run(test_openai_connection())
    
    print("\n" + "="*50 + "\n")
    
    # 运行同步测试
    print("🧪 开始同步测试...")
    test_openai_sync()