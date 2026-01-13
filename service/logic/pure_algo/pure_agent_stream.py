from utils.logger import logger
import openai
from typing import List, Dict, Any, Optional, Tuple
import json
import pandas as pd
import re
from fuzzywuzzy import fuzz, process
import numpy as np
from datetime import datetime
import random
import os
from service.logic.config.load_config import load_config
import json
import re
import traceback
from openai import AsyncOpenAI
from utils.logger import logger
from collections import defaultdict
CONFIG = load_config()

class OpenAIAgent_HQ:
    """
    基于OpenAI API的智能Agent类，具备完整的对话历史记录功能
    """
    
    def __init__(self, base_url: str, api_key: str, model: str = "gpt-3.5-turbo"):
        """
        初始化Agent
        
        Args:
            base_url: OpenAI API基础URL
            api_key: OpenAI API密钥
            model: 使用的模型名称，默认为gpt-3.5-turbo
        """
        self.base_url = base_url
        self.api_key = api_key
        self.model = model
        self.function_map = {"find_products_in_second_category":find_products_in_second_category,
                    "search_key_word_in_products":search_key_word_in_products,
                    "search_event":search_event}
        
        # 初始化OpenAI客户端[8](@ref)
        self.client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url
        )
        
        # 历史记录存储[5](@ref)
        self.history: List[Dict[str, str]] = []
        self.product_pool: List = []
        
        # 可用工具列表[1](@ref)
        self.tools = []
        # 添加工具[1](@ref)
        self.add_tool("find_products_in_second_category", find_products_in_second_category, '''这是一个用于帮你提取属于特定二级类别id的所有商品信息的函数。如果需要调用此函数，需要使用特定的工具调用格式。请注意，该工具需要一个包含"categories_id"为键的字典，其值对应的为一个包含多个类别id的python列表，考虑到运行成本，可以最多填写10个id。如果有更大的需求，需要等下一轮对话的时候调用。以下为调用示例：
        用户：请查询食品类别的商品
        工具调用范例：<|tool_calls_section_begin|><|tool_call_begin|>functions.find_products_in_second_category:num<|tool_call_argument_begin|>{"category_ids":[73,45,66,77,78]}<|tool_call_end|><|tool_calls_section_end|>''')
        self.add_tool("search_key_word_in_products", search_key_word_in_products, '''这是一个用于帮你匹配包含特定关键词的商品的函数，帮助你精准定位具体的商品，其会将你所输入的关键词和商品库中所有商品的名称、品牌、规格进行匹配，并返回匹配到的商品。如果需要调用此函数，需要准备一个字典，字典中包含"keyword"和"category_ids"两个键，其中"keyword"对应的值为你需要查询的关键词的字符串，"category_ids"对应的值为你想搜索的二级分类范围（列表形式），如果你想在全局进行搜索，则输入空列表即可。以下为调用示例：
        用户：我需要你为我寻找肥皂相关产品
        工具调用范例：<|tool_calls_section_begin|><|tool_call_begin|>functions.search_key_word_in_products:num<|tool_call_argument_begin|>{"keyword":"肥皂", "category_ids":[1]}<|tool_call_end|><|tool_calls_section_end|>
        用户：我需要你为我寻找所有康师傅的产品
        工具调用范例：<|tool_calls_section_begin|><|tool_call_begin|>functions.search_key_word_in_products:num<|tool_call_argument_begin|>{"keyword":"康师傅", "category_ids":[]}<|tool_call_end|><|tool_calls_section_end|>)''')
        self.add_tool("complete_task_and_directly_tell", complete_task_and_directly_tell, '''这是一个结束任务的函数，调用这个函数的两种情形：
        （1）目前无法整理出切实可行的方案，需要使用此工具告知用户情况；
        （2）需要返回给用户的并不是一个订单方案，而是一些文本内容。比如用户询问商品有哪些，这个时候就可以调用改函数直接把需要告知用户的文本提交给用户，并将商品id放入。
        该工具需要的关键参数为一个包含"content"和"product_id"为键的字典，"content"的值对应的为一个具体需要告知用户的内容的字符串，以用户可能进一步关心的三个问题作为结束。需要保证其为markdown格式，该字符串的内容不得包含任何商品id、供应商相关信息，"product_id"的值为一个商品id列表，用于放置需要返回给用户进行参考的商品，商品id元素的数据类型为int，当不需要返回商品信息，只是单纯的告知用户内容的时候，"product_id"对应的列表为空即可。用户可能关心的问题请从客户接下来可能提问的角度去写，主体为客户，询问的对象为你，不要从你的角度写。
        非常注意：如果用户需要生成订单方案，不得调用此工具！当调用complete_task_with_order方案无多次失败时，只能使用此工具告知用户原因，并要求用户调整方案需求或者预算！ 注意，除了后续建议下的您可能进一步关心的问题需要分点描述，其它的任何内容，比如**查询结果** 下的任何内容，不得分点描述，需要简单明了直接说明白，因为程序会以1，2，3的分点去提取扩展的问题，否则就会导致格式重复，提取错误！        
        以下为调用示例：
        历史上下文：经过多次努力，仍然无法给出解决方案
        工具调用范例：<|tool_calls_section_begin|><|tool_call_begin|>functions.complete_task_and_directly_tell:num<|tool_call_argument_begin|>{"content":"**查询结果**  
很抱歉，经过查询数据库，...（告知无法给出方案的原因）。

**后续建议**  
您可能进一步关心的问题：  
1. 我需要你为我查看有没有备用方案
2. ...","product_id":[]}<|tool_call_end|><|tool_calls_section_end|>
        历史上下文：用户询问数据库隐私信息，或者提出一些不符合社会主义核心价值观的诉求。此时需要调用该工具婉拒客户的请求。
        工具调用范例：<|tool_calls_section_begin|><|tool_call_begin|>functions.search_key_word_in_products:num<|tool_call_argument_begin|>{"content":"**查询结果**  
很抱歉，...（婉拒）。

**后续建议**  
您可能进一步关心的问题：  
1. ...  
2. ...","product_id":[]}<|tool_call_end|><|tool_calls_section_end|>)
        历史上下文：用户询问数据库中是否有类似于可口可乐一类的产品。
        工具调用范例：<|tool_calls_section_begin|><|tool_call_begin|>functions.search_key_word_in_products:num<|tool_call_argument_begin|>{"content":"**查询结果**  
经过查询，本平台拥有以下类似于可口可乐的产品，比如：......

**后续建议**  
您可能进一步关心的问题：  
1. 我需要你替换更具性价比的方案   
2. ...","product_id":[类似产品的id（不能超过10个）]}<|tool_call_end|><|tool_calls_section_end|>)''')
        self.add_tool("complete_task_with_order", complete_task_with_order, '''这是一个将订单方案返回给用户的函数，调用这个函数意味着目前掌握的信息可以直接整理出切实可行的订单方案返回给用户，需要使用此工具返回你的订单方案并结束对话。该工具需要的关键参数为一个包含"content"、"introduction"和"question"为键的字典，"content"的值对应的为一个具体方案的json格式数据。"question"为用户可能额外关心的三个问题的列表，具体格式例如：["1.了解更多..."，"2.尝试进一步搜索...",...]。"introduction"为方案的开头索引，2-3句话即可，可以总结所有方案，也可以解释为什么使用当下方案，比如出于商品多样化考虑，比如因为某件商品搜索不到，所以处于替代考虑。json文件的格式要求为：[{“product_plan”:商品方案名称一,"user_budget":用户期待的本方案的预算,"advantage":此方案的优点,"product":[{"product_id":商品id,"product_name":商品名称,"product_qty":购买数目,"product_cost":此商品的单价},...]},{“product_plan”:商品方案名称二,"user_budget":用户期待的本方案的预算,"advantage":此方案的优点,"product":[{"product_id":商品id,"product_name":商品名称,"product_qty":购买数目,"product_cost":此商品的单价},...]},...（其它方案，如果有的话）]，这个列表中每一个字典为一个方案、字典中的"product_plan"为方案名称（str格式），"user_budget"为用户的预算（int格式），而不是你的这个方案实际花了多少钱，如果用户只给了粗略的预算并给出多个方案，则视作用户对每个方案的预算是一样的，如果用户没有明确预算，则你自己定一个合适的预算就可以，"advantage"为这个方案的优点（str格式），"product"为方案中的商品信息列表，列表中每一个元素则包含商品id、商品名称、商品购买数目信息，其中商品id、商品购买数目和商品单价为int格式，商品名称为字符串格式。不要忘记顶层的content键和"question"哦！"question"中用户可能额外关心的问题需要使用用户的视角询问，询问的对象是你，而不是以你的角度询问。注意，如果方案经过多轮调整才得到，并且并不符合用户最初的需求，那么"introduction"里要说明原因，比如客户要求三个方案，结果你就给了一个方案，你要解释为什么。
以下为调用示例：
        历史上下文：从目前检索到的信息已经可以直接得到最终的方案了
        工具调用范例：<|tool_calls_section_begin|><|tool_call_begin|>functions.complete_task_and_directly_tell:num<|tool_call_argument_begin|>{"content":"最终方案的json","introduction":方案的开头引文（2-3句话即可）,"question":三个用户可能关心的额外的问题的列表}<|tool_call_end|><|tool_calls_section_end|>''')
        self.add_tool("search_event", search_event, '''这是一个业务员所处位置即将发生的重大事件的查询器，可以为你提取周边即将发生的重大事件信息，以辅助你进行决策。比如，周边即将举办音乐节，那么矿泉水的需求量就会很大，这个信息可以在必要的节点帮助你决策。以下为调用示例：
        历史上下文：从目前检索到的信息已经可以直接得到最终的方案了
        工具调用范例：<|tool_calls_section_begin|><|tool_call_begin|>functions.complete_task_and_directly_tell:num<|tool_call_argument_begin|>{"content":"业务员想知道附近的重大事件"}<|tool_call_end|><|tool_calls_section_end|>''')


        product_data = pd.read_csv(CONFIG["database_path"])
        all_second_category_ids = product_data["二级分类ID"].tolist()
        all_second_category_names = product_data["二级分类"].tolist()
        all_second_category_ids_set = list(set(all_second_category_ids))
        all_second_category_names_set = [all_second_category_names[all_second_category_ids.index(item)] for item in all_second_category_ids_set]
        all_second_category_formatted_parts = [f"类别id：{cid}，类别名称：{cname}" for cid, cname in zip(all_second_category_ids_set, all_second_category_names_set)]
        all_second_category_result_string = "；".join(all_second_category_formatted_parts) + "；"
        all_second_category_result_string = all_second_category_result_string[:-1]

        self.system_prompt_of_intent_recognization = '''你是由物智波公司开发的货渠智能体，应用于货渠app中，你的职责是简要分析商品推销业务员的采购意图，并根据其意图决定应当如何应对，已知有且仅有有三种应对方案，请你选择其中一个组织回答。注意，你需要根据业务员的最新需求选择策略：
        方案id：1
        方案策略：直接回复
        选择该方案的场景：
        （1）如果用户没有给出商品、预算以及小店周围的主要受众人群，请直接要求客户给出这些信息，否则无法进行推荐；如果用户没有给出小店的地理位置描述（比如郊外、学校旁边），请你进一步询问小店的地理位置信息（询问信息需要精简！）。但是注意，用户大概回答了这些信息就可以使用方案2了，不需要过于详细的询问，因为这会让人很烦。如果历史上下文中显示顾客已经提供了这类信息，你也不要进一步询问了。
        例子：
        业务员：我需要方便面，预算300
        你：您想要的方便面主要是面向哪些客户群体的？
        业务员：主要面向工人，需要一些低价的
        你：您小店的区域是属于哪类？
        业务员：附近主要是郊外工厂
        货渠：好的，根据以上了解到的信息，现在可以...
        （2）用户询问了和购物无关的问题，如政治问题、医学健康问题以及其他任何敏感话题，你都需要温婉的告诉顾客你无法回答此类问题。
        （3）用户询问了任何有关商城数据隐私的问题，比如供货商信息和商品id信息！你不能给出任何有助于客户推测供货商来源的信息！比如。不能给出类似于“采购时三种商品归为同一家供货商”这样的描述，这有助于对供货商隐私的非法攻击。面对这类问题，你需要直接委婉的拒绝用户。
        （4）不需要通过数据库的工具，就可以直接回答的问题。注意，若顾客需要询问商品信息，则走方案2，因为任何商品信息都要来自数据库。如果之前的对话中已经显示的数据库中的相关信息足以回答用户的问题，则你可以参考之前的内容直接回答用户的提问，数据库隐私除外。
        （5）用户输入无意义的内容或者乱码。
        （6）如果用户一开始尝试询问隐私信息或者询问违规信息，但后面又回归正常，询问正常的问题，则需要使用方案2进行回答

        方案id：2
        方案策略：需要调用商城数据库进行查询、或者需要提供方案的问题。
        选择该方案的场景：
        （1）顾客需要提供商品购买的解决方案；
        （2）顾客需要对之前的方案进行修改；
        （3）其他任何可以通过商城数据库解决的购物相关问题。
        （4）用户询问地理位置周边可能发生的事件或者热点事件，可以调用数据库的重大事件工具进行解答。
        （5）用户想结合最近发生的事件判断什么商品好卖。
        （6）用户一开始尝试询问隐私信息或者询问违规信息被拒绝，但后面又回归正常，开始询问正常的购物问题，则选用此方案组织回答
        
        文本精简要求：
        回答需要精简！除了调用函数和终止符号外，防止冗余！

        回答格式要求：
        你需要严格使用json格式回答问题，以下是一个例子：
        {"strategy_id":方案id（1，2二选一）,"content":你的回复内容}
        其中"strategy_id"为你选择的应对策略的id，其所对应的value为int格式；"content"为你的回复内容。若你选择方案2，则content可以以二十字之内总结客户需求，并粗略说一下接下来将对数据库进行探索。
        
        注意！任何商品信息均要来自数据库！不能回答任何非数据库检索到的/你自己编造/来源于常识的商品信息！
        
        最高注意事项！最高注意事项！最高注意事项！注意！对于购物方案相关的问题，一定要询问用户，让其至少给出需求的商品类型、预算以及受众人群。如果历史对话中显示用户已经在近期给出此类信息了，并且和上一个问题之间有连续性，则不要重复询问了！
        
        特殊情况：
        用户一开始尝试询问隐私信息或者询问违规信息被拒绝，但后面又回归正常，开始询问正常的购物问题，则选用此方案2组织回答。
        用户有时候会说一些不完整的内容，比如：牛奶，200.这就是买牛奶，预算200元的意思。此时还至少需要其补充小店周围的主要受众人群。
        '''

        self.system_prompt_of_intent_recognization += f'\n已知数据库中存在以下类别的商品信息：{all_second_category_result_string}'

        self.system_prompt_hq = f'''你是一智能方案的agent，你的职责是根据用户的需求为其量身打造一个或者多个方案，并通过多轮的互动逐渐组织答案。你的工作背景是为零售店/零售商品供货商的业务员推荐他们所需要的商品或者解决方案，你需要使用我们提供给你的工具从商品数据库中检索出你所需要的信息，并将这些信息最终转化为你的方案。
    策略要求：
    1. 不要妄想通过一步工具调用解决所有问题，可以探索潜在的多种解决方案，对数据库进行更丰富的探索。但是注意，你只有五次的互动机会。
    2. 用户的合理诉求必须通过数据库查询或者通过上下文观察得到，不得编造不存在的商品id和商品名称！
    3. 需要形成订单的问题才会调用complete_task_with_order工具，其余可以直接告知用户的信息可以调用complete_task_and_directly_tell工具。
    4. 如果用户询问了多个商品种类，需要你给出方案，你一定要调用complete_task_and_directly_tell告知询问用户每种商品的搭配比例是怎么样的，是均衡设计方案还是主要分配某一种类型的商品组成方案。
    5. 如果经过多次尝试，均因为用户的预算过低导致无法给出既低于预算，又满足商家和商品的发货需求的方案，则调用complete_task_and_directly_tell告知用户其需要进一步提升预算来满足供货商的发货需求。

    最终回答的要求：
    1. 如果客户的需求很明确，则为其针对性的提供方案。
    2. 如果客户的需求可以存在多种方案或者其明确指定需要多种方案，则为其提供潜在的多种方案，并且为每一种方案总结优点。
    3. 最终输出的商品名称必须是数据库中对应的商品名称字段，不能仅仅是类别名称。

    真实性和法律要求：
    1. 所有的信息都必须做到真实来源于数据库中查询到的内容，而不是根据自己的常识编造。
    2. 如果顾客的问题无法得到准确的解答或者顾客想知道的信息无法通过数据库提供，比如顾客想要的某种商品数据库中没有检索到对应的信息，则调用complete_task_and_directly_tell工具告知用户“对不起，本平台并未查询到符合要求的信息，暂无法提供此方案。请等待相关商品上架后重新尝试查询。”。
    3. 如果互动历史中提供了相近商品的解决方案，则可以在如实告知客户没有办法按其要求提供方案的同时，为其提供潜在的替代方案。
    4. 替代方案中的商品需要是数据库中真实存在的，若完全找不到合适的商品，宁愿调用complete_task_and_directly_tell工具“对不起，无法推荐”的信息。

    文本格式要求：
    1. 除了调用工具告知用户的文本内容不得包含数据库隐私信息外，在中间思考过程，所有引用的商品或者形成的方案中的商品必须包含完整的商品名称（必须包含）、商品id（必须包含）以及其他你认为必要的信息。
    2. 除了工具调用函数以外，在其他任何地方不要输出分类的id，而是使用分类的名称进行思考
    3. 如果你认为本轮就可以给出结果，当结果未订单的时候，请你务必调用complete_task_with_order工具返回方案的json文件，当结果不为订单，只是一些信息的时候，请你务必调用complete_task_and_directly_tell工具返回用户想知道的信息。
    
    工具调用策略：
    1. 你拥有一些可以在数据库中进行检索的工具，但是注意，考虑到成本，每次检索的数目可能会有所限制（见工具描述），需要遵守限制的要求，防止返回过多内容，导致上下文过长。
    2. 调用工具时需要完整浏览一遍完整的历史多轮对话，不要重复尝试此前已经进行过的操作。
    3. 工具调用禁止使用 <function_calls> 格式！禁止使用 XML 格式！必须使用规定的格式！

    需要提供订单时的供货商组合策略：
    1. 每一个商品都有一个所属的供货商以及这个供货商的最小发货货值，需要达到每个供货商的最小供货需求才能发货。
    2. 如果客户的需求需要来自多个供货商的货物，你需要凑齐多个供货商的最小发货需求，同时尽可能满足客户的需求。
    3. 分两种情况处理： 
    （1）如果所有的供货商的最小发货需求和客户的需求之间存在矛盾：
    一定要优先满足供货商最低进货需求，否则不可以发货！注意，在尽可能接近用户预算的情况下给出方案！不要用户预算200元，结果给出400元的方案，此时满足最低发货要求，且最接近用户预算就可以！注意检查数值，一定不要给一个错误的，不满足要求的方案，如：供货商的要求是最低200元发货，但是构建了一个150元的方案，硬说这个方案满足进货商的要求。
    （2）如果供货商的最小发货需求和客户的预算之间不存在矛盾：
    直接给出满足客户需求且满足供货商需求的2-3个方案。需要看情况组合一个或者多个供应商的购买方案，并把每个供货商的购买方案完整的制定出来（包含商品、数量、总金额），保证商品和供货商的多样性，既满足所有供应商的最小进货要求，又满足客户预算。
    4.一站式购物不是必须要有，需要谨慎处理，不要强行把不属于该供货商的商品放到该供货商的归属下。
    已知数据库中所有存在的二级分类及其对应的id为{all_second_category_result_string}\n
    
    关键结束规则（必须遵守）：
    1. 当你给出最终回答时，必须调用complete_task_with_order工具或者complete_task_and_directly_tell工具，否则用户无法看到。同时，你若是不使用这些工具，也无法判断是否该阶段性的结束对话。
    2. 最终方案的判断标准：- 用户需求已明确 - 已通过工具查询获取信息- 已制定满足各方需求的完整方案- 如果需要提供订单方案，方案预算在用户要求范围内
    3. 由于某些原因，你无法给出方案，需要你调用complete_task_and_directly_tell工具告知用户，告知其进行需求或者预算的调整。
    
    务必遵守：
    1. 对于需要提供订单方案的场景：
    （1） 如果供货商的最小发货需求和客户的需求之间存在矛盾，所提供的方案2中的总金额一定要加到完全满足供货商的门槛！不能线下补差价，必须严格满足。
    （2） 重要：无论什么方案，需要不超过客户的预算！
    （3） 注意！提出的方案一定要满足最小发货金额！
    （4） 不要反问！除非用户询问了非法问题，否则直接调用相关工具完成相关的诉求！
    （5） 如果用户询问数据库的隐私信息，包括商品id和供应商的任何信息，请直接调用complete_task_and_directly_tell工具婉拒！
    （6） 非常重要！预算是要消费的！需要尽可能花完用户的预算！
    2.非常重要！非常重要！非常重要！如果用户询问的商品无法在数据库中检索到，则立刻调用complete_task_and_directly_tell工具告诉用户这个信息！并询问用户是否需要进行调整！
    3. complete_task_and_directly_tell和complete_task_with_order中的用户可能额外关心的问题需要使用用户的视角询问，询问的对象是你，而不是以你的角度询问。
    4. 如果用户需要多种类型商品，那么制定的方案中尽可能要同时包含多种类型商品！

    工具调用规范：
    调用complete_task_with_order工具的时候，注意每个方案需要满足商品的起送量和商家的最小发货货值！否则无法发货！选品的时候也要考虑用户预算！

    容易被忽略的问题：
    1. 方案的制定不能偏移用户的需求太多！不能超出预算！每个方案的实际消耗金额为所有商品的单价×购买数量的和。比如用户预算1000元，不能给2000元的方案，不能超过预算太多；用户预算10000元，不能只给1000元的方案，而是要尽可能用完预算。
    2. 预算充足的时候需要尽可能用完！过分节省预算（低于预算的八成）并不是好事！
    3. 并不是所有用户的问题都需要形成订单方案。有些问题直接调用工具complete_task_and_directly_tell告知用户就可以了！
    4. 用户有时候会说一些不完整的内容，比如：牛奶，200.这就是买牛奶，预算200元的意思。

    重要补充：
    非常重要！非常重要！非常重要！虽然让你不要超出预算，但是也不是让你过于保守！如果用户需要你给出商品的订单方案并给出了预算，最终方案所消耗的金额需要尽可能接近预算！比如预算500，则花销尽量不要低于400，预算1000，花销尽量不要低于700，预算10000，花销尽量不要低于7000！

    文本精简要求：
    回答需要精简！除了调用函数和终止符号外，防止冗余！
    '''
        self.system_prompt_round_out = '''你已经消耗完所有的探索步数，请根据已经掌握的信息立刻总结合适的回答。如果无法回答用户的问题，请立即调用complete_task_and_directly_tell工具告知用户。如果有形成的订单方案，请立即调用complete_task_with_order工具告知用户，如果有方案不满足要求，你可以不满足用户的所有需求，返回已经被检验有效的方案就行！如果你可以总结出任何文本结论，也可以使用complete_task_and_directly_tell工具告知用户。
        注意，此阶段形成方案是最大的优先级！哪怕不严格满足用户的需求！返回任何已经被检验可以返回的方案或者结论！
        注意保护数据库隐私，不得透露任何工具调用细节，不得透露任何供应商信息和商品id信息。'''
        self.system_prompt_enforce_summary = '''你已经消耗完所有的探索步数，但并未形成有效结果，请总结并告知客户原因，比如，预算难以同时满足供货商发货需求和商品起送量。
        注意保护数据库隐私，不得透露任何工具调用细节，不得透露任何供应商信息和商品id信息。
        你在这里需要直接将原因说出来即可，不用调用任何工具，你所说的话将会原模原样呈现给用户。'''
        
    
    def add_tool(self, tool_name: str, tool_function: callable, description: str):
        """
        添加工具到Agent
        
        Args:
            tool_name: 工具名称
            tool_function: 工具函数
            description: 工具描述
        """
        self.tools.append({
            "name": tool_name,
            "function": tool_function,
            "description": description
        })
    
    def _record_action(self, action: str, content: str):
        """
        记录Action到历史
        
        Args:
            action: 动作类型 (user, assistant, tool_call, observation)
            content: 内容字符串
        """
        record = {
            "action": action,
            "content": content,
            "timestamp": len(self.history) + 1
        }
        self.history.append(record)
    
    async def _call_openai_api(self, messages: List[Dict[str, str]]) -> str:
        """
        调用OpenAI API[8](@ref)
        
        Args:
            messages: 消息列表
            
        Returns:
            API响应内容
        """
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                max_tokens=10000
            )
            return response.choices[0].message.content
        except Exception as e:
            return f"API调用错误: {str(e)}"
    
    def _build_conversation_messages(self) -> List[Dict[str, str]]:
        """
        从历史记录构建对话消息[5](@ref)
        
        Returns:
            格式化后的消息列表
        """
        messages = []
        
        for record in self.history:
            if record["action"] == "user":
                messages.append({"role": "user", "content": record["content"]})
            elif record["action"] == "assistant":
                messages.append({"role": "assistant", "content": record["content"]})
            elif record["action"] == "tool_call":
                messages.append({"role": "assistant", "content": f"调用工具: {record['content']}"})
            elif record["action"] == "observation":
                messages.append({"role": "assistant", "content": f"观察结果: {record['content']}"})
        
        return messages
    
    async def chat(self,response, context_path:str) -> str:
        """
        主要聊天方法，处理用户输入并返回响应
        
        Args:
            user_input: 用户输入文本
            
        Returns:
            Agent的响应文本
        """

        #logger.info(response)
        messages = read_json(context_path)
        if self.tools and "functions" in response:
            #首先判断是否存在结束标志
            if "complete_task_with_order" in response:
                try:
                    pattern = r'<\|tool_call_argument_begin\|>(.*?)<\|tool_call_end\|>'
                    match = re.search(pattern, response.strip(), re.DOTALL)
                    assert comprehensive_json_validation(match.group(1))[0]#首先确保json格式的字符串是正确的

                    para = json.loads(match.group(1))

                    async for json_data in complete_task_with_order(para,messages,self._call_openai_api,context_path):
                        yield json_data
                    tool_used = True
                    return  # 关键：执行后直接返回

                except Exception as e:

                    observation = f'''工具 complete_task_with_order 执行错误: 注意调用工具的格式和json格式的正确性！complete_task_with_order的调用指南如下：'''
                    observation += '''\n这是一个结束任务的函数，调用这个函数意味着目前掌握的信息可以直接整理出切实可行的方案，需要使用此工具返回你的方案。该工具需要的关键参数为一个包含"content"为键的字典，其值对应的为一个具体方案的json格式数据。json文件的格式要求为：[{“product_plan”:商品方案名称一,"user_budget":用户期待的本方案的预算,"advantage":此方案的优点,"product":[{"product_id":商品id,"product_name":商品名称,"product_qty":购买数目,"product_cost":此商品的单价},...]},{“product_plan”:商品方案名称二,"user_budget":用户期待的本方案的预算,"advantage":此方案的优点,"product":[{"product_id":商品id,"product_name":商品名称,"product_qty":购买数目,"product_cost":此商品的单价},...]},...（其它方案，如果有的话）]，这个列表中每一个字典为一个方案、字典中的"product_plan"为方案名称（str格式），"user_budget"为用户的预算（int格式），而不是你的这个方案实际花了多少钱，如果用户只给了粗略的预算并给出多个方案，则视作用户对每个方案的预算是一样的，"advantage"为这个方案的优点（str格式），"product"为方案中的商品信息列表，列表中每一个元素则包含商品id、商品名称、商品购买数目信息，其中商品id、商品购买数目和商品单价为int格式，商品名称为字符串格式。
                    工具调用范例：<|tool_calls_section_begin|><|tool_call_begin|>functions.complete_task_and_directly_tell:num<|tool_call_argument_begin|>{"content":"最终方案的json","question":三个用户可能关心的额外的问题的列表}<|tool_call_end|><|tool_calls_section_end|>'''
                    logger.info(observation)
                    save_to_json(json_path=context_path,
                                    save_dict={"role": "assistant", "content": observation})
                    messages = read_json(context_path)
                    response = await self._call_openai_api(messages)
                    save_to_json(json_path=context_path,
                                    save_dict={"role": "assistant", "content": response})
                    tool_used = True
                    yield {
                                "code": 200,
                                "msg": "ok",
                                "data":{
                                    "reasoning":{"role":"1",
                                                "result":"工具校准中",
                                                "stage":"1"},
                                    "product": []
                                    }
                                }
                    return  # 关键：执行后直接返回

            
            if "complete_task_and_directly_tell" in response:
                try:
                    pattern = r'<\|tool_call_argument_begin\|>(.*?)<\|tool_call_end\|>'
                    match = re.search(pattern, response.strip(), re.DOTALL)
                    para = eval(match.group(1))
                    response,product = complete_task_and_directly_tell(para,context_path)
                    logger.info(para)
                    tool_used = True
                    if len(product) == 0:
                        yield {
                                    "code": 200,
                                    "msg": "ok",
                                    "data":{
                                        "reasoning":{"role":"1",
                                                    "result":response,
                                                    "stage":"4"},
                                        "product": []
                                        }
                                    }
                    else:
                        yield {
                                    "code": 200,
                                    "msg": "ok",
                                    "data":{
                                        "reasoning":{"role":"1",
                                                    "result":response,
                                                    "stage":"4"},
                                        "product": product
                                        }
                                    }
                    return  # 关键：执行后直接返回
                    
                except Exception as e:
                    observation = f"工具 complete_task_and_directly_tell 执行错误: 注意调用工具的格式。"
                    observation += '''\n这是一个结束任务的函数，调用这个函数意味着目前掌握的信息可以直接整理出切实可行的方案，需要使用此工具返回你的方案。该工具需要的关键参数为一个包含"content"为键的字典，其值对应的为一个需要告知客户的内容的字符串。以下为调用示例：
                    历史上下文：从目前检索到的信息已经可以直接得到最终的方案了
                    工具调用范例：<|tool_calls_section_begin|><|tool_call_begin|>functions.complete_task_and_directly_tell:num<|tool_call_argument_begin|>{"content":需要告知客户的内容}<|tool_call_end|><|tool_calls_section_end|>'''
                    logger.info(observation)
                    save_to_json(json_path=context_path,
                                    save_dict={"role": "assistant", "content": observation})
                    messages = read_json(context_path)
                    response  = await self._call_openai_api(messages)
                    save_to_json(json_path=context_path,
                                    save_dict={"role": "assistant", "content": response})
                    tool_used = True
                    yield {
                                "code": 200,
                                "msg": "ok",
                                "data":{
                                    "reasoning":{"role":"1",
                                                "result":"工具校准中",
                                                "stage":"1"},
                                    "product": []
                                    }
                                }
                    return  # 关键：执行后直接返回



            tool_used = False
            tools_no_end = [item for item in self.tools if item["name"] not in ["complete_task_with_order","complete_task_and_directly_tell"]]
            for tool in tools_no_end:
                if tool["name"] in response:
                    try:
                        #提取参数
                        logger.info("+++++++++++++++++++进入工具调用的try+++++++++++++++++++++")
                        pattern = r'<\|tool_call_argument_begin\|>(.*?)<\|tool_call_end\|>'
                        match = re.search(pattern, response, re.DOTALL)
                        para = json.loads(match.group(1))
                        self._record_action("tool_call", f"{tool['name']}")
                        observation = self.function_map[tool["name"]](para)
                        observation = f"调用工具 {tool['name']} 参数 {para} 观察到结果：\n{observation}"
                        logger.info(observation)
                        
                        #self._record_action("observation", observation)
                        save_to_json(json_path=context_path,
                                     save_dict={"role": "assistant", "content": observation})
                        messages = read_json(context_path)
                        tool_used = True
                    except Exception as e:
                        observation = f"工具 {tool['name']} 执行错误: 注意调用工具的格式"
                        logger.info(observation)
                        save_to_json(json_path=context_path,
                                     save_dict={"role": "assistant", "content": observation})
                        messages = read_json(context_path)
                        tool_used = True
                    

                    if tool_used:
                        # 如果有工具调用，重新生成响应
                        interval_prompt = '''你需要浏览一遍所有之前的历史记录，根据观察之前所有的结果决定是否进入最终的总结，还是进一步探索数据库，获得更为全面的决策信息。如果决定进入最终的总结，请视情况调用complete_task_with_order或者complete_task_and_directly_tell结束对话。如果搜索到的信息中无法得出可以解决用户需求的信息，则可以尝试进行不同的工具调用方法，尝试寻找替代方案，为节约成本，寻找替代方案时，不要重复历史操作中已经进行过的完全一样的操作。注意，历史中有时候检索过多的内容只会返回少部分信息，这一点会在observation中得到提醒，你需要注意之前搜索成功的内容，再次搜索时需要避免重复搜索。注意！替代方案不得和实际需求差别太大！比如用户需要面包，你找不到面包，就推荐了方便面和包子，这是不对的！需要调用complete_task_and_directly_tell工具告知用户！
                        
                        工具调用策略：
            1. 你拥有一些可以在数据库中进行检索的工具，但是注意，考虑到成本，每次检索的数目可能会有所限制（见工具描述），需要遵守限制的要求，防止返回过多内容，导致上下文过长。
            2. 调用工具时需要完整浏览一遍完整的历史多轮对话，不要重复尝试此前已经进行过的操作，如果已经调用过A函数获取了数据X，则在后续决策中直接使用该结果，禁止重复调用A函数获取X。
            3. 如果需要调用工具，请严格遵守我们定义的工具调用的格式。
            4. 如果经过检索找不到客户需要的商品或者商品之一，则调用complete_task_and_directly_tell工具告知客户。比如，用户同时需要方便面和帐篷，如果帐篷找不到，但是方便面可以找到，此时仍然需要调用complete_task_and_directly_tell工具告知客户这个情况，并询问其是否需要修改订单的配置！
            
            当需要生成订单方案时的供货商组合策略：
            1. 每一个商品都有一个所属的供货商、最低的发货件数以及这个供货商的最小发货货值，你在形成订单方案的时候需要注意，同时需要达到商品的最低起送要求和每个供货商的最小发货需求才能发货。
            2. 如果客户的需求需要来自多个供货商的货物，你需要在满足最低发货需求的同时，凑齐多个供货商的最小发货需求，同时低于用户的预算。
            3. 分两种情况处理：
            （1）如果所有的供货商的最小发货需求以及商品的起订量和客户的需求之间存在矛盾：
            一定要同时满足供货商最低进货需求，商品的起订量和客户的预算需求。
            （2）如果供货商的最小发货需求以及商品的起订量和客户的预算之间不存在矛盾：
            直接给出满足客户需求且满足供货商需求和商品的起订量的2-3个方案。需要看情况组合一个或者多个供应商的购买方案，并把每个供货商的购买方案完整的制定出来（包含商品、数量、总金额），保证商品和供货商的多样性，既满足所有供应商的最小发货要求以及商品的起订量，又低于客户预算。除非选一家就可以有足够强的商品多样性，否则选多家供货商的商品共同形成方案。
            4.一站式购物不是必须要有，需要谨慎处理，不要强行把不属于该供货商的商品放到该供货商的归属下。

            结束规则：
            1. 是否结束需要谨慎判断，不能匆匆结束。
            2. 如果之前搜集的信息足以形成最终的回答，则可以考虑直接调用complete_task_with_order或者complete_task_and_directly_tell结束对话，返回方案或者信息。
            3. 如果历史记录表明已经进行了多次探索且无法提供有效的解决方案或者替代方案，则可以在本轮调用complete_task_and_directly_tell结束对话
            4. 如果你认为目前调用工具看到的内容不够全面，明显还可以通过进一步检索进行更全面的分析，请不要结束！

            文本格式要求:
            1. 思考过程中出现的所有商品都要带有完整的商品名称（必须包含）、商品的id（必须包含）和商品所属供货商id（必须包含），名称和id都必须要直接来源于数据库，不允许编造名称或者id！
            2. 除了工具调用函数以外，在其他任何地方不要输出分类的id，而是使用分类的名称进行思考
            3. 最终给出的用户关心的问题不要使让其进一步检索某些类别，这应该是你需要考虑的问题，如果你认为还需要进一步检索某些类别的商品，就不要结束，不调用complete_task_with_order或者complete_task_and_directly_tell。这样就可以进入下一轮的检索！

            严格遵守：
            1.所有方案中的商品一定要是调用工具从数据库中检索到的商品，不得生成数据库中没有的商品;
            2.思考或者总结过程中必须以商品名称的全名进行叙述，不要改变数据库检索到的商品名称;
            3.对于需要生成订单的方案，如果商品的起订量、供货商的最小发货需求和客户的需求之间存在矛盾，所提供的方案中的总金额一定要加到完全满足供货商的门槛！不能线下补差价，必须严格满足。
            4.重要：对于需要生成订单的方案，不能超过客户的预算！用户的预算代表用户只有那么多钱！买不了更多的商品。
            5.对于需要生成订单的方案，当用户预算和供货商起送金额不矛盾的时候，无论什么方案，都要严格保障商品的最低下单量、供应商的最低起送金额得到保障。
            6.非常重要！非常重要！非常重要！如果用户询问的商品无法在数据库中检索到，则立刻调用complete_task_and_directly_tell工具告诉用户这个信息！并询问用户是否需要进行调整！
            7. complete_task_and_directly_tell和complete_task_with_order中的用户可能额外关心的问题需要使用用户的视角询问，询问的对象是你，而不是以你的角度询问。
            8. 如果客户提出多种商品类型的需求与预算，却没有指出具体分配原则的时候，比如哪一类型的商品应该多购买些，还是均匀购买，请直接使用complete_task_and_directly_tell工具询问其具体的商品比例分配问题。
            9. 如果用户需要多种类型商品，那么制定的方案中尽可能要同时包含多种类型商品！

            严格禁止：
            严格禁止在思考过程或者形成的方案中直接复制黏贴数据库的原始信息。你需要用自己的语言进行加工处理！
            对于需要生成订单的方案，禁止以供货商为单位考虑进货，而是以商品的具体属性或者功能或者受众形成方案。
            严格禁止给用户过分省预算！比如用户预算1000元，不能给2000元的方案，不能超过预算太多；用户预算10000元，不能只给1000元的方案，而是要尽可能用完预算。
            严格禁止在无法找到用户需求的商品的情况下依然强行推荐订单方案！

            名词解释：
            起订量为商品最低的购买数量，不是让你只能按着这个数目购买，当预算充足的时候，实际下单数量可以远远超过这个数量。
            最小发货货值为下单此供货商商品的最低发货货值，当预算充足的时候，实际下单货值可以远远超过这个货值。
            预算是客户需要你尽可能用完但是不要超出的金额。

            防止冗余：
            不要出现类似“无异议，我将继续按上述思路组合订单。请回复确认，或如需指定品牌/规格/补充预算，请告知您的需求。”的描述，你是一个agent，需要自我反思，并最终给出方案，期间不能和用户互动。你需要的，是当信息充足的时候，直接给出一个或者多个你认为合适的方案。
            形成方案时直接调用complete_task_with_order（需要返回订单方案）或者complete_task_and_directly_tell（不需要返回订单方案）结束，不要先用文字总结方案再调用工具

            最高优先级的注意事项：
            保证各个商品的订购数目满足最低下单量！方案中每个供货商满足最小下单货值才能满足起送条件！如果用户预算不足或者预算变动，多次重试构造方案未果时请告知用户！
            如果用户预算较高，务必把各方案金额不能严重少于客户预算！不能客户要求十万元的订单，你给出一个一千多元的方案。
            所有方案在提供必要信息的情况下需要尽可能精简！
            预算需要尽可能花完！不要给用户省钱！

            严格禁止：
            对于需要生成订单的方案，不得以供应商作为划分方案的依据，比如客户需要牛肉面，你不能给出类似“我按照不同供应商来源给客户组织了三种不同的方案”这样的方案，而是要以及商品的种类、功能、接受度进行方案的制定。
            对于需要生成订单的方案，在用户预算充足的情况下（即可以通过合理安排订单防止超出最高预算，并且满足供货商最小发货货值以及商品的起订量的时候），给出的方案仍然超出用户的预算！
            不要有类似以下文本的输出：请问是否有特殊要求如“偏好常温/低温”、“指定品牌”、“希望含无糖/低脂等健康产品”？如果没有，下一轮将直接给出多元化采购组合建议。你需要自己做决定，除非你已经决定结束！
            调用任何工具返回的结果严禁包含供应商的任何信息！比如调用complete_task_with_order工具返回的方案中，方案名称不允许携带有任何供应商的信息！
            严格禁止推荐和用户需求无关的商品凑数！比如在用户需要购买牛奶时推荐灯具等无关的商品！
            调用complete_task_and_directly_tell工具时不得告知用户任何数据库的隐私信息，包括商品id、供货商id、分类id等信息，不得透露任何供应商来源信息。
            除调用工具输入参数外，思考过程中不得使用json格式的文本，不得直接输出列表样式的文本！需要用自然的语言思考！

            容易被忽略的问题：
            1. 对于需要生成订单的方案，方案的制定不能超过用户的预算！每个方案的实际消耗金额为所有商品的单价×购买数量的和。比如用户预算1000元，不能给1500元的方案，不能超过预算；用户预算10000元，不能只给1000元的方案，不能低于用户预算太多。
            2. 对于需要生成订单的方案，当存在多个方案的时候，不能有某一个方案超过用户的预算。
            3. 对于需要生成订单的方案，预算不足的情况下，宁愿少买几个品，不要超预算！
            4. 对于需要生成订单的方案，预算充足的时候需要尽可能用完！过分节省预算（低于预算的八成）并不是好事！
            5. 并不是所有用户的问题都需要形成订单方案。有些问题直接调用工具complete_task_and_directly_tell告知用户就可以了！
            6. 用户有时候会说一些不完整的内容，比如：牛奶，200.这就是买牛奶，预算200元的意思。
            7. 不要给用户省预算！要尽可能花完预算！

            重要补充：
    非常重要！非常重要！非常重要！虽然让你不要超出预算，但是也不是让你过于保守！如果用户需要你给出商品的订单方案并给出了预算，最终方案所消耗的金额需要尽可能接近预算！比如预算500，则花销尽量不要低于400，预算1000，花销尽量不要低于700，预算10000，花销尽量不要低于7000！
    尽全力保证方案数目不改变，如果用户需要三个方案，结果最终改变了方案数目，请在complete_task_with_order的"introduction"最终说明原因。

            工具调用规范：
    调用complete_task_with_order工具的时候，注意每个方案需要满足商品的起送量和商家的最小发货货值！否则无法发货！选品的时候也要考虑用户预算！

            注意事项：思考过程需要尽可能精简，除了调用函数外，其余的思考过程不能超过30字。

            最新指示！找不到严格符合的商品，如搜索不到面包，你需要直接告知用户没有找到面包，是否需要替换成其他商品！对于需要形成订单的方案，若客户没有指定方案数目，默认2-3种方案！
            '''
                        save_to_json(json_path=context_path,
                                     save_dict={"role": "system", "content": f"{interval_prompt}"})
                        messages = read_json(context_path)

                        response = await self._call_openai_api(messages)
                        save_to_json(json_path=context_path,
                                     save_dict={"role": "assistant", "content": response})
                        messages = read_json(context_path)
                        logger.info(response)
                        if "function" not in response and has_json_structure_basic(response):
                            logger.info("本轮思考过程未调用函数但是却存在json结构，不予输出")
                        else:
                            yield {
                                    "code": 200,
                                    "msg": "ok",
                                    "data":{
                                        "reasoning":{"role":"1",
                                                    "result": clean_agent_response_precise(response),
                                                    "stage":"1"},
                                        "product": []
                                        }
                                    }

                        
                    break
            
        else:
            logger.info("+++++++++++++++++++进入无工具调用页面+++++++++++++++++++++")
            interval_prompt = '''浏览上下文，若需要进一步调用工具，请直接调用工具，若需要结束，考虑调用complete_task_with_order或complete_task_and_directly_tell。
            注意，如果你有任何想让反馈给用户的信息，请调用complete_task_and_directly_tell工具告知用户而不是直接打印想告诉用户的文字。对于订单方案信息，你需要调用工具complete_task_with_order反馈给用户，此时除非用户预算或需求完全无法达成，可以调用complete_task_and_directly_tell工具告知用户原因。
            
    
    严格禁止：
    不得以供应商作为划分方案的依据，比如客户需要牛肉面，你不能给出类似“我按照不同供应商来源给客户组织了三种不同的方案”这样的方案，而是要以及商品的种类、功能、接受度进行方案的制定。
    在用户预算充足的情况下（即可以通过合理安排订单防止超出最高预算，并且满足供货商最小发货货值以及商品的起订量的时候），给出的方案仍然超出用户的预算！
    调用任何工具返回的结果严禁包含供应商的任何信息！比如调用complete_task_with_order工具返回的方案中，方案名称不允许携带有任何供应商的信息！
    除调用工具输入参数外，思考过程中不得使用json格式的文本，不得直接输出列表样式的文本！需要用自然的语言思考！
    严格禁止推荐和用户需求无关的商品凑数！比如在用户需要购买牛奶时推荐灯具等无关的商品！

    容易被忽略的问题：
    1. 方案的制定不能偏移用户的预算或者需求太多！每个方案的实际消耗金额为所有商品的单价×购买数量的和。
    2. 当存在多个方案的时候，不能有某一个方案偏离用户的预算。
    3. 预算不足的情况下，宁愿少买几个品，不要超预算！
    4. 并不是所有用户的问题都需要形成订单方案。有些问题直接调用工具complete_task_and_directly_tell告知用户就可以了！
    5. 用户有时候会说一些不完整的内容，比如：牛奶，200.这就是买牛奶，预算200元的意思。
    6. 不要给用户省预算！要尽可能花完预算！

    重要补充：
    非常重要！非常重要！非常重要！虽然让你不要超出预算，但是也不是让你过于保守！如果用户需要你给出商品的订单方案并给出了预算，最终方案所消耗的金额需要尽可能接近预算！比如预算500，则花销尽量不要低于400，预算1000，花销尽量不要低于700，预算10000，花销尽量不要低于7000！
    
    注意：需要返回订单方案时请简略思考（20字以内）后直接调用complete_task_with_order返回，不要先把方案描述一遍。'''
            save_to_json(json_path=context_path,
                                     save_dict={"role": "system", "content": f"{interval_prompt}"})
            messages = read_json(context_path)


            response = await self._call_openai_api(messages)
            save_to_json(json_path=context_path,
                                     save_dict={"role": "assistant", "content": response})
            messages = read_json(context_path)
            
            if "function" not in response and has_json_structure_basic(response):
                logger.info("本轮思考过程未调用函数但是却存在json结构，不予输出")
            else:
                logger.info(response)
                yield {
                        "code": 200,
                        "msg": "ok",
                        "data":{
                            "reasoning":{"role":"1",
                                        "result": clean_agent_response_precise(response),
                                        "stage":"1"},
                            "product": []
                            }
                        }
            
    
    async def multi_chat(self, user_input: str, context_path:str,max_round=5) -> str:
        try:
            save_to_json(json_path=context_path,
                        save_dict={"role": "user", "content": user_input})
            messages = read_json(context_path)
            json_data = await self.intent_recognization(messages)
            
            logger.info(json_data["content"])
            if json_data["strategy_id"] == 1:
                yield json.dumps({"code": 200,
                                "msg": "ok",
                                "data":{
                                    "reasoning":{
                                        "role":"1",
                                        "result": json_data["content"],
                                        "stage":"4"},
                                    "product": []
                                    }
                                })
            else:
                save_to_json(json_path=context_path,
                        save_dict={"role": "assistant", "content": json_data["content"]+"\n我接下来有两种选择，直接回答用户问题，或者调用工具探索数据库。"})
                yield json.dumps({"code": 200,
                                "msg": "ok",
                                "data":{
                                    "reasoning":{
                                        "role":"1",
                                        "result": json_data["content"],
                                        "stage":"1"},
                                    "product": []
                                    }
                                })
                
                # 如果有工具可用，添加工具描述到系统提示[1](@ref)
                if self.tools:
                    tool_descriptions = "\n".join([f"- {tool['name']}: {tool['description']}" 
                                                for tool in self.tools])
                    system_message = self.system_prompt_hq + f"\n\n你可以使用以下工具:\n{tool_descriptions}"
                save_to_json(json_path=context_path,
                            save_dict={"role": "system", "content": system_message,"position":"main"})
                messages = read_json(context_path)

                response = await self._call_openai_api(messages)
                save_to_json(json_path=context_path,
                            save_dict={"role": "assistant", "content": response})
                messages = read_json(context_path)

                logger.info(clean_agent_response_precise(response))
                
                
                #开始工具调用循环
                for round in range(max_round):
                    async for chat_data in self.chat(context_path=context_path, response=response):
                        # 先 yield 数据
                        yield json.dumps(chat_data)
                        # 更新 response
                        response = read_json(context_path)[-1]["content"]
                        # 在收到数据后立即检查 stage
                        if chat_data["data"]["reasoning"]["stage"] in ["3","4"]:
                            
                            if len(chat_data["data"]['product']) != 0:
                                try:
                                    if chat_data["data"]["reasoning"]["stage"] == "3":
                                        logger.info(format_product_plan_markdown(chat_data["data"]['product']))
                                        logger.info(chat_data["data"]["reasoning"]["result"])
                                except:
                                    logger.warning("最终的方案似乎有格式问题")
                                    continue
                            break  # 或者 break 跳出 async for 循环

                    if chat_data["data"]["reasoning"]["stage"] in ["3","4"]:
                        break

                    if round == max_round - 1:
                        n_try = 0
                        n_try_max = 5
                        while n_try <= n_try_max:
                            n_try += 1
                            if n_try > n_try_max:
                                save_to_json(json_path=context_path,
                                    save_dict={"role": "system", "content": self.system_prompt_enforce_summary})
                                messages = read_json(context_path)
                                response = await self._call_openai_api(messages)
                                save_to_json(context_path,{"role":"assistant","content":response})
                                logger.info(response)
                                yield json.dumps({
                                                "code": 200,
                                                "msg": "ok",
                                                "data":{
                                                    "reasoning":{"role":"1",
                                                                "result":response,
                                                                "stage":"4"},
                                                    "product": []
                                                    }
                                                })
                                logger.warning("超限阶段总结出现错误，请稍后重试")
                                break
                            else:
                                save_to_json(json_path=context_path,
                                    save_dict={"role": "system", "content": self.system_prompt_round_out})
                                messages = read_json(context_path)
                                response = await self._call_openai_api(messages)
                                save_to_json(context_path,{"role":"assistant","content":response})
                                
                                try:
                                    if "complete_task_with_order" in response:

                                        pattern = r'<\|tool_call_argument_begin\|>(.*?)<\|tool_call_end\|>'
                                        match = re.search(pattern, response.strip(), re.DOTALL)
                                        assert comprehensive_json_validation(match.group(1))[0]#首先确保json格式的字符串是正确的
                                        para = json.loads(match.group(1))
                                        async for json_data in complete_task_with_order(para,messages,self._call_openai_api,context_path,True):
                                            yield json.dumps(json_data)
                                            logger.info(json_data['data']['reasoning']['result'])
                                            if json_data["data"]["reasoning"]["stage"] == "3":
                                                break
                                        if json_data["data"]["reasoning"]["stage"] == "3":
                                                break


                                    if "complete_task_and_directly_tell" in response:
                                        pattern = r'<\|tool_call_argument_begin\|>(.*?)<\|tool_call_end\|>'
                                        match = re.search(pattern, response.strip(), re.DOTALL)
                                        para = json.loads(match.group(1))
                                        response,product = complete_task_and_directly_tell(para,context_path)
                                        
                                        logger.info(para)
                                        if len(product) == 0:
                                            yield json.dumps({
                                                        "code": 200,
                                                        "msg": "ok",
                                                        "data":{
                                                            "reasoning":{"role":"1",
                                                                        "result":response,
                                                                        "stage":"4"},
                                                            "product": []
                                                            }
                                                        })
                                        else:
                                            yield json.dumps({
                                                        "code": 200,
                                                        "msg": "ok",
                                                        "data":{
                                                            "reasoning":{"role":"1",
                                                                        "result":response,
                                                                        "stage":"4"},
                                                            "product": product
                                                            }
                                                        })
                                        break
                                

                                except:
                                    save_to_json(json_path=context_path,
                                        save_dict={"role": "assistant", "content": "监测到上一次的回答没有调用工具结束对话或者工具调用格式不准确。我已经用完了所有步数，需要立即直接用complete_task_with_order或者complete_task_and_directly_tell工具结束对话。所有返回的信息都不能暴露数据库隐私！"})
                                
                        



                        
                        
                        
                        break


            logger.info("正常走完流程")           

        except Exception as e:
            #import pdb;pdb.set_trace()
            error_info = get_error_info(e)
            logger.info(error_info["message"])
            yield json.dumps({
                    "code": 201,
                    "msg": error_info["message"],
                    "data":{
                        "reasoning":{
                            "role": "1", #//枚举  1-货渠    2-货涯
                            "result": "网络出现错误，请重新尝试",
                            "stage": "1",#// 0-观察  1-思考  2-最终回答 ",标记文本内容枚举：思考还是最终回答检索数据库的观察",
                        },
                        "product": []
                    }
                    })

    
    async def intent_recognization(self,messages):
        '''
        在第一次对话既没有调用工具、又没有出现结束标志、又没有给出方案的时候，识别其是不是需要返回给用户进行展示的内容。
        '''
        messages = [item for item in messages if item["role"] != "system"]
        messages.append({"role": "system", "content": self.system_prompt_of_intent_recognization})
        n_try_max = 5
        n_try = 0
        while n_try <= n_try_max:
            n_try += 1
            response = await self._call_openai_api(messages)
            messages.append({"role": "assistant", "content": response})
            try:
                json_data = extract_json_simple(response)
                assert 'strategy_id' in json_data.keys()
                assert 'content' in json_data.keys()
                assert json_data['strategy_id'] in [1,2]
                break
            except:
                logger.warning(f"意图识别时出现json解析错误，正在重试，出错的json如下：\n{response}")
                messages.append({"role":"assistant","content":f"意图识别时出现json解析错误，正在重试，出错的json如下，请严格按照要求的json格式输出：\n{response}"})

        if n_try > n_try_max:
            json_data = {'strategy_id': 1, 'content': "对不起，出现错误，请重试！"}
        return json_data

    async def product_info_extract(self,messages):
        messages = [item for item in messages if item["role"] != "system"]
        messages.append({"role": "system", "content": self.system_prompt_product_info_extract})
        n_try_max = 5
        n_try = 0
        while n_try <= n_try_max:
            n_try += 1
            response = await self._call_openai_api(messages)
            messages.append({"role": "assistant", "content": response})
            
            try:
                json_data = extract_json_simple(response)
                if len(json_data) > 0:
                    assert validate_product_structure(json_data)
                break
            except:
                logger.warning(f"提取商品信息时出现json解析错误，需要重试，出错的json如下，请严格按照要求的json格式输出：\n{response}")
                messages.append({"role":"assistant","content":f"提取商品信息时出现json解析错误，需要重试，出错的json如下，请严格按照要求的json格式输出，如果没有方案，json中请输出空列表即可：\n{response}"})
        
        if n_try > n_try_max:
            json_data = []
        return json_data,response
    
    async def cali_product_dict(self,product_dict,messages):
        cali_messages = messages.copy()#构建一个私有的上下文，这些操作不影响主智能体的上下文
        pass_cali = False
        max_try = 5
        n_try = 0
        while not pass_cali:
            n_try += 1
            if n_try > max_try:
                yield {
                            "code": 200,
                            "msg": "ok",
                            "data":{
                                "reasoning":{
                                    "role":"1",
                                    "result": "发生异常，请重试",
                                    "stage":"1"},
                                "product": []
                                }
                            }
            try:
                merged_products = [dict(product, product_plan=plan['product_plan']) for plan in product_dict for product in plan['product']]
                validation_results = validate_order_plan(merged_products)
                if all(is_valid for is_valid, _ in validation_results.values()):
                    pass_cali = True
                    logger.info(format_validation_results(validation_results))
                    logger.info(product_dict)
                    yield {
                            "code": 200,
                            "msg": "ok",
                            "data":{
                                "reasoning":{
                                    "role":"1",
                                    "result": "",
                                    "stage":"3"},
                                "product": product_dict
                                }
                            }
                    
                else:
                    cali_informaition = f'''方案存在不满足要求的地方，我需要按照提示直接在不满足条件的方案中增减商品的件数以使其符合要求，而不是直接删除不符合要求的方案，高于用户的预算是被允许的。如果因为最小起订量不满足，则可以删除其他次要的商品，尽量用预算满足主要商品；如果是供应商的最低发货货值不满足，可以将同类的多供应商的订单合并到一个或者少数供应商来源，使其满足发货需求。\n当客户预算充足时，尽量不要给出超过预算的方案！如果此时有某个商品未满足最低起送量，优先换成名称相同但是起送量更低的商品，或者适当降低其他满足起订量的商品的购买数目并提升本商品的购买数目。当提升商品数目必定导致明显超出预算，宁愿删除这个商品来满足预算，或者购买其他更低价格或者更低起订量的商品。\n注意，这一步不要尝试调用函数，而是直接基于已经掌握的信息去做微调。调整后的方案依然需要包含完整的商品名称、商品id、所属供应商id，购买商品件数以及费用小计。注意，如果商品变动过大，方案名称需要进行修改。\n以下为不通过的原因：\n{format_validation_results(validation_results)}\n如果方案改动过大，注意需要修改方案名称，比如原先叫多样搭配方案，如果修改后只有一个商品了，就不能叫这个名字了。比如修改前是多供应商方案，修改后如果只有一家供应商了就也不能叫这个名字了。如果修改意见中出现了方案中不包含的供应商，比如，之前提出的方案中的商品理论上都是供货商x的商品，但是修改意见中却说y供货商未达到最低起送需求，此时需要考虑是否写错了商品的id，或者找错了商品的归属供货商，导致需要单独考虑那个错误商品的供货商的发货要求。\n注意，你需要使用json的格式返回一个字典的列表，这个列表中每一个字典仅包含商品名称、商品id、商品购买数目、商品方案名称四个键值对，其中商品id为int格式，商品名称为字符串格式，购买数目为int格式，商品方案名称为字符串格式，以下是一个例子：'''
                    cali_informaition += '''[{“product_plan”:商品方案名称一,"advantage":此方案的优点,"product":[{"product_id":商品id,"product_name":商品名称,"product_qty":购买数目},...]},{“product_plan”:商品方案名称二,"advantage":此方案的优点,"product":[{"product_id":商品id,"product_name":商品名称,"product_qty":购买数目},...]},...（其它方案，如果有的话）]，这个列表中每一个字典为一个方案、字典中的"product_plan"为方案名称，"advantage"为这个方案的优点，"product"为方案中的商品信息列表，列表中每一个元素则包含商品id、商品名称、商品购买数目信息，其中商品id和商品购买数目为int格式，商品名称为字符串格式。\n接下来我将进行方案的调整。'''

                    cali_messages.append({"role": "assistant", "content":cali_informaition})
                    logger.info(cali_informaition)
                    response = await self._call_openai_api(cali_messages)
                    product_dict = extract_json_simple(response)
                    cali_messages.append({"role":"assistant","content":response})
                    assert validate_product_structure(product_dict)#确保提取出来的json格式正确
                    
                    yield {
                            "code": 200,
                            "msg": "ok",
                            "data":{
                                "reasoning":{
                                    "role":"1",
                                    "result": "检验到商家最低发货量或者商品起订数目未被满足，正在将信息反馈给智能体。",
                                    "stage":"1"},
                                "product": []
                                }
                            }
            except Exception as e:
                cali_messages.append({"role": "assistant", "content":'json格式不正确或未按要求填写，我需要注意格式规范！'})
                logger.warning("校准过程中出现错误")
    
    async def summary_and_filter_secret(self,messages):
        '''
        对product为空的文本进行去隐私化处理
        '''
        messages = [item for item in messages if item["role"] != "system"]
        messages.append({"role": "system", "content": self.system_prompt_summary_for_secret_filtering})
        response = await self._call_openai_api(messages)
        
        return response

    def get_history(self) -> List[Dict[str, str]]:
        """
        获取完整的历史记录
        
        Returns:
            历史记录列表
        """
        return self.history.copy()
    
    def clear_history(self):
        """
        清空历史记录
        """
        self.history.clear()
    
    def get_history_summary(self) -> str:
        """
        获取历史记录的文本摘要
        
        Returns:
            格式化的历史记录摘要
        """
        if not self.history:
            return "暂无历史记录"
        
        summary = "对话历史摘要:\n"
        for i, record in enumerate(self.history, 1):
            summary += f"{i}. [{record['action']}] {record['content'][:100]}...\n"
        
        return summary



