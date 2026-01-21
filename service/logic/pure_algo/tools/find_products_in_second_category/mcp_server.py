from fastmcp import FastMCP
from typing import Annotated, List,TypedDict
from pydantic import Field
import pandas as pd
import random
from service.logic.config.load_config import load_config
CONFIG = load_config()

# 创建 MCP 服务器实例
mcp = FastMCP("ProductCatalog")


@mcp.tool(
    description='''【功能】从数据库中检索属于特定二级分类的商品信息，按供货商分组返回。

【调用时机】当用户询问特定类别下的商品信息、供货商情况或商品详情时使用。

【参数说明】
- category_ids: 二级分类ID列表（整数），最多10个ID

【示例】
假如以{"tool":需要调用的工具, "arguments":输入参数}的形式调用工具，则需要以下形式打印输出从而调用工具
用户: 请查询食品类别的商品
回答: {"tool": "find_products_in_second_category", "arguments": {"category_ids": [77,78]}}

用户: 帮我找一下分类ID为5和8的商品
回答: {"tool": "find_products_in_second_category", "arguments": {"category_ids": [5,8]}}

注意，实际的工具调用格式需参考正式的指令，这里只是提供一个方便理解的例子。
'''
)
async def find_products_in_second_category_scripts(
    category_ids: Annotated[
        List[int], 
        Field(description="二级分类ID列表，最多支持10个ID")
    ]
) -> str:
    """
    从数据库中检索属于特定二级分类的商品信息，按供货商分组返回。
    
    Args:
        category_ids: 二级分类ID列表，系统会自动处理最多10个ID
        
    Returns:
        格式化字符串，包含按供货商分组的商品信息和统计摘要
    """
    max_search_num = 10
    out_of_limit_prompt = ""
    
    try:
        # 处理ID数量限制
        if len(category_ids) > max_search_num:
            category_ids = random.sample(category_ids, max_search_num)
            out_of_limit_prompt = f"注意：超过{max_search_num}个类别限制，随机选择其中{max_search_num}个类别查询\n"
        
        # 读取数据
        product_data = pd.read_csv(CONFIG["database_path"])
        
        # 过滤数据
        filtered_data = product_data.loc[product_data['二级分类ID'].isin(category_ids), :]
        selected_columns = [
            "商品名称", "商品id", "品牌", "规格", "进价", "二级分类", 
            "供货商ID", "供货商最小发货货值", "起送件数"
        ]
        product_subset = filtered_data[selected_columns]
        product_subset = product_subset.sort_values(by="供货商ID")
        
        # 构建结果字符串
        result_lines = []
        
        if out_of_limit_prompt:
            result_lines.append(out_of_limit_prompt)
        
        # 统计信息
        result_lines.append("=== 查询结果统计 ===")
        result_lines.append(f"查询分类ID: {category_ids}")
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
                       f"二级分类：{row['二级分类']} | 起送件数：{row['起送件数']}")
                result_lines.append(line)
            
            result_lines.append("")  # 空行分隔
        
        return "\n".join(result_lines)
        
    except Exception as e:
        return f"查询出错: {str(e)}"

# 运行服务器
if __name__ == "__main__":
    mcp.run(transport="sse", host="0.0.0.0", port=8004)



