from fastmcp import FastMCP
from typing import Annotated, List
from pydantic import Field
import pandas as pd
import random
from service.logic.config.load_config import load_config
from service.logic.pure_algo.subagents.store_keeper.store_keeper import OpenAIAgent_STORE_KEEPER
import asyncio
from utils.logger import logger
CONFIG = load_config()


async def call_store_keeper_scripts(
    requirements: Annotated[
        List[dict], 
        Field(description="调用仓库管理员的需求的列表，最多支持同时对五个商品类别的仓库管理员发出需求")
    ],
    para_main: dict=None
) -> str:
    """
    从数据库中检索符合要求的商品，形成清单或者结论。
    
    Args:
        requirements: 需求列表，每个分类有一个专有的管理员，该列表中每一个元素都为一个形如{"category_level":一级类被还是二级类别,"category":类别名称,"content":查询需求}的字典
        para_main: 一些有必要知道的信息，比如业务员id、session_id、经纬度等信息

    Returns:
        格式化的汇总消息（字符串）
    """

    max_num_of_requirement = 5
    final_report = ''
    
    # 首先检查格式，不符合格式直接返回
    try:
        assert isinstance(requirements,list)
    except:
         return '注意，"requirements"需求列表参数需要为列表类型'

    try:
        assert all(["category" in item.keys() for item in requirements])
    except:
        return '注意，需求列表中需要指定"category"参数'
    try:
        assert all(["content" in item.keys() for item in requirements])
    except:
        return '注意，需求列表中需要指定"content"参数'
    try:
        assert all(["category_level" in item.keys() for item in requirements])
    except:
        return '注意，需求列表中需要指定"category_level"参数'
    
    try:
        assert all([isinstance(item["category"],str) for item in requirements])
    except:
        return '注意，需求列表中的"category"参数需要为str类型'
    
    try:
        assert all([isinstance(item["content"],str) for item in requirements])
    except:
        return '注意，需求列表中的"content"参数需要为str类型'
    
    try:
        assert all([item["category_level"] in ["1","2",""] for item in requirements])
    except:
        return '注意，需求列表中的"category_level"参数只能设置为"1"或"2"或""，其中"1"代表一级类别，"2"代表二级类别,""代表不做类别限制'
    

    # 确保所有的商品都在分类的列表中
    product_data = pd.read_csv(CONFIG["database_path"])
    all_second_level_category = list(set(product_data['二级分类'].tolist()))
    all_first_level_category = list(set(product_data['一级分类'].tolist()))
    # 初始化一个列表，用于收集所有未找到的分类名称
    not_found_categories = []
    
    # 逐一检查每个需求中的分类
    for item in requirements:
        if item["category"] == "" or item["category_level"] == "":# 如果有明确指向某个类别的数据，则进行检查
            if item["category"] == "1":
                if item["category"] not in all_first_level_category:
                    not_found_categories.append(item["category"])
            if item["category"] == "2":
                if item["category"] not in all_second_level_category:
                    not_found_categories.append(item["category"])
    # 如果存在未找到的分类，则构造详细的错误信息
    if not_found_categories:
        # 使用 join 方法将列表中的分类名称用顿号连接起来，形成自然语言
        error_details = "、".join(not_found_categories)
        return f'注意，以下分类名称在数据库中未找到，请检查它们是否与数据库中的名称完全一致：{error_details}\n可能错误的原因为：（1）一级类别和二级类别混淆；（2）输入的类别名称并没有和系统提示词中提供的一级分类和二级分类的名称严格一致（不能编造分类，只能在已有的分类中选择）。'

    
    
    # 定义每个任务的超时时间（秒）
    TASK_TIMEOUT = 120
    
    try:
        # 处理数量限制
        if len(requirements) > max_num_of_requirement:
            original_count = len(requirements)
            requirements = requirements[:max_num_of_requirement]
            final_report += f"注意：超过{max_num_of_requirement}个类别限制（实际{original_count}个），选择其中前{max_num_of_requirement}个类别进行查询。如需全面查询，请在下一次调用时进一步查询！\n\n"

        # 创建任务列表
        tasks = []
        
        for index, requirement in enumerate(requirements):
            base_url = CONFIG["base_url"]
            api_key = CONFIG["api_key"]
            salesman_id = para_main["salesman_id"]
            session_id = para_main["session_id"]
            request_id = str(index)
            category = requirement["category"]
            category_level = requirement["category_level"]
            model = CONFIG["model"]
            
            # 创建agent实例
            agent = await OpenAIAgent_STORE_KEEPER.create(
                base_url=base_url,
                api_key=api_key, 
                salesman_id=salesman_id,
                session_id=session_id,
                request_id=request_id,
                category=category,
                category_level=category_level,
                model=model
            )
            
            # 创建任务并添加超时控制
            task_coroutine = agent.multi_chat(
                user_input=requirement['content'],
                context_path=CONFIG['store_keeper_context_path'],
                longitude="111.111",
                latitude="22.22",
                max_round=20
            )
            
            # 包装任务以添加超时处理
            async def execute_single_task(idx, req, task_coro):
                try:
                    # 设置单个任务超时[2,4](@ref)
                    result = await asyncio.wait_for(task_coro, timeout=TASK_TIMEOUT)
                    return idx, req, result, None, "success"
                except asyncio.TimeoutError:
                    # 处理超时情况
                    timeout_msg = f"查询超时（>{TASK_TIMEOUT}秒），请检查网络或稍后重试"
                    return idx, req, {"result": timeout_msg}, "timeout", "timeout"
                except Exception as e:
                    # 处理其他异常
                    error_msg = f"查询过程出错: {str(e)}"
                    return idx, req, {"result": error_msg}, str(e), "error"

            # 将包装后的任务加入列表
            wrapped_task = execute_single_task(index, requirement, task_coroutine)
            tasks.append(wrapped_task)

        # 并发执行所有任务[2,3](@ref)
        task_results = await asyncio.gather(*tasks, return_exceptions=False)

        # 处理任务结果
        successful_count = 0
        timeout_count = 0
        error_count = 0
        
        for idx, req, result, error_info, status in task_results:
            # 更新统计信息
            if status == "success":
                successful_count += 1
            elif status == "timeout":
                timeout_count += 1
            elif status == "error":
                error_count += 1
            
            # 构建报告段落
            final_report += f"\n第{idx+1}个需求：{req['content']}"
            final_report += f"\n查询的商品类别：{req['category']}"
            final_report += f"\n执行状态：{'成功' if status == 'success' else '超时' if status == 'timeout' else '出错'}"
            
            if status == "success":
                final_report += f"\n数据库管理员反馈的信息：\n{result['result']}"
            else:
                final_report += f"\n详细说明：{result['result']}"
            
            final_report += "\n" + "="*50 + "\n"

        # 添加执行摘要
        summary = f"\n执行摘要：\n成功：{successful_count}个 | 超时：{timeout_count}个 | 出错：{error_count}个\n"
        if timeout_count > 0 or error_count > 0:
            summary += "建议：部分查询未能完成，请检查网络连接或稍后重试超时的查询。"
        
        final_report = summary + final_report

        return final_report

    except Exception as e:
        # 全局异常处理
        error_detail = f"查询过程发生全局错误: {str(e)}"
        logger.error(error_detail)
        return f"系统错误：{error_detail}\n请检查系统配置或联系管理员。"


async def main():
    final_report = await call_store_keeper_scripts([{"category_level":"2","category":"清洁用品","content":"为我推荐适合老年人日常使用的主流品牌清洁用品组合，预算350元，要求安全易用。"}])
    print(final_report)

if __name__ == "__main__":
    asyncio.run(main())


# {"category_level":"2","category":"清洁用品","content":"为我推荐适合老年人日常使用的主流品牌清洁用品组合，预算350元，要求安全易用。"}

#[{"category_level":"2","category":"草本植物凉茶","content":"为我查询凉茶的主要品牌"},{"category_level":"1","category":"冷饮冻食","content":"为我查询牛奶的各个品牌的价格区间"},{"category_level":"1","category":"方便速食","content":"为我返回十个不同类型的“统一”牌的方便面产品"}]