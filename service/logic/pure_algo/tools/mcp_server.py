from fastmcp import FastMCP, Context
from typing import Annotated, List,TypedDict
from pydantic import Field
import pandas as pd
import random
from service.logic.config.load_config import load_config
from find_products_in_second_category.scripts import find_products_in_second_category_scripts
from search_key_word_in_products.scripts import search_key_word_in_products_scripts
from optimal_order_plan.scripts import optimal_order_plan_scripts
from call_store_keeper.script import call_store_keeper_scripts
import time
import json
import os
import portalocker
# 创建 MCP 服务器实例
mcp = FastMCP("ProductCatalog")


#提供远程读取工具权限的支持
@mcp.resource("config://tool_roles")
def get_tool_roles():
    """提供工具角色映射的资源配置（带共享锁）"""
    file_path = os.path.join(os.path.dirname(__file__), 'tool_roles.json')
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            # 获取共享锁（LOCK_SH），允许多个进程同时读取[1,2](@ref)
            portalocker.lock(f, portalocker.LOCK_SH)
            
            try:
                # 安全读取JSON内容
                context = json.load(f)
                return context
            finally:
                # 确保锁被释放[1](@ref)
                portalocker.unlock(f)
                
    except FileNotFoundError:
        return {"error": "Tool roles configuration file not found."}
    except portalocker.LockException:
        return {"error": "Failed to acquire file lock"}
    except json.JSONDecodeError:
        return {"error": "Invalid JSON format in tool roles file"}




# @mcp.tool(
#     description='''【功能】从数据库中检索属于特定二级分类的商品信息，按供货商分组返回。

# 【调用时机】当用户询问特定类别下的商品信息、供货商情况或商品详情时使用。

# 【参数说明】
# - categories: 二级分类列表（列表中每个元素为字符串，必须和真实的类别名称严格一致），最多3个类别名称

# 【调用格式示例】
# 工具调用格式为<|tool_call_begin|>functions.工具名称:num<|tool_call_argument_begin|>参数字典<|tool_call_end|>，调用示例如下：
# 用户: 请查询食品类别的商品
# 回答: <|tool_call_begin|>functions.find_products_in_second_category:num<|tool_call_argument_begin|>{"categories": ["低温鲜奶","袋装方便面"]}<|tool_call_end|>

# 用户: 帮我找一下分类为卫生纸的商品
# 回答: <|tool_call_begin|>functions.find_products_in_second_category:num<|tool_call_argument_begin|>{"categories": ['抽纸']}<|tool_call_end|>

# 注意，实际的工具调用格式需参考正式的指令，这里只是提供一个方便理解的例子。
# '''
# )
# async def find_products_in_second_category(
#     categories: Annotated[
#         List[str], 
#         Field(description="二级分类列表，最多支持3个二级分类同时搜索")
#     ]
# ) -> str:
#     try:
#         output = await find_products_in_second_category_scripts(categories)
#         return output
#     except Exception as e:
#         return f"查询出错: {str(e)}"

# @mcp.tool(
#     description='''【功能】
# 从商品库中指定分类下的所有商品中精准匹配包含特定关键词的商品信息。该函数会扫描所有商品的名称、品牌和规格，返回与关键词匹配的商品列表，帮助您快速定位目标商品。
# 【调用时机】
# 当用户询问包含特定关键词（如商品名称、品牌、规格中的字词）的商品信息时使用。特别适用于用户有明确搜索目标但不确定具体分类的场景。
# 【参数说明】
# keyword: 字符串。需要搜索的关键词，例如“肥皂”或“康师傅”。
# categories: 字符串列表。限定搜索范围的二级分类列表。若希望在全部分类中搜索，请传入空列表 []。
# 【调用格式示例】
# 工具调用格式为 <|tool_call_begin|>functions.工具名称:num<|tool_call_argument_begin|>参数字典<|tool_call_end|>，调用示例如下：
# 用户: 我需要你为我寻找肥皂相关产品
# 回答: <|tool_call_begin|>functions.search_key_word_in_products:num<|tool_call_argument_begin|>{"keyword": "肥皂", "categories": ['个人清洁香皂']}<|tool_call_end|>
# 用户: 我需要你为我寻找所有康师傅的产品
# 回答: <|tool_call_begin|>functions.search_key_word_in_products:num<|tool_call_argument_begin|>{"keyword": "康师傅", "categories": []}<|tool_call_end|>'''
# )
# async def search_key_word_in_products(
#     keyword: Annotated[
#         str, 
#         Field(description="需要检索的关键词")
#     ],
#     categories: Annotated[
#         List[str], 
#         Field(description="二级分类ID列表（搜索范围）")
#     ]
# ) -> str:
#     try:
#         assert type(keyword) == str
#     except:
#         return "工具调用失败，发现keyword参数不为字符串，请仔细检查格式"
    
