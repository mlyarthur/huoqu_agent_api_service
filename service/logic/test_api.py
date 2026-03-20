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
        import time
        start = time.perf_counter()  # 高精度计时器
        first_token_time = None
        
        # 使用流式响应以获取第一个token的时间
        if "qwen" in model:

            response = await client.chat.completions.create(
                model=model,  # 可根据实际情况调整模型
                messages=[
                    {"role": "system", "content": "你是一个有用的助手。"},
                    {"role": "user", "content": '你好'}
                ],
                max_tokens=10000,
                temperature=0.7,
                extra_body={"enable_thinking":False},
                stream=True,
                stream_options={"include_usage": True}
            )
        else:
            response = await client.chat.completions.create(
                model=model,  # 可根据实际情况调整模型
                messages=[
                    {"role": "system", "content": "你是一个有用的助手。","time":"1111"},
                    {"role": "user", "content": '你好'}
                ],
                max_tokens=10000,
                temperature=0.7,
                stream=True,
                stream_options={"include_usage": True}
            )

        first_token_received = False
        full_response = ""
        usage = None

        async for chunk in response:
            if chunk.choices and not first_token_received and chunk.choices[0].delta.content:
                first_token_time = time.perf_counter() - start
                first_token_received = True

            if chunk.choices and chunk.choices[0].delta.content is not None:
                full_response += chunk.choices[0].delta.content

            if chunk.usage is not None:
                usage = chunk.usage

        end = time.perf_counter()
        elapsed = end - start

        # 打印结果
        print("✅ API请求成功！")
        print(f"🤖 模型回复: {full_response}")
        if first_token_time is not None:
            print(f"⏱️  首token到达时间: {first_token_time:.6f} 秒")
        else:
            print("⏱️  首token到达时间: 未检测到内容响应")
        print(f"📊 总推理时间: {elapsed:.6f} 秒")
        if usage is not None:
            print(f"🔢 Prompt tokens: {usage.prompt_tokens}")
            print(f"🔢 Completion tokens: {usage.completion_tokens}")
            print(f"🔢 Total tokens: {usage.total_tokens}")
        else:
            print("🔢 Token统计: 未获取到使用量信息")
        return True
        
    except Exception as e:
        print(f"❌ API请求失败: {str(e)}")
        return False

