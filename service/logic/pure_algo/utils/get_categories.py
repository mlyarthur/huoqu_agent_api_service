from db.async_db_operations import get_all_category_orm
from collections import defaultdict
from utils.logger import logger
from typing import Callable, Any, Optional
import asyncio

async def safe_query(
    coro_func: Callable,  # 接收函数
    *args,
    timeout: int = 2,
    max_retries: int = 5,
    **kwargs
) -> Any:
    """
    安全执行异步查询，支持重试
    
    Args:
        coro_func: 异步函数
        *args: 函数参数
        timeout: 单次请求超时时间
        max_retries: 最大重试次数
        **kwargs: 函数关键字参数
    
    Returns:
        函数执行结果，失败返回[]
    """
    for attempt in range(1, max_retries + 1):
        try:
            # 每次重试都重新调用函数创建新的 coroutine
            coro = coro_func(*args, **kwargs)
            if not asyncio.iscoroutine(coro):
                # 如果函数返回的不是 coroutine，直接返回结果
                return coro
            return await asyncio.wait_for(coro, timeout=timeout)
            
        except asyncio.TimeoutError:
            if attempt < max_retries:
                logger.warning(f"查询超时，正在进行第 {attempt} 次重试（共 {max_retries} 次）")
                await asyncio.sleep(attempt * 0.5)
            else:
                logger.warning(f"查询超时，已重试 {max_retries} 次，返回空列表")
                return []
                
        except Exception as e:
            if attempt < max_retries:
                logger.warning(f"查询失败：{str(e)}，正在进行第 {attempt} 次重试")
                await asyncio.sleep(attempt * 0.5)
            else:
                logger.warning(f"查询失败：{str(e)}，已重试 {max_retries} 次，返回空列表")
                return []
    
    return []  # 理论上不会执行到这里

async def get_all_categories_text():
    # 此函数返回的结果不应该为空

    all_categories = await safe_query(get_all_category_orm)
    # 构建一级分类字典 {id: name}
    level1_dict = {item['id']: item['category_name'] for item in all_categories if item['level'] == 1}

    # 构建二级分类映射 {parent_id: [二级分类名称列表]}
    level2_dict = defaultdict(list)
    for item in all_categories:
        if item['level'] == 2:
            level2_dict[item['parent_id']].append(item['category_name'])

    # 直接使用原始二级分类名称，不进行任何映射
    output_lines = []
    for level1_id, level1_name in level1_dict.items():
        raw_cats = level2_dict.get(level1_id, [])
        
        if raw_cats:
            # 直接去重、排序
            unique_cats = sorted(set(raw_cats))
            
            output_lines.append(f'一级分类：{level1_name}')
            output_lines.append(f'一级分类({level1_name})下的二级分类：{"、".join(unique_cats)}\n')
    output = '\n'.join(output_lines)
    output += f"\n\n请注意，所有需要查看数据库分类的工具，其分类需要严格遵循以上提供的分类名称以及分类等级，不得随意编造不存在的类别！"
    return output


async def get_second_categories_text_id_and_name():
    """
    紧凑格式的分类信息
    """
    all_categories = await safe_query(get_all_category_orm)
    
    # 构建分类结构
    level1_dict = {}
    level2_dict = {}
    
    for item in all_categories:
        if item['level'] == 1:
            level1_dict[item['id']] = item['category_name']
        elif item['level'] == 2:
            parent_id = item.get('parent_id')
            if parent_id not in level2_dict:
                level2_dict[parent_id] = []
            level2_dict[parent_id].append(f"{item['id']}（{item['category_name']}）")
    
    # 构建输出
    output_lines = []
    
    for level1_id, level1_name in sorted(level1_dict.items(), key=lambda x: x[1]):
        output_lines.append(f"一级分类名称：{level1_name}")
        
        second_cats = level2_dict.get(level1_id, [])
        if second_cats:
            # 对二级分类按名称排序
            second_cats_sorted = sorted(second_cats, key=lambda x: x.split('（')[1].rstrip('）'))
            output_lines.append(f"所属二级分类：{'、'.join(second_cats_sorted)}")
        else:
            output_lines.append("所属二级分类：无")
        
        output_lines.append("")  # 空行分隔
    
    return '\n'.join(output_lines)




async def get_all_categories_list():
    # 此函数返回的结果不应该为空
    all_categories = await safe_query(get_all_category_orm)
    all_first_level_category = [item["category_name"] for item in all_categories if item["level"] == 1]
    all_second_level_category = [item["category_name"] for item in all_categories if item["level"] == 2]


    return {"all_first_level_category":all_first_level_category,
            "all_second_level_category":all_second_level_category}




async def main():

    # categories_text = await get_all_categories_text()
    # print(categories_text)

    # categories_list = await get_all_categories_list()
    # print(categories_list)

    second_categories_text = await get_second_categories_text_id_and_name()
    print(second_categories_text)

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
    
