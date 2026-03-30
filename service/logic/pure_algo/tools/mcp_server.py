from fastmcp import FastMCP, Context
from typing import Annotated, List,TypedDict,Optional
from pydantic import Field
import pandas as pd
import random
from service.logic.config.load_config import load_config
from find_products_in_second_category.scripts import find_products_in_second_category_scripts
from search_key_word_in_products.scripts import search_key_word_in_products_scripts
from optimal_order_plan.scripts_csv_template import optimal_order_plan_scripts
from call_store_keeper.script import call_store_keeper_scripts
from web_search.get_deepseek_txcloud_news_scripts import search_news
from get_order_recorder.scripts import get_order_information
from read_sql.script import read_sql_script
from service.logic.pure_algo.utils.get_categories import get_second_categories_text_id_and_name
import time
import json
import os
import portalocker
import asyncio

# 先拿到二级分类的信息，完成后立即 dispose 引擎，避免临时 loop 的连接污染后续 anyio loop
async def _init():
    from db.database_async import async_engine
    result = await get_second_categories_text_id_and_name()
    await async_engine.dispose()
    return result

SECOND_CATEGORIES_INFO = asyncio.run(_init())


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
                print(type(context))
                return json.dumps(context, ensure_ascii=False, indent=2)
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
# - categories: 二级分类列表（列表中每个元素为字符串，必须和真实的类别名称严格一致），最多1个类别名称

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
#         Field(description="二级分类列表，最多支持1个二级分类同时搜索")
#     ],
#     para_main: dict = None # 重要：被排除的参数必须提供默认值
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
#     ],
#     para_main: dict = None # 重要：被排除的参数必须提供默认值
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