# 同步版本（如果不需要异步）
def test_openai_sync():
    """同步版本的测试函数"""
    from openai import OpenAI
    import time
    
    try:
        CONFIG = load_config()
        base_url = CONFIG['base_url']
        api_key = CONFIG['api_key']  # 修正这里
        
        client = OpenAI(
            base_url=base_url,
            api_key=api_key
        )
        
        start = time.perf_counter()
        first_token_time = None
        
        content = '''为我复述下以下文本，不要有任何多余的文字，我需要你原模原样、完完整整的复述：商品列表:
  - 商品名称：今麦郎一袋半 | 商品id：32 | 品牌：今麦郎 | 规格：150g×24袋（海鲜味） | 售价：35 | 二级分类：方便食品 | 起送件数：2 | 库存：35
  - 商品名称：今麦郎一袋半 | 商品id：33 | 品牌：今麦郎 | 规格：150g×24袋（老坛酸菜牛肉味） | 售价：35 | 二级分类：方便食品 | 起送件数：2 | 库存：100
  - 商品名称：今麦郎一袋半 | 商品id：35 | 品牌：今麦郎 | 规格：150g×24袋（红烧牛肉味） | 售价：35 | 二级分类：方便食品 | 起送件数：2 | 库存：85
  - 商品名称：养养牌冬阴功面 | 商品id：67 | 品牌：养养 | 规格：60g×5袋（酸辣虾味） | 售价：18 | 二级分类：方便食品 | 起送件数：2 | 库存：182
  - 商品名称：农心安城汤面 | 商品id：70 | 品牌：农心 | 规格：120g×5袋（海鲜味） | 售价：16 | 二级分类：方便食品 | 起送件数：2 | 库存：183
  - 商品名称：出前一丁麻油味 | 商品id：76 | 品牌：出前一丁 | 规格：100g×5包（麻油味） | 售价：15 | 二级分类：方便食品 | 起送件数：2 | 库存：17
  - 商品名称：南街村拌面 | 商品id：93 | 品牌：南街村 | 规格：300g/盒（麻酱味） | 售价：6 | 二级分类：方便食品 | 起送件数：2 | 库存：190
  - 商品名称：好欢螺螺蛳粉 | 商品id：160 | 品牌：好欢螺 | 规格：400g/袋（加臭加辣味） | 售价：12 | 二级分类：方便食品 | 起送件数：2 | 库存：131
  - 商品名称：康师傅红烧牛肉面 | 商品id：213 | 品牌：康师傅 | 规格：105g×5袋（红烧牛肉味） | 售价：12 | 二级分类：方便食品 | 起送件数：2 | 库存：179
  - 商品名称：日清UFO炒面 | 商品id：258 | 品牌：日清 | 规格：130g×6碗（铁板牛肉味） | 售价：28 | 二级分类：方便食品 | 起送件数：2 | 库存：176
  - 商品名称：日清合味道海鲜杯 | 商品id：260 | 品牌：日清 | 规格：76g×12杯（海鲜风味） | 售价：30 | 二级分类：方便食品 | 起送件数：2 | 库存：138
  - 商品名称：汤达人日式豚骨拉面 | 商品id：310 | 品牌：统一 | 规格：130g×5袋（日式豚骨味） | 售价：16 | 二级分类：方便食品 | 起送件数：2 | 库存：110
  - 商品名称：汤达人罗宋汤面 | 商品id：311 | 品牌：统一 | 规格：130g×5袋（罗宋汤味） | 售价：16 | 二级分类：方便食品 | 起送件数：2 | 库存：143
  - 商品名称：白象大骨面 | 商品id：409 | 品牌：白象 | 规格：110g×5袋（野山菌猪骨味） | 售价：11 | 二级分类：方便食品 | 起送件数：2 | 库存：103
  - 商品名称：统一老坛酸菜面 | 商品id：432 | 品牌：统一 | 规格：121g×5袋（老坛酸菜味） | 售价：13 | 二级分类：方便食品 | 起送件数：2 | 库存：51'''
        # 同步版本也使用流式响应
        if "qwen" in CONFIG["model"]:

            response = client.chat.completions.create(
                model=CONFIG["model"],
                messages=[
                    {"role": "user", "content": content}
                ],
                max_tokens=10000,
                extra_body={"enable_thinking":False},
                stream=True,
                stream_options={"include_usage": True}
            )
        else:
            response = client.chat.completions.create(
                model=CONFIG["model"],
                messages=[
                    {"role": "user", "content": content}
                ],
                max_tokens=10000,
                stream=True,
                stream_options={"include_usage": True}
            )

        first_token_received = False
        full_response = ""
        usage = None

        for chunk in response:
            if chunk.choices and not first_token_received and chunk.choices[0].delta.content:
                first_token_time = time.perf_counter() - start
                first_token_received = True

            if chunk.choices and chunk.choices[0].delta.content is not None:
                full_response += chunk.choices[0].delta.content

            if chunk.usage is not None:
                usage = chunk.usage

        end = time.perf_counter()
        elapsed = end - start

        print("✅ 同步测试成功！")
        print(f"🤖 回复: {full_response}")
        if first_token_time is not None:
            print(f"⏱️  首token到达时间: {first_token_time:.6f} 秒")
        print(f"📊 总推理时间: {elapsed:.6f} 秒")
        if usage is not None:
            print(f"🔢 Prompt tokens: {usage.prompt_tokens}")
            print(f"🔢 Completion tokens: {usage.completion_tokens}")
            print(f"🔢 Total tokens: {usage.total_tokens}")
        else:
            print("🔢 Token统计: 未获取到使用量信息")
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