#     try:
#         assert isinstance(categories, list) and all(isinstance(item, str) for item in categories)
#     except:
#         return "工具调用失败，发现categories参数不为字符串的列表，请仔细检查格式"


#     try:
#         output = await search_key_word_in_products_scripts(keyword=keyword,categories=categories)
#         return output
#     except Exception as e:
#         return f"查询出错: {str(e)}"



@mcp.tool(
    description='''【功能】
这是一个对商品的订单方案进行自动化求解优化的函数，当你无法给出或者感觉难以给出实际可以发货的订单的时候，可以直接调用此工具帮助你自动化求解满足发货条件和用户预算的订单方案。
【调用时机】
当你无法给出或者感觉难以给出实际可以发货的订单的时候，或者你在感觉用户的需求比较复杂的时候可以直接调用此函数尝试进行求解，甚至你可以在最开始的时候直接调用此函数进行求解，将其解得得方案作为一种参考。
【参数说明】
plan_dict：一个等待定制方案的候选商品信息的字典，在键content下保存了一个包含各方案信息的json格式文件。其内容形如：{"content":[{"product_plan":商品方案名称一,"user_budget":用户期待的本方案的预算,"advantage":此方案的优点,"product":[{"product_id":商品id,"product_name":商品名称,"product_weight":商品重要性权重,"spend_upper_bound":在该商品上的最大花销,"spend_lower_bound":在该商品上的最低花销,"product_cost":此商品的单价,"must_buy":此方案中是否必须包含此商品},...],"product_collection_constraint":[{"constraint_name":约束的名称,"product_collection":[受到约束的商品id集合],"collection_spend_budget":商品集合的预期花销},...（其它约束，如果有的话）]},{"product_plan":商品方案名称二,"user_budget":用户期待的本方案的预算,"advantage":此方案的优点,"product":[{"product_id":商品id,"product_name":商品名称,"product_weight":商品重要性权重,"product_cost":此商品的单价,"spend_upper_bound":在该商品上的最大花销,"spend_lower_bound":在该商品上的最低花销,"must_buy":此方案中是否必须包含此商品},...],"product_collection_constraint":[{"constraint_name":约束的名称,"product_collection":[受到约束的商品id集合],"collection_spend_budget":商品集合的预期花销},...（其它约束，如果有的话）]},...（其它方案，如果有的话）]}
其中每一个字典为一个方案、字典中的"product_plan"为方案名称（str格式），"user_budget"为用户的预算（int格式），而不是你的这个方案实际花了多少钱，如果用户只给了粗略的预算并给出多个方案，则视作用户对每个方案的预算是一样的，如果用户没有明确预算，则你自己定一个合适的预算就可以，"advantage"为这个方案的优点（str格式），"product"为方案中的商品信息列表，列表中每一个元素则包含商品id、商品名称、商品的重要性信息，其中商品id、商品购买数目和商品单价为int格式，商品名称为字符串格式，"product_weight"为度量该商品重要性的指标，其值需要介于0-1之间，越大越重要，此值越大则在形成方案的时候会优先考虑将更多的预算分配到此商品上，需要注意的是，单个方案中所有商品的重要性权重相加不一定需要等于1。"spend_upper_bound"和"spend_lower_bound"为int型变量，分别代表在该商品上的最大花销和最低花销，指制定方案时花在该商品上的钱必须介于两者之间。对于用户没有明确单品花销上下限的商品，下限直接设置为0，上限设置为null即可。"must_buy"为bool型变量，为true代表此方案中一定要购买该商品，为false则代表此方案中可以选择性的舍弃该商品。
每个方案还对应一个"product_collection_constraint"键值对，其所对应的值为一个字典的列表（可以为空），只有当用户对商品集合进行一些预算的约束的时候此列表才不为空，每个字典中"constraint_name"为约束的名称（str类型），"product_collection"为受约束的商品id列表（List(int)类型），"collection_spend_budget"为该商品集合的花销预算（int类型）。不要忘记顶层的content哦！
非常注意！如果用户对单个商品的购买金额有明确要求，你可以使用"spend_upper_bound"和"spend_lower_bound"限制单个商品的采购金额，比如用户需要每个商品采购金额不超过500，总预算为10000，那么每个商品的"spend_lower_bound"就要设置为500，"spend_lower_bound"则可以设置为0，如果用户需要某个商品采购金额不少于2000，那么该商品的"spend_lower_bound"就要设置为2000。如果用户明确说每件商品的购买金额都不能超过500元，则所有商品的"spend_lower_bound"都要设置为500。同时，商品的进货金额的上下限不要设置成一样的！而是要让下限必上限低一些，保证充分的缓冲，同时上限可以稍微设置高一点，除非用户有明确规定。
同时，你需要注意，"product_weight"并不用越靠前数值越大，靠后的商品仍然可以有较大的数值，只要它足够重要。如果用户需要同时在一个方案内纳入多种分类下的商品，则你需要把每个分类中最重要的商品设置为必买，其余的商品设置为选买。
"product_collection_constraint"只有在用户对每个方案中的商品子集提出明确要求的时候才会被利用到，其余场景都设置为空集合[]即可。比如，如果用户要求一个牛奶搭配方便面的方案，总预算1000，并且额外要求牛奶类的商品只能花500，方便面只能花500的时候，"product_collection_constraint"才会派上用场，用于给订单方案中的商品子集以额外的约束。
【调用格式示例】
场景一
历史上下文: 难以直接给出实际可以发货的订单或者用户的需求比较复杂
回答: <|tool_call_begin|>functions.optimal_order_plan:num<|tool_call_argument_begin|>{"content":[每个方案的参数字典]}<|tool_call_end|>
场景二
用户: 我要一个牛奶搭配方便面的方案，总预算1000，并且额外要求牛奶类的商品只能花500，方便面只能花500
回答: <|tool_call_begin|>functions.optimal_order_plan:num<|tool_call_argument_begin|>{"content":[{"product_plan":商品方案名称一,"user_budget":用户期待的本方案的预算,"advantage":此方案的优点,"product":[牛奶+方便面的商品参数],"product_collection_constraint":[{"constraint_name":"牛奶类商品预算500元","product_collection":[方案一中牛奶类的商品id集合],"collection_spend_budget":500},{"constraint_name":"方便面类商品消费500元","product_collection":[方便面类的商品id集合],"collection_spend_budget":500}]},{"product_plan":商品方案名称二,"user_budget":用户期待的本方案的预算,"advantage":此方案的优点,"product":[牛奶+方便面的商品参数],"product_collection_constraint":[{"constraint_name":"牛奶类商品预算500元","product_collection":[方案二中牛奶类的商品id集合],"collection_spend_budget":500},{"constraint_name":"方便面类商品消费500元","product_collection":[方便面类的商品id集合],"collection_spend_budget":500}]},...（其它方案，如果有的话）]}<|tool_call_end|>
场景三，如果用户没有做细致的额外需求，则"product_collection_constraint"为空即可
用户：我要一个牛奶搭配方便面的方案，总预算1000
回答: <|tool_call_begin|>functions.optimal_order_plan:num<|tool_call_argument_begin|>{"content":[{"product_plan":商品方案名称一,"user_budget":用户期待的本方案的预算,"advantage":此方案的优点,"product":[牛奶+方便面的商品参数],"product_collection_constraint":[]},{"product_plan":商品方案名称二,"user_budget":用户期待的本方案的预算,"advantage":此方案的优点,"product":[牛奶+方便面的商品参数],"product_collection_constraint":[]},...（其它方案，如果有的话）]}<|tool_call_end|>
场景三，如果用户没有做细致的额外需求，则"product_collection_constraint"为空即可
''',
exclude_args=["para_main"]  # 关键：明确告知 FastMCP 隐藏此参数
)
async def optimal_order_plan(
    content: Annotated[
        list, 
        Field(description="订单方案的json文件")
    ],
    para_main: dict = None # 重要：被排除的参数必须提供默认值
) -> str:
    plan_dict = {"content":content}
    try:
        return await optimal_order_plan_scripts(plan_dict)
    except Exception as e:
        return f"查询出错: {str(e)}"