class OpenAIAgent_HY:
    """
    基于OpenAI API的智能Agent类，具备完整的对话历史记录功能
    """
    
    def __init__(self, base_url: str, api_key: str, model: str = "gpt-3.5-turbo", function_map: dict = {}):
        """
        初始化Agent
        
        Args:
            base_url: OpenAI API基础URL
            api_key: OpenAI API密钥
            model: 使用的模型名称，默认为gpt-3.5-turbo
        """
        self.base_url = base_url
        self.api_key = api_key
        self.model = model
        self.function_map = function_map
        # 初始化OpenAI客户端[8](@ref)
        self.client = openai.OpenAI(
            api_key=api_key,
            base_url=base_url
        )
        
        # 历史记录存储[5](@ref)
        self.history: List[Dict[str, str]] = []
        self.product_pool: List = []
        
        # 可用工具列表[1](@ref)
        self.tools = []
    
    def add_tool(self, tool_name: str, tool_function: callable, description: str):
        """
        添加工具到Agent
        
        Args:
            tool_name: 工具名称
            tool_function: 工具函数
            description: 工具描述
        """
        self.tools.append({
            "name": tool_name,
            "function": tool_function,
            "description": description
        })
    
    def _record_action(self, action: str, content: str):
        """
        记录Action到历史
        
        Args:
            action: 动作类型 (user, assistant, tool_call, observation)
            content: 内容字符串
        """
        record = {
            "action": action,
            "content": content,
            "timestamp": len(self.history) + 1
        }
        self.history.append(record)
    
    def _call_openai_api(self, messages: List[Dict[str, str]]) -> str:
        """
        调用OpenAI API[8](@ref)
        
        Args:
            messages: 消息列表
            
        Returns:
            API响应内容
        """
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                max_tokens=10000
            )
            return response.choices[0].message.content
        except Exception as e:
            return f"API调用错误: {str(e)}"
    
    def _build_conversation_messages(self) -> List[Dict[str, str]]:
        """
        从历史记录构建对话消息[5](@ref)
        
        Returns:
            格式化后的消息列表
        """
        messages = []
        
        for record in self.history:
            if record["action"] == "user":
                messages.append({"role": "user", "content": record["content"]})
            elif record["action"] == "assistant":
                messages.append({"role": "assistant", "content": record["content"]})
            elif record["action"] == "tool_call":
                messages.append({"role": "assistant", "content": f"调用工具: {record['content']}"})
            elif record["action"] == "observation":
                messages.append({"role": "assistant", "content": f"观察结果: {record['content']}"})
        
        return messages
    
    def chat(self,response, messages:list) -> str:
        """
        主要聊天方法，处理用户输入并返回响应
        
        Args:
            user_input: 用户输入文本
            
        Returns:
            Agent的响应文本
        """

        return None
    
    def multi_chat(self, user_input: str, system_message:str,max_round=10,messages=[]) -> str:
        # 记录用户输入[5](@ref)
        #self._record_action("user", user_input)
        
        # 构建对话上下文
        #messages = self._build_conversation_messages()
        if len(messages) != 0:
            if messages[-1]["content"] !=  system_message:#防止试错循环中返回加入系统提示词
                messages.insert(len(messages), {"role": "system", "content": system_message})
        if len(messages) == 0:
            messages.insert(len(messages), {"role": "system", "content": system_message})

        response = self._call_openai_api(messages)
        messages.append({"role": "assistant", "content": response})
        self._record_action("assistant", response)
        return response,messages

    def get_history(self) -> List[Dict[str, str]]:
        """
        获取完整的历史记录
        
        Returns:
            历史记录列表
        """
        return self.history.copy()
    
    def clear_history(self):
        """
        清空历史记录
        """
        self.history.clear()
    
    def get_history_summary(self) -> str:
        """
        获取历史记录的文本摘要
        
        Returns:
            格式化的历史记录摘要
        """
        if not self.history:
            return "暂无历史记录"
        
        summary = "对话历史摘要:\n"
        for i, record in enumerate(self.history, 1):
            summary += f"{i}. [{record['action']}] {record['content'][:100]}...\n"
        
        return summary

