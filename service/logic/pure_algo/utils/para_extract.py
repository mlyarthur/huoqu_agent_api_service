import re
import json
from typing import Dict, Any, Optional


def extract_tool_parameters(text):

    # 提取工具名称
    pattern = r"functions\.([^:]+)"
    match = re.search(pattern, text)
    if match:
        tool_name = match.group(1)
    else:
        tool_name = None
    
    # 提取参数名称
    pattern = r"<\|tool_call_argument_begin\|>(.*?)<\|tool_call_end\|>"
    match = re.findall(pattern, text, re.DOTALL)  # re.DOTALL 让 . 匹配换行符
    if len(match) > 0:
        para = json.loads(match[0])
    else:
        def extract_json_after_marker(text, marker):
            """从文本中提取 marker 后的第一个完整 JSON"""
            if marker not in text:
                return None
            
            start_idx = text.find(marker) + len(marker)
            json_start = start_idx
            
            # 跳过空白字符
            while json_start < len(text) and text[json_start].isspace():
                json_start += 1
            
            if json_start >= len(text) or text[json_start] != '{':
                return None
            
            # 查找匹配的右大括号
            brace_count = 0
            json_end = json_start
            
            for i in range(json_start, len(text)):
                if text[i] == '{':
                    brace_count += 1
                elif text[i] == '}':
                    brace_count -= 1
                
                if brace_count == 0:
                    json_end = i + 1
                    break
            
            if brace_count != 0:  # 括号不匹配
                return None
            
            json_str = text[json_start:json_end]
            
            try:
                data = json.loads(json_str)
                return data
            except json.JSONDecodeError:
                return None
        para = extract_json_after_marker(text, "<|tool_call_argument_begin|>")

    return {'tool_name': tool_name,
            'parameters': para}



# 测试函数
def test_extract_tool_parameters():
    """测试提取函数"""
    
    # 测试用例1：标准格式，不同工具名
    text1 = '''...调用工具前无关的内容<|tool_call_begin|>functions.complete_task_and_give_products:123<|tool_call_argument_begin|>{"content":"将多个库存充足的主流品牌牛奶进行了汇总","products":[{"product_name":"蒙牛纯牛奶","product_id":1001},{"product_name":"伊利纯牛奶","product_id":1002}]}<|tool_call_end|>...调用工具后无关的内容'''
    
    # 测试用例2：简化格式，不同工具名
    text2 = '''...调用工具前无关的内容...functions.search_products:num<|tool_call_argument_begin|>{"content":"搜索电子产品","products":[{"product_name":"iPhone 15","product_id":2001}]}...调用工具前无关的内容'''
    
    # 测试用例3：自定义工具名
    text3 = '''<|tool_call_begin|>my_custom_function:789<|tool_call_argument_begin|>{"content":"自定义任务","products":[{"product_name":"测试商品","product_id":3001}]}<|tool_call_end|>'''
    
    # 测试用例4：无效格式
    text4 = '''无效的文本内容'''
    
    # 测试用例5：JSON格式错误
    text5 = '''...functions.test:999<|tool_call_argument_begin|>{invalid json}...'''
    
    # 测试用例6：复杂工具名
    text6 = '''...functions.complete_task.and.give.products.with.details:111<|tool_call_argument_begin|>{"content":"复杂工具测试","products":[{"product_name":"复杂商品","product_id":4001}]}...'''

    text7 = '''<|tool_call_begin|>functions.complete_task_with_order:num<|tool_call_argument_begin|>{\"content\":[{\"product_plan\":\"学生专用营养牛奶组合方案\",\"user_budget\":200,\"advantage\":\"精选适合学生饮用的纯牛奶，口感温和，营养丰富，易于学校统一采购和分发。\",\"product\":[{\"product_id\":7,\"product_name\":\"三元纯牛奶\",\"product_qty\":2,\"product_cost\":45},{\"product_id\":39,\"product_name\":\"伊利纯牛奶（脱脂）\",\"product_qty\":2,\"product_cost\":48}]},{\"product_plan\":\"经典品牌纯牛奶方案\",\"user_budget\":200,\"advantage\":\"主流品牌精选搭配，兼顾营养与口味，适合小学阶段学生日常饮用。\",\"product\":[{\"product_id\":41,\"product_name\":\"伊利纯牛奶（全脂）\",\"product_qty\":2,\"product_cost\":48},{\"product_id\":7,\"product_name\":\"三元纯牛奶\",\"product_qty\":2,\"product_cost\":45}]}],\"introduction\":\"针对小学学生，推荐两套牛奶采购方案，均以主流品牌纯牛奶为主，符合营养与口味需求，可以满足学校采购以及学生日常饮用需求。\",\"question\":[\"1.如需适合学生专用的低糖或高钙牛奶，是否可以推荐？\",\"2.是否能为学校定期补货提供持续服务？\",\"3.可否协助学校对牛奶箱标签进行学生专用定制？\"]}<|tool_end|>'''

    text8 = '''<|tool_call_begin|>functions.complete_task_with_order:num<|tool_call_argument_begin|>{\"content\":[{\"product_plan\":\"学生纯牛奶日常优选组合\",\"user_budget\":200,\"advantage\":\"三元与伊利两大品牌纯牛奶组合，营养均衡，适合学生饮用，规格标准便于日常销售，预算利用率高。\",\"product\":[{\"product_id\":7,\"product_name\":\"三元纯牛奶\",\"product_qty\":2,\"product_cost\":45},{\"product_id\":41,\"product_name\":\"伊利纯牛奶\",\"product_qty\":2,\"product_cost\":48}]}],\"question\":[\"1.如预算调整，可以获得哪些其它牛奶选择？\",\"2.这些商品是否适合长期稳定供应？\",\"3.是否需要混合搭配低脂或脱脂牛奶？\"]}<|tool_call_end|>'''
    
    test_cases = [
        ("标准格式 - complete_task_and_give_products", text1),
        ("简化格式 - search_products", text2),
        ("自定义工具名", text3),
        ("无效格式", text4),
        ("JSON错误", text5),
        ("复杂工具名", text6),
        ("工具调用格式出错，但是应该可以识别",text7),
        ("似乎没问题，但是提取不出来",text8)
    ]
    
    for case_name, text in test_cases:
        print(f"测试用例: {case_name}")
        result = extract_tool_parameters(text)
        if result:
            print(f"提取成功:")
            print(f"  工具名: {result['tool_name']}")
            print(f"  参数: {json.dumps(result['parameters'], ensure_ascii=False, indent=2)}")
        else:
            print("提取失败")
        print("-" * 50)

if __name__ == "__main__":
    test_extract_tool_parameters()