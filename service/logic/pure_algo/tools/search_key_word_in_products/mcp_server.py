from fastmcp import FastMCP
from typing import Annotated, List
from pydantic import Field
import pandas as pd
import random
from service.logic.config.load_config import load_config
from fuzzywuzzy import fuzz, process

CONFIG = load_config()

# 创建 MCP 服务器实例
mcp = FastMCP("ProductCatalog")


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



@mcp.tool(
    description='''【功能】
从商品库中指定分类下的所有商品中精准匹配包含特定关键词的商品信息。该函数会扫描所有商品的名称、品牌和规格，返回与关键词匹配的商品列表，帮助您快速定位目标商品。
【调用时机】
当用户询问包含特定关键词（如商品名称、品牌、规格中的字词）的商品信息时使用。特别适用于用户有明确搜索目标但不确定具体分类的场景。
【参数说明】
keyword: 字符串。需要搜索的关键词，例如“肥皂”或“康师傅”。
category_ids: 整数列表。限定搜索范围的二级分类ID列表。若希望在全部分类中搜索，请传入空列表 []。
【调用格式示例】
假设工具调用格式为 {"tool": "工具名", "arguments": 参数字典}，则调用示例如下：
用户: 我需要你为我寻找肥皂相关产品
回答: {"tool": "search_key_word_in_products", "arguments": {"keyword": "肥皂", "category_ids": [1]}}
用户: 我需要你为我寻找所有康师傅的产品
回答: {"tool": "search_key_word_in_products", "arguments": {"keyword": "康师傅", "category_ids": []}}
'''
)
async def search_key_word_in_products_scripts(
    keyword: Annotated[
        str, 
        Field(description="需要检索的关键词")
    ],
    category_ids: Annotated[
        List[int], 
        Field(description="二级分类ID列表（搜索范围）")
    ]
) -> str:
    '''
    从数据库中检索包含关键词的商品信息，按供货商分组返回
    
    参数:
        keyword: 搜索关键词
        category_ids: 搜索范围，空列表表示全局搜索
    '''
    
    try:
        # 1. 加载数据并过滤范围
        product_data = pd.read_csv(CONFIG["database_path"])
        
        if len(category_ids) > 0:
            product_data = product_data.loc[product_data['二级分类ID'].isin(category_ids), :]
        
        # 2. 执行关键词搜索
        matched_products = comprehensive_search(product_data, keyword)
        
        if matched_products.empty:
            return f"关键词 '{keyword}' 未检索到相关商品。可以尝试一下全局搜索。"
        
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

# 运行服务器
if __name__ == "__main__":
    mcp.run(transport="sse", host="0.0.0.0", port=8004)