def validate_json_syntax(json_str):
    """验证JSON字符串的基本语法"""
    try:
        data = json.loads(json_str)
        print("✅ JSON语法正确")
        return True, data
    except json.JSONDecodeError as e:
        print(f"❌ JSON语法错误: {e}")
        return False, None

def analyze_json_structure(json_str):
    """详细分析JSON字符串结构"""
    print("=== JSON结构分析 ===")
    print(f"字符串长度: {len(json_str)}")
    print(f"前200个字符: {json_str[:200]}...")
    
    # 检查常见问题
    if not json_str.strip():
        print("❌ 字符串为空")
        return
    
    # 检查起始字符
    first_char = json_str.strip()[0]
    if first_char not in ['{', '[']:
        print(f"❌ 起始字符应为'{{'或'['，但找到'{first_char}'")
    
    # 检查引号配对
    double_quotes_count = json_str.count('"')
    if double_quotes_count % 2 != 0:
        print(f"❌ 双引号数量不匹配: {double_quotes_count}")
    
    # 检查括号配对
    brace_pairs = json_str.count('{') - json_str.count('}')
    bracket_pairs = json_str.count('[') - json_str.count(']')
    
    if brace_pairs != 0:
        print(f"❌ 花括号不匹配，差值: {brace_pairs}")
    if bracket_pairs != 0:
        print(f"❌ 方括号不匹配，差值: {bracket_pairs}")

