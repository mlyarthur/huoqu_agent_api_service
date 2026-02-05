from fastmcp import FastMCP
from typing import Annotated, List
from pydantic import Field
import pandas as pd
import random
from service.logic.config.load_config import load_config
CONFIG = load_config()


async def find_products_in_second_category_scripts(
    categories: Annotated[
        List[str], 
        Field(description="二级分类ID列表，最多支持10个ID")
    ]
) -> str:
    """
    从数据库中检索属于特定二级分类的商品信息，按供货商分组返回。
    
    Args:
        category_ids: 二级分类名称列表，系统会自动处理最多10个二级分类
        
    Returns:
        格式化字符串，包含按供货商分组的商品信息和统计摘要
    """
    max_search_num = 10
    out_of_limit_prompt = ""
    
    try:
        # 处理ID数量限制
        if len(categories) > max_search_num:
            categories = categories[:max_search_num]
            out_of_limit_prompt = f"注意：超过{max_search_num}个类别限制，选择其中前{max_search_num}个类别{categories}进行查询，如果需要全面查询，则请在下一次调用工具时进一步查询！\n"
        
        # 读取数据
        product_data = pd.read_csv(CONFIG["database_path"])
        # 去除库存不满足最小发货件数的商品
        product_data = product_data[product_data['库存'] >= product_data['起送件数']]

        # 过滤数据
        filtered_data = product_data.loc[product_data['二级分类'].isin(categories), :]
        selected_columns = [
            "商品名称", "商品id", "品牌", "规格", "进价", "二级分类", 
            "供货商ID", "供货商最小发货货值", "起送件数","库存"
        ]
        product_subset = filtered_data[selected_columns]
        product_subset = product_subset.sort_values(by="供货商ID")
        
        # 构建结果字符串
        result_lines = []
        
        if out_of_limit_prompt:
            result_lines.append(out_of_limit_prompt)
        
        # 统计信息
        result_lines.append("=== 查询结果统计 ===")
        result_lines.append(f"查询分类: {categories}")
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
                line = (f"  - 商品名称：{row['商品名称']} | 商品id：{row['商品id']} | "
                       f"品牌：{row['品牌']} | 规格：{row['规格']} | 售价：{row['进价']} | "
                       f"二级分类：{row['二级分类']} | 起送件数：{row['起送件数']} | 库存：{row['库存']}")
                result_lines.append(line)
            
            result_lines.append("")  # 空行分隔
        
        return "\n".join(result_lines)
        
    except Exception as e:
        return f"查询出错: {str(e)}"