@mcp.tool(
    description='''【功能】搜索业务员附近地理位置的关键事件，比如演唱会、音乐会、商业活动等。
【调用时机】当用户询问周边事件，或者需要结合周边事件进行决策时。
【参数说明】
- request:对周边事件的诉求，比如："请为我提供周边事件" 
【调用格式示例】
工具调用格式为<|tool_call_begin|>functions.工具名称:num<|tool_call_argument_begin|>参数字典<|tool_call_end|>，调用示例如下：
用户: 周边最近会发生什么
回答: <|tool_call_begin|>functions.search_event:num<|tool_call_argument_begin|>{"request": "周边事件"}<|tool_call_end|>
''',
exclude_args=["para_main"]  # 关键：明确告知 FastMCP 隐藏此参数
)
async def search_event(
    request: Annotated[
        str, 
        Field(description="搜索周边事件的请求")
    ],
    para_main: dict = None # 重要：被排除的参数必须提供默认值
) -> str:
    try:
        output = "根据您的请求，检索到近期附近将举办春节专场音乐会"
        return output
    except Exception as e:
        return f"查询出错: {str(e)}"


@mcp.tool(
    description='''【功能】向特定类别商品的商品管理员发出商品查询请求，该工具会将你的请求发送给特定分类的商品库管理员，并将管理员反馈的信息发送回你。
【调用时机】当需要从数据库中查询商品信息的时候
【参数说明】
- requirements: 需求列表，每个分类有一个专有的管理员，该列表中每一个元素都为一个形如{"category":商品类别名称,"content":查询需求}的字典，该工具可以一次性最多向5个仓库管理员发送信息，尽可能一次调用工具就把所有想询问的信息都发送出去。并且，你所发送的需求需要尽可能清晰！
【调用格式示例】
工具调用格式为<|tool_call_begin|>functions.call_store_keeper:num<|tool_call_argument_begin|>需求列表<|tool_call_end|>，调用示例如下：
场景: 需要查看纯牛奶的主要品牌有哪些，并需要各品牌商品的价格区间
工具调用: <|tool_call_begin|>functions.search_event:num<|tool_call_argument_begin|>{"requirements":[{"category":"纯牛奶","content":"为我查询平台上有哪些品牌的牛奶商品，并告诉我各个品牌的价格区间"}]}<|tool_call_end|>
场景: 需要查看酸奶分类中的商品
工具调用: <|tool_call_begin|>functions.search_event:num<|tool_call_argument_begin|>{"requirements":[{"category":"酸奶","content":"为我返回一份包含10件酸奶商品的商品清单"}]}<|tool_call_end|>
场景: 同时需要多种商品信息，需要调查草本凉茶的主要品牌、调查牛奶的品牌以及各品牌的价格区间，同时需要十种“统一”品牌的方便面产品
工具调用: <|tool_call_begin|>functions.search_event:num<|tool_call_argument_begin|>{"requirements":[{"category":"草本植物凉茶","content":"为我查询凉茶的主要品牌"},{"category":"纯牛奶","content":"为我查询牛奶的各个品牌的价格区间"},{"category":"方便速食","content":"为我返回十个不同类型的“统一”牌的方便面产品"}]}<|tool_call_end|>
''',
exclude_args=["para_main"]  # 关键：明确告知 FastMCP 隐藏此参数
)
async def call_store_keeper(
    requirements: Annotated[
        List[dict], 
        Field(description="调用仓库管理员的需求的列表，最多支持同时对五个商品类别的仓库管理员发出需求")
    ],
    para_main: dict = None # 重要：被排除的参数必须提供默认值
) -> str:

    try:
        output = await call_store_keeper_scripts(requirements,para_main)
        return output
    except Exception as e:
        return f"查询出错: {str(e)}"



# 运行服务器
if __name__ == "__main__":
    mcp.run(transport="sse", host="0.0.0.0", port=8004)