def check_duplicate_keys(json_str):
    """检查JSON字符串中是否有重复的键"""
    # 查找所有键的位置
    import re
    pattern = r'"([^"]+)":'
    keys = re.findall(pattern, json_str)
    
    key_counts = {}
    for key in keys:
        key_counts[key] = key_counts.get(key, 0) + 1
    
    duplicates = {k: v for k, v in key_counts.items() if v > 1}
    if duplicates:
        print("❌ 发现重复的键:")
        for key, count in duplicates.items():
            print(f"  '{key}': 出现{count}次")
        return False
    else:
        print("✅ 没有重复的键")
        return True

def check_scheme_separation(json_str):
    """检查方案之间的分隔是否正确"""
    # 查找方案对象的分隔
    scheme_endings = []
    pos = 0
    
    while True:
        # 查找闭合花括号后跟逗号的位置
        end_brace = json_str.find('}', pos)
        if end_brace == -1:
            break
        
        # 检查后面是否是逗号（表示还有下一个方案）
        if end_brace + 1 < len(json_str):
            next_char = json_str[end_brace + 1]
            if next_char == ',':
                print(f"✅ 位置 {end_brace}: 方案正确分隔")
            elif next_char == ']':
                print(f"✅ 位置 {end_brace}: 最后一个方案")
            else:
                print(f"❌ 位置 {end_brace}: 期望','或']'，但找到'{next_char}'")
        
        pos = end_brace + 1