# @mcp.tool(
#     description='''【功能概述】
# 商品订单优化求解器。当需求复杂、难以手动制定实际可发货的采购方案时，自动计算满足预算和约束的最优购买组合。
# 【调用时机】
# 用户需求复杂，难以手动计算时
# 需要验证方案是否“实际可发货”时
# 作为制定方案的参考依据
# 【参数结构】
# <|tool_call_begin|>functions.optimal_order_plan:num<|tool_call_argument_begin|>{
#   "content": [
#     {
#       "product_plan": "方案名称（字符串，必填）",
#       "user_budget": 用户总预算（整数，必填）,
#       "advantage": "方案优点描述（字符串，必填）",
#       "product": [
#         {
#           "product_id": 商品ID（整数，必填）,
#           "product_name": "商品名称（字符串，必填）",
#           "product_weight": 商品权重（0-1小数，必填）,
#           "product_priority": 商品购买的优先级 （0-1小数，必填）
#           "product_cost": 商品单价（整数，必填）,
#           "must_buy": 是否必须购买（布尔值，必填）,
#           "spend_upper_bound": 该商品最大花销（整数，可选）,
#           "spend_lower_bound": 该商品最低花销（整数，可选）
#         }
#         // ... 更多商品
#       ],
#       "product_collection_constraint": [
#         {
#           "constraint_name": "约束名称（字符串）",
#           "product_collection": [商品ID1（int格式）, 商品ID2（int格式）,...],
#           "collection_spend_budget": 集合总预算（整数）
#         }
#         // ... 更多约束（若无约束则可不打印"product_collection_constraint"键值对）
#       ]
#     }
#     // ... 更多方案
#   ]
# }<|tool_call_end|>
# 关键说明
# 用户预算：填写用户指定的预算，若无明确数字，可设定合理值
# 商品权重：0-1之间，数值越大越重要，方案会优先分配预算
# 商品优先权：0-1之间，区别于商品权重，数值越大的商品越优先保留在方案中，在预算不足的时候，将按顺序删去该系数最小的商品，直到预算可以满足为止。注意，如果用户同时需求两种类别的商品，比如100元预算同时需要牛奶和酸奶，则不论是哪一种搭配方案，牛奶和酸奶的商品优先权可以从大到小在两种商品之间交错排列，防止让酸奶的优先权整体大于牛奶或牛奶的优先权整体大于酸奶，导致预算较低的时候首先排除了所有的酸奶或者所有的牛奶，使得最终的方案是偏向一种商品的。
# 必买/选买：关键商品设为must_buy:true，次要商品设为false
# 单品花销限制：
# 用户有明确要求时填写spend_upper_bound/spend_lower_bound
# 若无要求，可不打印这两个字段
# 上下限不要设相同值，保留缓冲空间
# 集合约束：
# 仅当用户对商品子集有明确预算要求时使用
# 如“牛奶类只能花500元”
# 无特殊要求时，不打印集合约束的键值对即可视为没有约束
# 调用格式
# <|tool_call_begin|>functions.optimal_order_plan:num<|tool_call_argument_begin|>{"content":[方案数据]}<|tool_call_end|>
# 示例场景
# 场景1：用户要求牛奶+方便面，总预算1000元，牛奶类限500元
# 工具调用：<|tool_call_begin|>functions.optimal_order_plan:num<|tool_call_argument_begin|>{
#   "content": [
#     {
#       "product_plan": "牛奶方便面组合",
#       "user_budget": 1000,
#       "advantage": "营养均衡，预算分配合理",
#       "product": [
#         {"product_id": 101, "product_name": "纯牛奶", "product_weight": 0.8, "product_priority": 1.0,"product_cost": 50, "must_buy": true},
#         {"product_id": 102, "product_name": "酸奶", "product_weight": 0.6,"product_priority": 0.9, "product_cost": 40, "must_buy": false},
# 		{"product_id": 103, "product_name": "袋装方便面", "product_weight": 0.8, "product_priority": 1.0,"product_cost": 50, "must_buy": true},…（方便面产品）
#       ],
#       "product_collection_constraint": [
#         {
#           "constraint_name": "牛奶类商品预算500元",
#           "product_collection": [101, 102],
#           "collection_spend_budget": 500
#         }
#       ]
#     }
#   ]
# }<|tool_call_end|>
# 场景2：用户仅指定总预算2000，购买方便面，无额外约束
# 工具调用：<|tool_call_begin|>functions.optimal_order_plan:num<|tool_call_argument_begin|>{
#   "content": [
#     {
#       "product_plan": "方便面多品牌基础方案",
#       "user_budget": 2000,
#       "advantage": "性价比高",
#       "product": [...]
# },
# …（其它方案）
#   ]
# }<|tool_call_end|>
# 【使用建议】
# 遇到复杂需求时优先调用
# 构造参数时确保关键商品标记为must_buy
# 集合约束仅在用户明确要求时打印
# 单种商品的花销上下限参数只在用户明确指定的时候打印
# 不要让重复商品（不同ID但相同或几乎相同名称）出现在同一个方案中
# ''',
# exclude_args=["para_main"]  # 关键：明确告知 FastMCP 隐藏此参数
# )
@mcp.tool(
    description='''【功能概述】
商品订单优化求解器。当需求复杂、难以手动制定实际可发货的采购方案时，自动计算满足预算和约束的最优购买组合。
【调用时机】
用户需求复杂，难以手动计算时
需要验证方案是否“实际可发货”时
作为制定方案的参考依据
【参数结构】
<|tool_call_begin|>functions.optimal_order_plan:num<|tool_call_argument_begin|>{
  "content": [
    {
      "product_plan": "方案名称（字符串，必填）",
      "user_budget": 用户总预算（整数，必填）,
      "advantage": "方案优点描述（字符串，必填）",
      "product_template": "product参数中矩阵的列名（字符串的列表，必填）,其中列名的集合如下：{
          "product_id": 商品ID（整数，必填）,
          "product_name": "商品名称（字符串，必填）",
          "product_weight": 商品权重（0-1小数，必填）,
          "product_priority": 商品购买的优先级 （0-1小数，必填）
          "product_cost": 商品单价（整数，必填）,
          "must_buy": 是否必须购买（布尔值，必填）,
          "spend_upper_bound": 该商品最大花销（整数，可选，在没有明确要求的情况下不要设置该列名以精简格式）,
          "spend_lower_bound": 该商品最低花销（整数，可选，在没有明确要求的情况下不要设置该列名以精简格式）
        }",
      "product": [
        [候选商品信息，每一个元素对应product_template中的每一个列名],
        // ... 更多商品
      ],
      "product_collection_constraint": [
        {
          "constraint_name": "约束名称（字符串）",
          "product_collection": [商品ID1（int格式）, 商品ID2（int格式）,...],
          "collection_spend_budget": 集合总预算（整数）
        }
        // ... 更多约束（若无约束则可不打印"product_collection_constraint"键值对）
      ]
    }
    // ... 更多方案
  ]
}<|tool_call_end|>
关键说明
用户预算：填写用户指定的预算，若无明确数字，可设定合理值
商品权重：0-1之间，数值越大越重要，方案会优先分配预算
商品优先权：0-1之间，区别于商品权重，数值越大的商品越优先保留在方案中，在预算不足的时候，将按顺序删去该系数最小的商品，直到预算可以满足为止。注意，如果用户同时需求两种类别的商品，比如100元预算同时需要牛奶和酸奶，则不论是哪一种搭配方案，牛奶和酸奶的商品优先权可以从大到小在两种商品之间交错排列，防止让酸奶的优先权整体大于牛奶或牛奶的优先权整体大于酸奶，导致预算较低的时候首先排除了所有的酸奶或者所有的牛奶，使得最终的方案是偏向一种商品的。
必买/选买：关键商品设为must_buy:true，次要商品设为false
单品花销限制：
用户有明确要求时填写spend_upper_bound/spend_lower_bound
若无要求，可不设置这两个字段，或者设置为null
上下限不要设相同值，保留缓冲空间
集合约束：
仅当用户对商品子集有明确预算要求时使用
如“牛奶类只能花500元”
无特殊要求时，不打印集合约束的键值对即可视为没有约束
调用格式
<|tool_call_begin|>functions.optimal_order_plan:num<|tool_call_argument_begin|>{"content":[方案数据]}<|tool_call_end|>
示例场景
场景1：用户要求牛奶+方便面，总预算1000元，牛奶类限500元
工具调用：<|tool_call_begin|>functions.optimal_order_plan:num<|tool_call_argument_begin|>{
  "content": [
    {
      "product_plan": "牛奶方便面组合",
      "user_budget": 1000,
      "advantage": "营养均衡，预算分配合理",
      "product_template": ["product_id", "product_name", "product_weight", "product_priority", "product_cost", "must_buy"],
      "product": [
        [101,"纯牛奶",0.8,1.0,50,true],
        [102,"酸奶",0.6,0.9,40,false],
        [103,"袋装方便面",0.8,1.0,50,true]
      ],
      "product_collection_constraint": [
        {
          "constraint_name": "牛奶类商品预算500元",
          "product_collection": [101, 102],
          "collection_spend_budget": 500
        }
      ]
    }
  ]
}<|tool_call_end|>
场景2：用户仅指定总预算2000，购买方便面，无额外约束
工具调用：<|tool_call_begin|>functions.optimal_order_plan:num<|tool_call_argument_begin|>{
  "content": [
    {
      "product_plan": "方便面多品牌基础方案",
      "user_budget": 2000,
      "advantage": "性价比高",
      "product_template":[...],
      "product": [...]
},
…（其它方案）
  ]
}<|tool_call_end|>
【使用建议】
遇到复杂需求时优先调用
构造参数时确保关键商品标记为must_buy
集合约束仅在用户明确要求时打印
单种商品的花销上下限参数只在用户明确指定的时候打印
不要让重复商品（不同ID但相同或几乎相同名称）出现在同一个方案中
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
        return await optimal_order_plan_scripts(plan_dict,para_main)
    except Exception as e:
        return f"查询出错: {str(e)}"


@mcp.tool(
    description='''【功能】根据查询请求搜索新闻事件。
【调用时机】当用户需要询问周边事件新闻，或者需要结合周边事件进行决策时。
【参数说明】
- query:对周边事件的诉求，比如："请为我提供最新的合肥市的食品安全新闻" 
【调用格式示例】
工具调用格式为<|tool_call_begin|>functions.工具名称:num<|tool_call_argument_begin|>参数字典<|tool_call_end|>，调用示例如下：
用户: 我在合肥市，最近有没有发生什么食品安全问题
回答: <|tool_call_begin|>functions.web_search:num<|tool_call_argument_begin|>{"query": "合肥市即周边有没有近期发生的食品安全问题"}<|tool_call_end|>
''',
exclude_args=["para_main"]  # 关键：明确告知 FastMCP 隐藏此参数
)
async def web_search(
    query: Annotated[
        str, 
        Field(description="搜索周边事件的请求")
    ],
    para_main: dict = None # 重要：被排除的参数必须提供默认值
) -> str:
    
    try:
        output = await search_news(query)
        return output
    except Exception as e:
        return f"查询出错: {str(e)}"



@mcp.tool(
    description='''【功能】查询用户的下单记录。
【调用时机】当用户需要查询历史订单相关的问题的时候，比如询问订单进度或者查询售后状态
【参数说明】
- days_limit:int类型，需要查询最近多少天的订单，输入Null视为查询所有订单
- keyword:str类型，潜在的匹配关键词。
【调用格式示例】
工具调用格式为<|tool_call_begin|>functions.工具名称:num<|tool_call_argument_begin|>参数字典<|tool_call_end|>，调用示例如下：
用户: 我最近三天订了一箱可乐，现在进行到什么状态了
回答: <|tool_call_begin|>functions.get_order_recorder:num<|tool_call_argument_begin|>{"days_limit": 3,"keyword":"可乐"}<|tool_call_end|>
''',
exclude_args=["para_main"]  # 关键：明确告知 FastMCP 隐藏此参数
)
async def get_order_recorder(
    days_limit: Annotated[
        Optional[int], 
        Field(default=None, description="需要查询最近多少天的订单，输入Null视为查询所有订单")
    ] = None,
    keyword: Annotated[
        Optional[str], 
        Field(default=None, description="潜在匹配的关键词，若无此需求，可以为Null")
    ] = None,
    para_main: Optional[dict] = None
) -> str:
    
    try:
        output = await get_order_information(days_limit=days_limit,
                                       keyword=keyword,
                                       para_main=para_main)
        return output
    except Exception as e:
        return f"查询出错: {str(e)}"


@mcp.tool(
    description=f'''【功能】通过sql语句查询数据库商品
【调用时机】当需要按照客户需求查询数据库中的商品时，可以调用此工具
【参数说明】
- sql_statement:str类型，直接用于sql数据库的查询语句。
需要非常注意，你的sql语句一定要精准返回少量的商品（小于100个），不要大而广泛的返回商品
【数据库结构说明】
商品信息存储在wbz_product表中，你只能查看wzb_product表格，其余表格一律不准查询
wzb_product有以下字段，可以提供给你进行检索和筛选：
id：int类型，商品id
mer_id：int类型，商品所属的供应商的id
name：varchar类型，商品名称
category_id：int类型，商品的分类id，该id为商品的二级分类id
price：decimal类型，商品的价格
gui_ge：商品的规格，比如规格为12瓶，则此处为12
gui_ge_unit：规格的单位，比如规格为12瓶，则此处为瓶
is_del：int类型，商品有没有被删除，1代表被删除，其它代表未被删除，被删除的商品不应该被检索返回
is_show：int类型，商品有没有被放到货架上，1代表已经上架了，只有被放到货架上的商品才能被检索返回
audit_status：int类型，审核状态，0代表无需审核，2代表审核成功，只有为0或者为2的商品才能返回
is_recycle：int类型，是否为回收站商品，1代表是，0代表否，只有为0的非回收站商品才能返回
stock：int类型，商品的库存件数
minimum_order：最小订购件数，只有stock >= minimum_order的商品才能被返回

【category_id的补充说明】
category_id和其对应的类别名称如下：
{SECOND_CATEGORIES_INFO}
【需要你返回的关键字段】
无论你的sql语句的筛选条件是什么，比如模糊匹配关键词和商品名称，请务必最终确保id（商品id）一定会返回，否则无法确认你想选择的商品是什么。
【调用格式示例】
工具调用格式为<|tool_call_begin|>functions.工具名称:num<|tool_call_argument_begin|>参数字典<|tool_call_end|>，调用示例如下：
用户: 我需要可口可乐的碳酸饮料
回答: <|tool_call_begin|>functions.read_sql:num<|tool_call_argument_begin|>{{"sql_statement": "SELECT 
    id,
    name
FROM wzb_product
WHERE category_id = 568
  AND name LIKE '%可口可乐%'
  AND audit_status IN (0, 2)
  AND is_del = 0
  AND is_recycle = 0
  AND is_show = 1
  AND stock >= minimum_order
ORDER BY 
    CASE 
        WHEN name = '可口可乐' THEN 1
        WHEN name LIKE '可口可乐%' THEN 2
        WHEN name LIKE '%可口可乐%' THEN 3
        ELSE 4
    END,
    id
LIMIT 10;"}}<|tool_call_end|>
注意事项：
（1）考虑到返回商品数目不能无限多，如果你返回的商品数目大于某一个阈值，我们将会进行截断。
（2）你所找到的商品还会额外经过一层过滤，过滤掉销售范围无法触达的商品，所以，你的sql语句最好返回冗余数目的商品，sql语句中返回的商品数目最好为预期数目的两倍左右。
（3）由于数据库中的商品大多按箱/大件为单位进行售卖，如果用户需要你过滤单价低于某个数值的商品，你需要考虑规格。因为如果只根据价格进行过滤，很可能把大件比较贵，但是单价便宜的商品舍去了。
''',
exclude_args=["para_main"]  # 关键：明确告知 FastMCP 隐藏此参数
)
async def read_sql(
    sql_statement: Annotated[
        str, 
        Field(default=None, description="sql语句")
    ] = None,
    para_main: Optional[dict] = None
) -> str:
    
    try:
        output = await read_sql_script(sql_statement,para_main)
        return output
    except Exception as e:
        return f"查询出错: {str(e)}"

# @mcp.tool(
#     description='''【功能】向特定类别商品的商品管理员发出商品查询请求，该工具会将你的请求发送给特定分类的商品库管理员，并将管理员反馈的信息发送回你。
# 【调用时机】当需要从数据库中查询商品信息的时候
# 【参数说明】
# - requirements: 需求列表，每个分类有一个专有的管理员，该列表中每一个元素都为一个形如{"category_level":类别等级（一级分类为"1"，二级分类为"2"）,"category":商品类别名称,"content":查询需求}的字典，该工具可以一次性最多向5个仓库管理员发送信息，尽可能一次调用工具就把所有想询问的信息都发送出去。并且，你所发送的需求需要尽可能清晰！需要明确指明商品面向的人群和你想让仓库管理员返回的商品种类的数目。
# 【调用格式示例】
# 工具调用格式为<|tool_call_begin|>functions.call_store_keeper:num<|tool_call_argument_begin|>需求列表<|tool_call_end|>，调用示例如下：
# 场景: 需要查看纯牛奶的主要品牌有哪些，并需要各品牌商品的价格区间
# 工具调用: <|tool_call_begin|>functions.search_event:num<|tool_call_argument_begin|>{"requirements":[{"category_level":"2","category":"纯牛奶","content":"为我查询平台上有哪些品牌的牛奶商品，并告诉我各个品牌的价格区间"}]}<|tool_call_end|>
# 场景: 需要查看酸奶分类中的商品
# 工具调用: <|tool_call_begin|>functions.search_event:num<|tool_call_argument_begin|>{"requirements":[{"category_level":"2","category":"酸奶","content":"为我返回一份包含10件酸奶商品的商品清单"}]}<|tool_call_end|>
# 场景: 同时需要多种商品信息，需要调查草本凉茶的主要品牌、调查牛奶的品牌以及各品牌的价格区间，同时需要十种“统一”品牌的方便面产品
# 工具调用: <|tool_call_begin|>functions.search_event:num<|tool_call_argument_begin|>{"requirements":[{"category_level":"2","category":"草本植物凉茶","content":"为我查询凉茶的主要品牌"},{"category_level":"1","category":"冷饮冻食","content":"为我查询牛奶的各个品牌的价格区间"},{"category_level":"1","category":"方便速食","content":"为我返回十个不同类型的“统一”牌的方便面产品"}]}<|tool_call_end|>
# 场景：用户的预算较高（2000），用户购买方便食品，需要管理员返回更多的商品清单
# 工具调用: <|tool_call_begin|>functions.search_event:num<|tool_call_argument_begin|>{"requirements":[{"category_level":"1","category":"方便速食","content":"为我返回30种主流的方便食品的商品清单，包含主流品牌的主流口味，以辅助我构建2000元的订单方案"}]}<|tool_call_end|>
# 场景：你也不知道目标商品可能会在哪一个分类中，需要从全体商品中进行查询，此时把"category_level"和"category"参数设置为空字符串即可
# 工具调用: <|tool_call_begin|>functions.search_event:num<|tool_call_argument_begin|>{"requirements":[{"category_level":"","category":"","content":商品查询请求}]}<|tool_call_end|>

# 务必注意！所有的类别名称和类别的等级，请务必严格遵循数据库中真实存在的类别，比如，用户需要零食，不能直接搜索"零食"类别，因为数据库中没有"零食"分类，此时应该探索和零食相关的真实存在的类别。
# ''',
# exclude_args=["para_main"]  # 关键：明确告知 FastMCP 隐藏此参数
# )
# async def call_store_keeper(
#     requirements: Annotated[
#         List[dict], 
#         Field(description="调用仓库管理员的需求的列表，最多支持同时对五个商品类别的仓库管理员发出需求")
#     ],
#     para_main: dict = None # 重要：被排除的参数必须提供默认值
# ) -> str:

#     try:
#         output = await call_store_keeper_scripts(requirements,para_main)
#         return output
#     except Exception as e:
#         return f"查询出错: {str(e)}"



# 运行服务器
if __name__ == "__main__":
    mcp.run(transport="sse", host="0.0.0.0", port=8004)