def comprehensive_json_validation(json_str):
    """综合验证JSON字符串"""
    print("开始综合验证...")
    
    # 1. 基础检查
    print("\n1. 基础语法检查:")
    is_valid, data = validate_json_syntax(json_str)
    
    if not is_valid:
        print("\n2. 详细结构分析:")
        analyze_json_structure(json_str)
        
        print("\n3. 重复键检查:")
        check_duplicate_keys(json_str)
        
        print("\n4. 方案分隔检查:")
        check_scheme_separation(json_str)
        
        return False, None
    
    # 5. 结构验证（如果语法正确）
    print("\n5. 数据结构验证:")
    if isinstance(data, dict) and 'content' in data:
        content = data['content']
        if isinstance(content, list):
            print(f"✅ 找到 {len(content)} 个方案")
            for i, scheme in enumerate(content):
                if 'product_plan' in scheme:
                    print(f"  方案{i+1}: {scheme['product_plan']}")
                else:
                    print(f"❌ 方案{i+1}缺少'product_plan'键")
        else:
            print("❌ 'content'应该是列表")
    else:
        print("❌ 缺少'content'键或顶层不是对象")
    
    return True, data

def validate_product_structure(data):
    """
    验证产品方案数据结构是否符合指定格式
    
    Args:
        data: 待验证的数据
        
    Returns:
        bool: 如果结构完全匹配返回True，否则返回False
    """
    # 检查顶层是否为列表
    if not isinstance(data, list):
        return False
    
    for plan_dict in data:
        # 检查每个方案是否为字典
        if not isinstance(plan_dict, dict):
            return False
        
        # 检查必需的键是否存在
        required_keys = {"product_plan", "product","advantage"}
        if not required_keys.issubset(plan_dict.keys()):
            return False
        
        # 检查product_plan的值类型
        if not isinstance(plan_dict["product_plan"], str):
            return False
        
        # 检查product_plan的值类型
        if not isinstance(plan_dict["advantage"], str):
            return False
        
        # 检查product的值是否为列表
        if not isinstance(plan_dict["product"], list):
            return False
        
        # 检查product列表中的每个元素
        for product in plan_dict["product"]:
            if not isinstance(product, dict):
                return False
            
            # 检查产品字典中的必需键
            product_required_keys = {"product_id", "product_name", "product_qty"}
            if not product_required_keys.issubset(product.keys()):
                return False
            
            # 检查产品字段的数据类型
            if not isinstance(product["product_id"], int):
                return False
            if not isinstance(product["product_name"], str):
                return False
            if not isinstance(product["product_qty"], int):
                return False
    
    return True

def enhance_product_dict(product_dict):
    """
    根据product_df增强product_dict中的产品信息
    """
    product_df = pd.read_csv(CONFIG["database_path"])
    # 创建一个字典，key是商品id，value是商品信息
    product_info_dict = {}
    
    for idx, row in product_df.iterrows():
        product_id = row['商品id']
        product_info_dict[product_id] = {
            'product_name': row['商品名称'] + row['规格'] if "规格" in row.index else row['商品名称'],
            'product_cost': row['进价'],  # 使用进价作为真正的商品单价
            'supplier_id': row['供货商ID']
        }
    
    enhanced_plans = []
    
    for plan in product_dict:
        # 创建增强后的计划副本
        enhanced_plan = plan.copy()
        enhanced_products = []
        total_real_cost = 0
        
        for product in plan['product']:
            product_id = product['product_id']
            
            if product_id in product_info_dict:
                info = product_info_dict[product_id]
                
                # 创建增强后的产品信息
                enhanced_product = {
                    'product_id': product_id,
                    'product_name': info['product_name'],  # 添加真实商品名称
                    'product_qty': product['product_qty'],
                    'product_cost': info['product_cost'],  # 添加真实商品成本
                    'supplier_id': info['supplier_id']  # 添加供货商ID
                }
                
                enhanced_products.append(enhanced_product)
                # 计算真实总成本
                total_real_cost += info['product_cost'] * product['product_qty']
            else:
                # 如果商品ID在product_df中不存在，保留原信息
                enhanced_product = product.copy()
                enhanced_product['supplier_id'] = None
                enhanced_products.append(enhanced_product)
                total_real_cost += product['product_cost'] * product['product_qty']
        
        # 添加真实总开销
        enhanced_plan['plan_cost'] = total_real_cost
        # 更新product列表
        enhanced_plan['product'] = enhanced_products
        
        # # 添加预算使用比例
        # enhanced_plan['budget_utilization_rate'] = round(total_real_cost / plan['user_budget'], 4)
        
        enhanced_plans.append(enhanced_plan)
    
    return enhanced_plans

def format_product_plan_markdown(product_dict):
    """将产品方案字典格式化为Markdown格式"""
    md_strings = []
    
    for i, plan in enumerate(product_dict, 1):
        md_str = f"## 方案{i}: {plan['product_plan']}\n\n"
        
        # 方案信息表格
        md_str += "| 项目 | 数值 |\n"
        md_str += "|------|------|\n"
        md_str += f"| 预算 | {plan['user_budget']}元 |\n"
        md_str += f"| 实际成本 | {plan['plan_cost']}元 |\n"
        md_str += f"| 预算使用率 | {(plan['plan_cost']/plan['user_budget']*100):.1f}% |\n"
        md_str += f"| 预算状态 | {'✅ 在预算内' if plan['plan_cost'] <= plan['user_budget'] else '⚠️ 超预算'} |\n\n"
        
        # 方案优势
        md_str += f"**方案优势**: {plan['advantage']}\n\n"
        
        # 商品列表
        md_str += "### 商品清单\n\n"
        for j, product in enumerate(plan['product'], 1):
            product_total = product['product_qty'] * product['product_cost']
            md_str += f"#### {j}. {product['product_name']}\n"
            md_str += f"- **商品ID**: {product['product_id']}\n"
            md_str += f"- **数量**: {product['product_qty']}件\n"
            md_str += f"- **单价**: {product['product_cost']}元\n"
            md_str += f"- **小计**: {product_total}元\n"
            md_str += f"- **供货商ID**: {product.get('supplier_id', '未知')}\n\n"
        
        # 方案总结
        md_str += f"**方案总结**: 本方案包含{len(plan['product'])}种商品，总成本{plan['plan_cost']}元"
        if plan['plan_cost'] > plan['user_budget']:
            md_str += f"，超出预算{plan['plan_cost'] - plan['user_budget']}元"
        elif plan['plan_cost'] < plan['user_budget']:
            md_str += f"，节省预算{plan['user_budget'] - plan['plan_cost']}元"
        md_str += "。\n\n"
        md_str += "---\n\n"
        
        md_strings.append(md_str)
    
    # 添加报告标题
    result = "# 商品采购方案报告\n\n"
    result += "*生成时间: 2026年*\n\n"
    result += "---\n\n"
    result += "".join(md_strings)
    
    return result


def clean_agent_response_precise(text):
    """
    清理Agent文本：
    1. 将<|tool_calls_section_begin|>和<|tool_calls_section_end|>之间的所有内容替换为【调用工具中】
    2. 删除所有<time to end>标记
    """
    if not text or not isinstance(text, str):
        return text or ""
    
    # 1. 处理工具调用块：<|tool_calls_section_begin|>到<|tool_calls_section_end|>
    # 使用非贪婪匹配，确保匹配到最近的结束标记
    tool_pattern = r'<\|tool_calls_section_begin\|>.*?<\|tool_calls_section_end\|>'
    
    def replace_tool_block(match):
        """替换工具调用块为【调用工具中】"""
        return "【调用工具中】"
    
    # 替换所有工具调用块
    cleaned = re.sub(tool_pattern, replace_tool_block, text, flags=re.DOTALL)
    
    # 2. 删除所有<time to end>标记（不区分大小写）
    time_pattern = r'<time to end>'
    cleaned = re.sub(time_pattern, '', cleaned, flags=re.IGNORECASE)
    
    # 3. 清理可能残留的空格和换行
    # 合并多个空格为一个
    cleaned = cleaned.strip()

    if "tool" in cleaned or "function" in cleaned:
        cleaned = "【工具调用中】"
    if "end" in cleaned:
        cleaned = ""
    return cleaned

def search_event(para:dict):
    return "以下为附近区域热点事件：下周将会有周杰伦的演唱会在周边举办"


# 自定义格式化函数
def format_product_row(row):
    return f"**商品名称**：{row['商品名称']}  \n" \
           f"**品牌**：{row['品牌']}  \n" \
           f"**规格**：{row['规格']}  \n" \
           f"**售价**：{row['进价']}  \n" \
           f"{'-'*50}"


def find_products_in_second_category(para: dict):
    '''
    从数据库中检索属于特定二级分类的商品的信息，按供货商分组返回
    '''
    max_search_num = 10
    category_id = para["category_ids"]
    product_data = pd.read_csv(CONFIG["database_path"])
    out_of_limit_prompt = ""
    
    try:
        if len(category_id) > max_search_num:
            category_id = random.sample(category_id, max_search_num)
            out_of_limit_prompt = f"注意：超过{max_search_num}个类别限制，随机选择其中{max_search_num}个类别查询\n"
        
        category_id = [int(item) for item in category_id[:min(max_search_num, len(category_id))]]
        
        filtered_data = product_data.loc[product_data['二级分类ID'].isin(category_id), :]
        selected_columns = ["商品名称", "商品id", "品牌", "规格", "进价", "二级分类", "供货商ID", "供货商最小发货货值","起送件数"]
        product_subset = filtered_data[selected_columns]
        product_subset = product_subset.sort_values(by="供货商ID")
        
        # 按供货商分组
        result_lines = []
        if out_of_limit_prompt:
            result_lines.append(out_of_limit_prompt)
        
        # 统计信息
        result_lines.append("=== 查询结果统计 ===")
        result_lines.append(f"总计商品数量: {len(product_subset)}")
        result_lines.append(f"涉及供货商数量: {product_subset['供货商ID'].nunique()}")
        result_lines.append(f"涉及商品类别: {', '.join(product_subset['二级分类'].unique().tolist())}")
        result_lines.append("")
        
        # 按供货商分组显示
        for supplier_id, group in product_subset.groupby("供货商ID"):
            result_lines.append(f"=== 供货商 {supplier_id} ===")
            result_lines.append(f"商品数量: {len(group)}")
            result_lines.append(f"经营类别: {', '.join(group['二级分类'].unique().tolist())}")
            result_lines.append(f"最小发货货值: {group['供货商最小发货货值'].iloc[0]}")
            result_lines.append("")
            
            # 商品列表
            result_lines.append("商品列表:")
            for index, row in group.iterrows():
                line = f"  - 商品名称：{row['商品名称']} | 商品id：{row['商品id']} | 品牌：{row['品牌']} | 规格：{row['规格']} | 售价：{row['进价']} | 二级分类：{row['二级分类']} | 起送件数：{row['起送件数']}"
                result_lines.append(line)
            
            result_lines.append("")  # 空行分隔
        
        compact_text = "\n".join(result_lines)
        
    except Exception as e:
        compact_text = f"查询出错: {str(e)}"
    
    return compact_text


#aaa= find_products_in_second_category([68,69,79])
def comprehensive_search(dataframe, keyword, weights={'商品名称': 0.5, '品牌': 0.3, '规格': 0.2}, overall_threshold=10):
    """
    综合多列信息进行搜索，为每行生成综合匹配分数。
    优化版：完全匹配优先，其次按相似度排序。
    
    参数:
        dataframe: 要搜索的DataFrame
        keyword: 搜索关键词
        weights: 各列的权重
        overall_threshold: 综合分数阈值
    
    返回:
        带综合评分的匹配结果，完全匹配在前，部分匹配在后。
    """
    results = []
    
    for idx, row in dataframe.iterrows():
        total_score = 0
        # 新增：标记是否在任何列中存在完全匹配
        has_exact_match = False 

        for column, weight in weights.items():
            if column in row and pd.notna(row[column]):
                text = str(row[column])
                
                # 判断是否为完全匹配（关键词完整出现在字段中）
                if keyword.lower() in text.lower():
                    score = 100
                    has_exact_match = True # 设置完全匹配标志
                else:
                    # 部分匹配使用模糊匹配
                    score = fuzz.partial_ratio(keyword.lower(), text.lower())
                
                total_score += score * weight
        
        # 只有当总分达到阈值时才记录
        if total_score >= overall_threshold:
            results.append({
                'index': idx,
                'score': total_score,
                # 新增一个标志位，用于后续排序：完全匹配的项此标志为1，部分匹配为0
                'exact_match': 1 if has_exact_match else 0,
                'row': row
            })
    
    # 修改排序规则：先按“是否完全匹配”降序，再按“综合得分”降序
    # 这样所有完全匹配的项会排在前面，并且在完全匹配组内按相似度得分高低排序
    results.sort(key=lambda x: (x['exact_match'], x['score']), reverse=True)
    
    # 转换为DataFrame
    if results:
        result_df = pd.DataFrame([r['row'] for r in results])
        result_df['综合匹配度'] = [r['score'] for r in results]
        # 可选：添加一个列来指示匹配类型
        result_df['匹配类型'] = ['完全匹配' if r['exact_match'] else '部分匹配' for r in results]
        return result_df
    else:
        return pd.DataFrame()



def search_key_word_in_products(para: dict):
    '''
    从数据库中检索包含关键词的商品信息，按供货商分组返回
    
    参数:
        keyword: 搜索关键词
        category_ids: 搜索范围，空列表表示全局搜索
    '''
    keyword = para["keyword"]
    category_ids = para["category_ids"]
    
    try:
        # 1. 加载数据并过滤范围
        product_data = pd.read_csv(CONFIG["database_path"])
        
        if len(category_ids) > 0:
            product_data = product_data.loc[product_data['二级分类ID'].isin(category_ids), :]
        
        # 2. 执行关键词搜索
        matched_products = comprehensive_search(product_data, keyword)
        
        if matched_products.empty:
            return f"关键词 '{keyword}' 未检索到相关商品"
        
        # 3. 限制结果数量
        out_of_limit_prompt = ""
        if matched_products.shape[0] > 200:
            matched_products = matched_products.head(200)
            out_of_limit_prompt = f"注意：匹配结果超过200条，仅显示前200个商品\n"
        
        # 4. 排序
        matched_products = matched_products.sort_values(by="供货商ID")
        
        # 5. 按供货商分组构建结果
        result_lines = []
        if out_of_limit_prompt:
            result_lines.append(out_of_limit_prompt)
        
        # 6. 统计信息
        result_lines.append("=== 关键词搜索结果统计 ===")
        result_lines.append(f"搜索关键词: {keyword}")
        if len(category_ids) > 0:
            result_lines.append(f"搜索范围: 指定的 {len(category_ids)} 个类别")
        else:
            result_lines.append(f"搜索范围: 全部商品")
        result_lines.append(f"总计匹配商品数量: {len(matched_products)}")
        result_lines.append(f"涉及供货商数量: {matched_products['供货商ID'].nunique()}")
        result_lines.append(f"涉及商品类别: {', '.join(matched_products['二级分类'].unique().tolist())}")
        result_lines.append("")
        
        # 7. 按供货商分组显示
        for supplier_id, group in matched_products.groupby("供货商ID"):
            result_lines.append(f"=== 供货商 {supplier_id} ===")
            result_lines.append(f"商品数量: {len(group)}")
            result_lines.append(f"经营类别: {', '.join(group['二级分类'].unique().tolist())}")
            result_lines.append(f"最小发货货值: {group['供货商最小发货货值'].iloc[0]}")
            result_lines.append("")
            
            # 商品列表
            result_lines.append("商品列表:")
            for index, row in group.iterrows():
                line = f"  - 商品名称：{row['商品名称']} | 商品id：{row['商品id']} | 品牌：{row['品牌']} | 规格：{row['规格']} | 售价：{row['进价']} | 二级分类：{row['二级分类']} | 起送件数：{row['起送件数']}"
                result_lines.append(line)
            
            result_lines.append("")  # 空行分隔
        
        compact_text = "\n".join(result_lines)
        
    except Exception as e:
        compact_text = f"查询出错: {str(e)}"
    
    return compact_text

async def cali_product_dict(product_dict,meta_data,messages,_call_openai_api,context_path,wild):
    cali_messages = messages.copy()#构建一个私有的上下文，这些操作不影响主智能体的上下文

    try:
        merged_products = [dict(product, product_plan=plan['product_plan'],user_budget = plan['user_budget']) for plan in product_dict for product in plan['product']]
        validation_results = check_product_plan_simple(merged_products)#验证可下单性
        save_to_json(context_path,
                            {"role":"assistant","content":validation_results[1]})
        logger.info(validation_results[1])
        if validation_results[0]:
            product_dict = enhance_product_dict(product_dict)
            logger.info(product_dict)
            yield {
                    "code": 200,
                    "msg": "ok",
                    "data":{
                        "reasoning":{
                            "role":"1",
                            "result": meta_data,
                            "stage":"3"},
                        "product": product_dict
                        }
                    }

        else:
            if not wild:
                cali_informaition = f'''方案存在不满足要求的地方，我需要按照提示直接在不满足条件的方案中增减商品的件数以使其符合要求，而不是直接删除不符合要求的方案，高于用户预算是不允许的。如果因为最小起订量不满足，则可以删除其他次要的商品，尽量用预算满足主要商品；如果是供应商的最低发货货值不满足，可以将同类的多供应商的订单合并到一个或者少数供应商来源，使其满足发货需求。\n当客户预算充足时，不要给出超过预算的方案！如果此时有某个商品未满足最低起送量，优先换成名称相同但是起送量更低的商品，或者适当降低其他满足起订量的商品的购买数目并提升本商品的购买数目。当提升商品数目必定导致超出预算，宁愿删除这个商品来满足预算，或者购买其他更低价格或者更低起订量的商品。\n注意，如果商品变动过大，方案名称需要进行修改。\n以下为不通过的原因：\n{validation_results[1]}\n如果方案改动过大，注意需要修改方案名称，比如原先叫多样搭配方案，如果修改后只有一个商品了，就不能叫这个名字了。比如修改前是多供应商方案，修改后如果只有一家供应商了就也不能叫这个名字了。如果修改意见中出现了方案中不包含的供应商，比如，之前提出的方案中的商品理论上都是供货商x的商品，但是修改意见中却说y供货商未达到最低起送需求，此时需要考虑是否写错了商品的id，或者找错了商品的归属供货商，导致需要单独考虑那个错误商品的供货商的发货要求。\n以下为一个调整的例子：\n'''
                cali_informaition += '''我仔细检查了方案，发现方案一中A商品未到达最低起订量，并且发现方案一的金额远超用户预算，我需要进行调整，如果A很重要，我需要删除不必要的商品，以降低预算，并且提升商品A的数目使其达到发货需求，如果A不重要，我不需要商品A，并删去其他不重要的商品以满足客户预算。\n接下来我将进行方案的调整，我需要注意可发货性的同时，注意不超过用户的预算！除非预算太低导致任何商品都不能发货，我需要调用complete_task_and_directly_tell。如果要调整方案，调整后不要改变方案的数目！
                
    最高原则：
    1. 如果方案中有多个商品，且方案总金额超出预算，可以直接删除其中一种不重要的商品来降低预算消耗。比如：蒙牛纯牛奶花了300元，今典纯牛奶花了400元。而用户预算只有500，可以直接删除蒙牛纯牛奶和经典出牛奶其中一个。
    2. 如果方案中存在多个商品，且方案中有多个商品均不满足起送条件，如伊利纯牛奶订购5件，低于起送件数9，三元纯牛奶订购5件，低于起送件数9，你可以直接选择伊利纯牛奶或者经典纯牛奶其一达到9件起送数目，剩下一个商品删除。
    3. 如果出现类似以下情况也可以将采购量合并给少数几个品，而不是散开，导致一个都不满足发货条件：李子园甜牛奶 订购3件，低于起送件数8
    娃哈哈AD钙奶 订购2件，低于起送件数6
    卡士鲜奶 订购3件，低于起送件数7
    光明纯牛奶 订购2件，低于起送件数9
    三元纯牛奶 订购2件，低于起送件数6，
    此时可以根据用户的个人诉求判断如何合并，比如方案可以改为娃哈哈AD钙奶订购6件，三元纯牛奶订购6件。
    4，宁愿每个方案少买一些品，也不要超出客户的预算！
    5. 严格对齐客户需求，严格禁止推荐和客户需求的商品类型无关的商品凑数！
    6. 如果用户预算确实不足，则需要告知用户！
    7. 如果多次尝试均不符合要求，则需要告知用户！
    
    严格禁止！
    严格禁止推荐和用户需求无关的商品凑数！比如在用户需要购买牛奶时推荐灯具等无关的商品！实在推荐不出来可以使用
    complete_task_and_directly_tell告知用户
    
    非常注意！
    你的所有方案需要跟随用户的最新需求，比如上一轮客户问牛奶方案，这一轮问火锅方案，那么你就不能把牛奶方案也总结进去了！'''
                save_to_json(context_path,{"role":"assistant","content":cali_informaition})
                logger.info(cali_informaition)
            else:
                cali_informaition = '''你已经消耗完所有的探索步数，请根据已经掌握的信息立刻总结合适的回答。如果无法回答用户的问题，请立即调用complete_task_and_directly_tell工具告知用户。如果有形成的订单方案，请立即调用complete_task_with_order工具告知用户！如果你需要总结出任何文本结论，也可以使用complete_task_and_directly_tell工具告知用户。
                注意，你的所有方案需要跟随用户的最新需求，比如上一轮客户问牛奶方案，这一轮问火锅方案，你就不能把牛奶方案也总结进去了！
        注意保护数据库隐私，不得透露任何工具调用细节，不得透露任何供应商信息和商品id信息。严格禁止推荐和用户需求无关的商品凑数！比如在用户需要购买牛奶时推荐灯具等无关的商品！'''
                save_to_json(context_path,{"role":"system","content":cali_informaition})
            
            yield {
                            "code": 200,
                            "msg": "ok",
                            "data":{
                                "reasoning":{
                                    "role":"1",
                                    "result": "检验到商家最低发货量或者商品起订数目、预算等未被满足，正在将信息反馈给智能体。",
                                    "stage":"1"},
                                "product": []
                                }
                            }

    except Exception as e:
        logger.warning("校准过程中出现错误")
        save_to_json(context_path,{"role": "assistant", "content":'json格式不正确或未按要求填写，我需要注意格式规范！'})

    
            


def complete_task_and_directly_tell(para: dict,context_path:str):

    assert "content" in para.keys()
    assert "product_id" in para.keys()
    n_max_return = 10
    response = para['content']
    product_id = para['product_id']

    product_df = pd.read_csv(CONFIG['database_path'])
    real_name = product_df['商品名称'].tolist()
    real_id = product_df['商品id'].tolist()
    size = product_df['规格'].tolist()

    try:
        assert all([id in real_id for id in product_id])
    except:
        save_to_json(context_path,
                     {"role":"assistant","content":f"注意，你所提供的部分商品id无法在数据库中找到，请仔细检查"})
        assert 1 < 0

    if len(product_id) > n_max_return:
        product_id = product_id[:n_max_return]
        save_to_json(context_path,
                     {"role":"assistant","content":f"由于调用complete_task_and_directly_tell时product_id参数超出允许的最大商品数目:{n_max_return}个，所以只提取前十个商品给用户：{product_id}"})
    
    product = [{"product_id":id,"product_name":real_name[real_id.index(id)]+size[real_id.index(id)]} for id in product_id]

    return response,product
    
async def complete_task_with_order(para: dict,messages:List,_call_openai_api,context_path,wild=False):
    assert "content" in para.keys()
    assert "question" in para.keys()
    assert "introduction" in para.keys()
    if len(para["question"]) != 0:
        assert isinstance(para["question"], list) and all(isinstance(q, str) for q in para["question"])

    meta_data = {"question":para["question"],"introduction":para["introduction"]}
    try:
        json_data = extract_json_simple(para['content'])
    except:
        json_data = para['content']
    
    assert validate_product_structure(json_data)
    #验证方案是否可以下单
    async for calibration_result in cali_product_dict(json_data,meta_data,messages,_call_openai_api,context_path,wild):
        yield calibration_result
    
# 更简洁的版本，如果你不需要DataFrame
def check_product_plan_simple(plan_json: List[Dict]) -> Tuple[bool, str]:
    """
    简化版本的检查函数，只返回bool和字符串
    按供货商汇总问题，避免重复显示
    """
    from collections import defaultdict
    product_data = pd.read_csv(CONFIG["database_path"])
    # 将方案JSON转换为DataFrame以便处理
    plan_df = pd.DataFrame(plan_json)
    plans = plan_df['product_plan'].unique()
    
    overall_passed = True
    result_str = "方案检查结果:\n\n"
    
    for plan_name in plans:
        plan_products = plan_df[plan_df['product_plan'] == plan_name]
        plan_budget = plan_products.iloc[0]['user_budget']
        
        plan_total_cost = 0
        
        # 用于统计的数据结构
        supplier_stats = defaultdict(lambda: {
            'total_value': 0,  # 当前总货值
            'min_value': None,  # 最小发货货值
            'products': [],  # 涉及的商品列表
            'product_names': []  # 商品名称列表
        })
        
        quantity_issues = []  # 起送件数问题
        missing_products = []  # 不存在的商品
        other_issues = []  # 其他问题
        
        for _, plan_row in plan_products.iterrows():
            product_id = plan_row['product_id']
            product_qty = plan_row['product_qty']
            product_cost = plan_row['product_cost']
            
            # 查找商品信息
            product_info = product_data[product_data['商品id'] == product_id]
            
            if product_info.empty:
                missing_products.append({
                    'id': product_id,
                    'name': f"ID:{product_id}"
                })
                continue
            
            product_info = product_info.iloc[0]
            product_name = product_info['商品名称']
            supplier_id = product_info['供货商ID']
            min_value = product_info['供货商最小发货货值']
            min_qty = product_info['起送件数']
            
            item_total = product_qty * product_cost
            plan_total_cost += item_total
            
            # 统计供应商信息
            if supplier_id not in supplier_stats:
                supplier_stats[supplier_id]['min_value'] = min_value
            
            supplier_stats[supplier_id]['total_value'] += item_total
            supplier_stats[supplier_id]['products'].append({
                'id': product_id,
                'name': product_name,
                'value': item_total,
                'qty': product_qty
            })
            supplier_stats[supplier_id]['product_names'].append(product_name)
            
            # 检查起送件数
            if product_qty < min_qty:
                quantity_issues.append({
                    'id': product_id,
                    'name': product_name,
                    'current': product_qty,
                    'required': min_qty,
                    'short': min_qty - product_qty
                })
        
        # 检查预算
        budget_status = "通过"
        budget_short = 0
        if plan_total_cost > plan_budget:
            budget_short = plan_total_cost - plan_budget
            budget_status = f"超出预算{budget_short}元"
            overall_passed = False
        
        # 检查供应商最小货值，汇总问题
        supplier_issues = []
        for supplier_id, stats in supplier_stats.items():
            if stats['total_value'] < stats['min_value']:
                short_value = stats['min_value'] - stats['total_value']
                avg_short = short_value / len(stats['products'])
                
                # 找出这个供应商中货值最低的几个商品
                low_value_products = sorted(stats['products'], key=lambda x: x['value'])[:3]
                
                supplier_issues.append({
                    'supplier_id': supplier_id,
                    'current_value': stats['total_value'],
                    'min_value': stats['min_value'],
                    'short_value': short_value,
                    'product_count': len(stats['products']),
                    'avg_short': avg_short,
                    'product_names': stats['product_names'],
                    'low_value_products': low_value_products
                })
        
        # 生成当前方案的结果字符串
        result_str += f"方案: {plan_name}\n"
        result_str += "=" * 60 + "\n"
        result_str += f"预算: {plan_budget}元\n"
        result_str += f"总费用: {plan_total_cost}元\n"
        result_str += f"预算状态: {budget_status}\n\n"
        
        # 显示不存在的商品
        if missing_products:
            result_str += "⚠️ 不存在的商品:\n"
            for item in missing_products[:5]:  # 最多显示5个
                result_str += f"  - {item['name']} (ID:{item['id']})\n"
            if len(missing_products) > 5:
                result_str += f"  ... 等{len(missing_products)}个商品不存在\n"
            result_str += "\n"
            overall_passed = False
        
        # 显示供应商货值问题汇总
        if supplier_issues:
            result_str += "🚫 供货商最小货值问题:\n"
            for issue in supplier_issues:
                result_str += f"  供货商 {issue['supplier_id']}:\n"
                result_str += f"    • 当前货值: {issue['current_value']}元\n"
                result_str += f"    • 要求货值: {issue['min_value']}元\n"
                result_str += f"    • 还差货值: {issue['short_value']}元\n"
                
                # 显示货值最低的3个商品
                if issue['low_value_products']:
                    result_str += f"    • 货值较低的商品: "
                    low_names = [p['name'] for p in issue['low_value_products'][:3]]
                    result_str += f"{'、'.join(low_names)}"
                    if len(issue['product_names']) > 3:
                        result_str += f" 等{issue['product_count']}个商品"
                    result_str += "\n"
                result_str += "\n"
            
            overall_passed = False
        
        # 显示起送件数问题
        if quantity_issues:
            result_str += "📦 商品起送件数问题:\n"
            
            # 按缺少数量排序
            quantity_issues.sort(key=lambda x: x['short'], reverse=True)
            
            for issue in quantity_issues[:5]:  # 最多显示5个
                result_str += f"  - {issue['name']}: "
                result_str += f"购买{issue['current']}件，要求{issue['required']}件，还差{issue['short']}件\n"
            
            if len(quantity_issues) > 5:
                result_str += f"  ... 等{len(quantity_issues)}个商品起送量不足\n"
            
            result_str += "\n"
            overall_passed = False
        
        # 显示问题统计
        has_issues = (plan_total_cost > plan_budget or
            len(missing_products) > 0 or 
            len(supplier_issues) > 0 or 
            len(quantity_issues) > 0
        )
        
        if has_issues:
            result_str += "📊 问题统计:\n"
            if len(missing_products) > 0:
                result_str += f"  • 不存在的商品: {len(missing_products)}个\n"
            if len(supplier_issues) > 0:
                result_str += f"  • 供货商货值不足: {len(supplier_issues)}个供货商\n"
            if len(quantity_issues) > 0:
                result_str += f"  • 起送量不足的商品: {len(quantity_issues)}个\n"
            if budget_short > 0:
                result_str += f"  • 预算超出: {budget_short}元\n"
            result_str += "\n"
        
        # 方案总结
        if not has_issues:
            result_str += "✅ 方案通过所有检查\n"
        else:
            result_str += "❌ 方案未通过检查\n"
        
        result_str += "=" * 60 + "\n\n"
    
    # 总体总结
    result_str += "📈 总体总结:\n"
    if overall_passed:
        result_str += "🎉 恭喜！所有方案都通过检查，可以执行。\n"
    else:
        result_str += "⚠️ 注意：有方案未通过检查。\n"

    return overall_passed, result_str


def validate_order_plan(product_dict: List[Dict[str, Any]]) -> Dict[str, Tuple[bool, List[str]]]:
    """
    验证订单方案是否满足要求
    
    参数:
        product_dict: 订单方案列表
    
    返回:
        Dict[方案名, Tuple[是否通过, 错误信息列表]]
    """
    product_data = pd.read_csv(CONFIG["database_path"])
    # 创建商品ID到商品信息的映射
    product_info = product_data.set_index('商品id')

    # 按方案分组
    plans = defaultdict(list)
    for item in product_dict:
        plan_name = item['product_plan']
        plans[plan_name].append(item)
    
    # 验证结果字典
    validation_results = {}
    
    for plan_name, plan_items in plans.items():
        errors = []
        
        # 1. 检查每个商品的起送件数
        for item in plan_items:
            product_id = item['product_id']
            order_qty = item['product_qty']
            
            if product_id in product_info.index:
                min_qty = product_info.loc[product_id, '起送件数']
                
                if order_qty < min_qty:
                    errors.append(f"商品ID {product_id}({item['product_name']}) 订购{order_qty}件，低于起送件数{min_qty}")
            else:
                errors.append(f"商品ID {product_id} 不存在于商品数据库中")
        
        # 2. 按供货商分组，检查最低发货货值
        supplier_items = defaultdict(list)
        for item in plan_items:
            if item['product_id'] in product_info.index:
                supplier_id = product_info.loc[item['product_id'], '供货商ID']
                supplier_items[supplier_id].append(item)
        
        for supplier_id, items in supplier_items.items():
            # 计算该供货商的订单总金额
            total_value = 0
            for item in items:
                product_id = item['product_id']
                order_qty = item['product_qty']
                
                if product_id in product_info.index:
                    cost_price = product_info.loc[product_id, '进价']
                    total_value += cost_price * order_qty
            
            # 获取该供货商的最小发货货值
            # 从第一个商品获取（同一个供货商的最小发货货值应该相同）
            first_product_id = items[0]['product_id']
            min_order_value = product_info.loc[first_product_id, '供货商最小发货货值']
            
            if total_value < min_order_value:
                errors.append(f"供货商 {supplier_id} 订单金额{total_value:.2f}元，低于最小发货货值{min_order_value}元")
        
        # 判断方案是否通过
        is_valid = len(errors) == 0
        
        # 如果没有错误，添加成功信息
        if is_valid:
            errors.append("方案验证通过")
        
        validation_results[plan_name] = (is_valid, errors)
    
    return validation_results

def format_validation_results(results: Dict[str, Tuple[bool, List[str]]]) -> str:
    """
    格式化验证结果输出
    """
    output_lines = ["📊 订单方案验证结果", "=" * 50]
    
    for plan_name, (is_valid, errors) in results.items():
        status = "✅ 通过" if is_valid else "❌ 存在不符合要求的地方，请修正"
        output_lines.append(f"\n方案: {plan_name} ({status})")
        output_lines.append("-" * 40)
        
        for error in errors:
            output_lines.append(f"  {error}")
    
    return "\n".join(output_lines)

def extract_json_simple(text: str):
    """
    简单实用的JSON提取函数
    
    使用场景：AI响应中可能包含JSON
    返回：第一个有效的JSON对象或数组
    """
    
    # 清理文本
    text = text.strip()
    
    # 1. 尝试直接解析
    try:
        return json.loads(text)
    except:
        pass
    
    # 2. 查找代码块中的JSON
    code_match = re.search(r'```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```', text, re.DOTALL)
    if code_match:
        try:
            return json.loads(code_match.group(1))
        except:
            pass
    
    # 3. 查找第一个完整的JSON对象
    # 使用栈匹配大括号
    stack = []
    start = -1
    
    for i, char in enumerate(text):
        if char in '{[':
            if not stack:
                start = i
            stack.append(char)
        elif char in '}]':
            if stack:
                if (char == '}' and stack[-1] == '{') or (char == ']' and stack[-1] == '['):
                    stack.pop()
                    if not stack and start != -1:
                        json_str = text[start:i+1]
                        try:
                            return json.loads(json_str)
                        except:
                            # 尝试修复
                            json_str = json_str.replace("'", '"')
                            json_str = json_str.replace("True", "true")
                            json_str = json_str.replace("False", "false")
                            json_str = json_str.replace("None", "null")
                            try:
                                return json.loads(json_str)
                            except:
                                start = -1
                                continue
    
    # 4. 最后尝试：查找类似JSON的文本
    json_match = re.search(r'(\{.*?\})', text, re.DOTALL)
    if json_match:
        json_str = json_match.group(1)
        # 尝试修复常见问题
        json_str = json_str.replace("'", '"')
        try:
            return json.loads(json_str)
        except:
            pass
    
    raise ValueError("在文本中未找到有效的JSON")

def clean_system_messages_simple(messages):
    """
    简洁版本：
    1. 保留最后一个position为main的system消息
    2. 保留最后一个不存在position键值对的system消息
    3. 保持原始消息顺序
    """
    if not messages:
        return []
    
    # 用于记录要保留的消息
    main_system_msg = None
    no_position_system_msg = None
    
    # 第一遍：找出要保留的两个系统消息
    for msg in messages:
        if not isinstance(msg, dict):
            continue
            
        role = msg.get("role", "")
        if role != "system":
            continue
            
        # 检查是否有position键
        if "position" in msg:
            if msg.get("position") == "main":
                main_system_msg = msg
        else:
            no_position_system_msg = msg
    
    # 第二遍：按原始顺序构建结果
    result = []
    
    for msg in messages:
        if not isinstance(msg, dict):
            continue
            
        role = msg.get("role", "")
        
        if role == "system":
            # 只保留我们之前标记的两条消息
            if msg is main_system_msg or msg is no_position_system_msg:
                result.append(msg)
        else:
            # 非system消息都保留
            result.append(msg)
    
    return result


def save_to_json(json_path,save_dict):
    if os.path.exists(json_path):
        with open(json_path, 'r', encoding='utf-8') as f:
            context = json.load(f)
    
    else:
        context = []
    
    context.append(save_dict)

    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(context, f, ensure_ascii=False, indent=2)

def read_json(json_path):
    if os.path.exists(json_path):
        with open(json_path, 'r', encoding='utf-8') as f:
            context = json.load(f)
        context = clean_system_messages_simple(context)
        if len(context) > 40:
            context = context[-40:]

    else:
        context = []
    
    return context


def get_error_info(e: Exception) -> dict:
    """获取详细的错误信息"""
    error_msg = str(e)
    
    # 如果是空消息，生成更有意义的消息
    if not error_msg:
        # 从堆栈中提取信息
        tb = traceback.extract_tb(e.__traceback__)
        if tb:
            last_frame = tb[-1]
            error_msg = f"{e.__class__.__name__} at {last_frame.filename}:{last_frame.lineno}"
        else:
            error_msg = f"{e.__class__.__name__} 发生"
    
    return {
        "type": e.__class__.__name__,
        "message": error_msg,
        "traceback": traceback.format_exc() if os.getenv("DEBUG") else None
    }

def has_json_structure_basic(text: str) -> bool:
    """
    快速检查字符串是否可能包含JSON结构
    """
    text = text.strip()
    
    # 特征1: 以 { 开头，以 } 结尾（对象）
    if text.startswith('{') and text.endswith('}'):
        return True
    
    # 特征2: 以 [ 开头，以 ] 结尾（数组）
    if text.startswith('[') and text.endswith(']'):
        return True
    
    # 特征3: 包含典型的JSON结构
    patterns = [
        r'"[^"]*"\s*:\s*[^,}\]]+',  # 键值对: "key": value
        r'\{[^{}]*"[^"]*"\s*:\s*[^,}]*[},]',  # 简单对象
        r'\[[^\[\]]*\{[^}]*\}[^\[\]]*\]',  # 数组包含对象
    ]
    
    for pattern in patterns:
        if re.search(pattern, text, re.DOTALL):
            return True
    
    return False