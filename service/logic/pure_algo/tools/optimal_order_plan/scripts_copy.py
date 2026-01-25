from fastmcp import FastMCP
from typing import Annotated, List
from pydantic import Field
import pandas as pd
import random
from service.logic.config.load_config import load_config
from fuzzywuzzy import fuzz, process
import json
from typing import Tuple, List, Dict, Any
import pulp
import math
CONFIG = load_config()

def validate_product_schema(data: Dict[str, Any]) -> Tuple[bool, str]:
    """
    验证商品方案JSON数据结构
    返回: (是否验证通过, 验证结果信息)
    """
    # 检查顶层结构
    if not isinstance(data, dict):
        return False, "顶层数据必须是字典类型"
    
    if "content" not in data:
        return False, "缺少必需的顶层键 'content'"
    
    if not isinstance(data["content"], list):
        return False, "'content' 必须是列表类型"
    
    # 检查每个方案
    for i, plan in enumerate(data["content"]):
        if not isinstance(plan, dict):
            return False, f"方案 {i} 必须是字典类型"
        
        # 检查必需键是否存在
        required_keys = ["product_plan", "user_budget", "advantage", "product"]
        for key in required_keys:
            if key not in plan:
                return False, f"方案 {i} 缺少必需的键 '{key}'"
        
        # 检查 product_plan 类型
        if not isinstance(plan["product_plan"], str):
            return False, f"方案 {i} 的 'product_plan' 必须是字符串类型"
        
        # 检查 user_budget 类型
        if not isinstance(plan["user_budget"], int):
            return False, f"方案 {i} 的 'user_budget' 必须是整数类型"
        
        # 检查 advantage 类型
        if not isinstance(plan["advantage"], str):
            return False, f"方案 {i} 的 'advantage' 必须是字符串类型"
        
        # 检查 product 列表类型
        if not isinstance(plan["product"], list):
            return False, f"方案 {i} 的 'product' 必须是列表类型"
        
        # 检查每个商品信息
        for j, product in enumerate(plan["product"]):
            if not isinstance(product, dict):
                return False, f"方案 {i} 的商品 {j} 必须是字典类型"
            
            product_required_keys = ["product_id", "product_name", "product_weight", "product_cost","spend_upper_bound","spend_lower_bound","must_buy"]
            for p_key in product_required_keys:
                if p_key not in product:
                    return False, f"方案 {i} 的商品 {j} 缺少必需的键 '{p_key}'"
            
            # 检查商品ID类型
            if not isinstance(product["product_id"], int):
                return False, f"方案 {i} 的商品 {j} 的 'product_id' 必须是整数类型"
            
            # 检查商品名称类型
            if not isinstance(product["product_name"], str):
                return False, f"方案 {i} 的商品 {j} 的 'product_name' 必须是字符串类型"
            
            # 检查商品重要性类型和范围
            if not isinstance(product["product_weight"], (int, float)):
                return False, f"方案 {i} 的商品 {j} 的 'product_weight' 必须是数字类型"
            
            if not (0 <= product["product_weight"] <= 1):
                return False, f"方案 {i} 的商品 {j} 的 'product_weight' 必须在0-1之间"
            # 检查商品花销的上下限
            if not isinstance(product["spend_upper_bound"], (int,float)) and product["spend_upper_bound"] is not None:
                return False, f"方案 {i} 的商品 {j} 的 'spend_upper_bound' 必须是数字类型或Null"

            if not isinstance(product["spend_lower_bound"], (int,float)) and product["spend_lower_bound"] is not None:
                return False, f"方案 {i} 的商品 {j} 的 'spend_lower_bound' 必须是数字类型或Null"

            if product["spend_lower_bound"] is not None and product["spend_upper_bound"] is not None:
                if not (0 <= product["spend_lower_bound"] <= product["spend_upper_bound"]):
                    return False, f"方案 {i} 的商品 {j} 的 'spend_lower_bound' 必须小于等于 'spend_upper_bound'"

            # 检查商品单价类型
            if not isinstance(product["product_cost"], (int, float)):
                return False, f"方案 {i} 的商品 {j} 的 'product_cost' 必须是数字类型"
            
            # 检查商品必买标志
            if not isinstance(product["must_buy"], (bool)):
                return False, f"方案 {i} 的商品 {j} 的 'must_buy' 必须是bool类型"
    
    return True, "满足"

def check_ids_all(real_product_ids, product_ids):
    # 检查product_ids中的每个id是否都在real_product_ids中
    for pid in product_ids:
        if pid not in real_product_ids:
            return (False, f"ID {pid} 不在real_product_ids中")
    return (True, "满足")

def _format_optimization_result(model, product_list, x_vars, user_budget):
    """格式化优化结果"""
    
    # 提取采购方案
    purchase_plan = []
    total_cost = 0
    total_weighted_cost = 0
    
    for product in product_list:
        product_id = product['product_id']
        quantity = pulp.value(x_vars[product_id]) or 0
        
        if quantity > 0:
            cost = quantity * product['product_cost']
            weighted_cost = quantity * product['product_cost'] * product['product_weight']
            min_quantity = product.get('product_moq', 1)
            
            purchase_plan.append({
                'product_id': product_id,
                'product_name': product['product_name'],
                'purchase_quantity': int(quantity),
                'unit_cost': product['product_cost'],
                'total_cost': cost,
                'weight': product['product_weight'],
                'weighted_cost': weighted_cost,
                'min_quantity': min_quantity,
                'meets_moq': quantity >= min_quantity,
                'must_buy': product.get('must_buy', False)
            })
            
            total_cost += cost
            total_weighted_cost += weighted_cost
    
    # 计算预算占比
    if total_cost > 0:
        for item in purchase_plan:
            item['budget_percentage'] = (item['total_cost'] / total_cost) * 100
    
    # 按权重排序
    purchase_plan_sorted = sorted(purchase_plan, 
                                key=lambda x: x['weight'], 
                                reverse=True)
    
    # 构建返回结果
    result = {
        'purchase_plan': purchase_plan,
        'purchase_plan_sorted_by_weight': purchase_plan_sorted,
        'summary': {
            'total_cost': total_cost,
            'total_weighted_cost': total_weighted_cost,
            'budget': user_budget,
            'budget_remaining': user_budget - total_cost,
            'budget_utilization': (total_cost / user_budget) * 100,
            'products_purchased': len(purchase_plan),
            'must_buy_products_count': len([p for p in purchase_plan if p['must_buy']]),
            'must_buy_products_cost': sum(p['total_cost'] for p in purchase_plan if p['must_buy'])
        },
        'constraint_check': {
            'all_must_buy_included': all(any(p['product_id'] == item['product_id'] 
                                           for item in purchase_plan) 
                                       for p in product_list if p.get('must_buy', False)),
            'all_meet_moq': all(item['meets_moq'] for item in purchase_plan)
        }
    }
    
    return result

def optimize_product_purchase(
    product_list: List[Dict], 
    user_budget: float,
    lambda_param: float = 0.001,
    lambda_variety:float = 0.2,
    lambda_commission:float = 1.0
) -> Tuple[bool, any]:
    """
    优化商品采购方案 - 支持must_buy约束和权重优先级
    
    参数:
    product_list: 商品列表，每个商品包含完整信息
    user_budget: 用户预算
    lambda_param: 权衡系数，控制预算使用优先级
    
    返回:
    tuple: (成功标志, 结果信息/错误原因)
    """
    try:
        # 1. 数据验证
        if not product_list:
            return False, "商品列表为空"
        
        if user_budget <= 0:
            return False, "预算必须大于0"
        
        # 检查必须购买的商品
        must_buy_products = [p for p in product_list if p.get('must_buy', False)]
        
        # 2. 创建线性规划问题
        model = pulp.LpProblem("Product_Purchase_Optimization", pulp.LpMaximize)
        
        # 3. 创建决策变量
        x_vars = {}  # 商品采购数量（整数变量）
        z_vars = {}  # 商品是否采购（0-1变量）
        
        for product in product_list:
            product_id = product['product_id']
            # 商品采购数量（整数变量），下限为0
            x_vars[product_id] = pulp.LpVariable(
                f"x_{product_id}", lowBound=0, cat='Integer'
            )
            # 商品是否采购（0-1变量）
            z_vars[product_id] = pulp.LpVariable(
                f"z_{product_id}", cat='Binary'
            )
        
        # 预算差值变量
        delta = pulp.LpVariable("delta", lowBound=0)
        
        # 4. 构建目标函数
        # 4.1 最大化加权总成本
        weighted_total_cost = pulp.lpSum([
            product['product_weight'] * product['product_cost'] * x_vars[product['product_id']]
            for product in product_list
        ])
        # 4.2 增加商品种类奖励
        variety_bonus = pulp.lpSum([z_vars[product['product_id']] for product in product_list]) 
        # 4.3 加入佣金奖励
        commission_bonus = pulp.lpSum([product['product_commission'] * x_vars[product['product_id']] for product in product_list])

        # 最终目标函数：最大化加权成本 + λ_variety ×多样性奖励 - λ_delta × 预算差值
        # lambda_variety*user_budget*variety_bonus的含义为，每新增一个商品，等于增加lambda_variety倍的weighted_total_cost带来的奖励，也意味着宁愿损失lambda_variety的总成本，也要把商品数目加一个，这是可以接受的，因为lambda_variety在0.1-0.2的水平
        model += weighted_total_cost + lambda_variety*user_budget*variety_bonus - lambda_param * delta + lambda_commission*commission_bonus
        
        # 5. 添加约束条件
        M = 2*user_budget  # 大M常数
        
        # 5.1 预算约束
        total_cost = pulp.lpSum([
            product['product_cost'] * x_vars[product['product_id']]
            for product in product_list
        ])
        model += total_cost <= user_budget, "Budget_Constraint"
        
        # 5.2 预算差值定义
        model += delta == user_budget - total_cost, "Budget_Difference"
        
        # 5.3 商品起送件数约束
        for product in product_list:
            product_id = product['product_id']
            min_quantity = product.get('product_moq', 1)  # 默认最小起送量为1
            
            # 如果采购该商品，数量必须 ≥ 起送件数
            model += x_vars[product_id] >= min_quantity * z_vars[product_id], \
                    f"Min_Order_Quantity_{product_id}"
            # 如果不采购，数量必须为0
            model += x_vars[product_id] <= M * z_vars[product_id], \
                    f"Zero_If_Not_Purchased_{product_id}"
        
        # 5.4 must_buy约束：必须购买的商品
        for product in must_buy_products:
            product_id = product['product_id']
            min_quantity = product.get('product_moq', 1)
            
            # 必须采购该商品
            model += z_vars[product_id] == 1, f"Must_Buy_Flag_{product_id}"
            # 购买数量必须至少达到起送量
            model += x_vars[product_id] >= min_quantity, f"Must_Buy_Min_Qty_{product_id}"
        
        # 5.5 供应商约束（如果存在供应商信息）
        if any('supplier_id' in p for p in product_list):
            supplier_vars = {}
            suppliers = list(set(p['supplier_id'] for p in product_list if 'supplier_id' in p))
            
            for supplier_id in suppliers:
                supplier_vars[supplier_id] = pulp.LpVariable(
                    f"supplier_{supplier_id}", cat='Binary'
                )
            
            for supplier_id in suppliers:
                supplier_products = [p for p in product_list if p.get('supplier_id') == supplier_id]
                if supplier_products:
                    min_order_value = supplier_products[0].get('supplier_movv', 0)
                    if min_order_value > 0:
                        supplier_total_value = pulp.lpSum([
                            p['product_cost'] * x_vars[p['product_id']] 
                            for p in supplier_products
                        ])
                        
                        # 供应商起送货值约束
                        model += supplier_total_value >= min_order_value * supplier_vars[supplier_id], \
                                f"Supplier_Min_Value_{supplier_id}"
                        model += supplier_total_value <= M * supplier_vars[supplier_id], \
                                f"Supplier_Max_Value_{supplier_id}"
                        
                        # 商品与供应商关联约束
                        for product in supplier_products:
                            model += z_vars[product['product_id']] <= supplier_vars[supplier_id], \
                                    f"Product_Supplier_Link_{product['product_id']}_{supplier_id}"
        
        # 6. 商品比例约束，使商品的占比不偏离预期太多
        for p in product_list:
            product_id = p['product_id']
            expected_ratio = p['product_weight']# / sum(prod['product_weight'] for prod in product_list)
            expected_cost = expected_ratio * user_budget
            actual_cost = p['product_cost'] * x_vars[product_id]
            #model += actual_cost <= expected_cost

            # 如果没有上下限约束，允许实际成本在预期成本的±20%范围内波动
            if p['spend_upper_bound'] is None and p['spend_lower_bound'] is None:
                if expected_cost > 1000:
                    if p['product_cost'] >= 400:
                        model += actual_cost >= (expected_cost - p['product_cost']*0.5)
                        model += actual_cost <= (expected_cost + p['product_cost']*0.5)
                    else:
                        model += actual_cost >= 0.8 * expected_cost
                        model += actual_cost <= 1.2 * expected_cost
                else:
                    if p['product_cost'] > 100:
                        model += actual_cost >= (expected_cost - p['product_cost'])
                        model += actual_cost <= (expected_cost + p['product_cost'])
                    else:
                        model += actual_cost <= (expected_cost + 100)
                        # 不设下限，允许为0购买量，因为必买的商品已经在上面做过约束了

            # 如果有上下限约束，严格按照上下限来
            else:
                if p['spend_upper_bound'] is not None:#有上限要求一律按照上限要求执行
                    model += actual_cost <= p['spend_upper_bound']
                if p['spend_lower_bound'] is not None and p['must_buy']:#有下限要求且是必买商品一律按照下限要求执行
                    model += actual_cost >= p['spend_lower_bound']




        # 8. 求解模型
        solver = pulp.PULP_CBC_CMD(msg=False, timeLimit=30)
        status = model.solve(solver)
        
        # 9. 处理求解结果
        if status == pulp.LpStatusOptimal:
            return True, _format_optimization_result(model, product_list, x_vars, user_budget)
        elif status == pulp.LpStatusInfeasible:
            # 检查是否是因为must_buy约束导致无解
            must_buy_cost = sum(p['product_cost'] * p.get('product_moq', 1) 
                              for p in must_buy_products)
            if must_buy_cost > user_budget:
                return False, f"无可行解：必须购买商品的最低成本{must_buy_cost}超过预算{user_budget}, 可以通过再次调用本工具并降低必买商品的数目解决此问题。"
            else:
                return False, "无可行解：约束条件无法同时满足, 可以通过再次调用本工具并降低必买商品的数目解决此问题。"
        elif status == pulp.LpStatusUnbounded:
            return False, "问题无界：目标函数可以无限优化"
        else:
            return False, f"求解失败：状态码 {pulp.LpStatus[status]}"
            
    except Exception as e:
        return False, f"求解过程中发生错误：{str(e)}"

def format_optimization_result(result_dict):
    """
    将优化结果字典转换为清晰简洁的文本格式
    
    参数:
    result_dict: 优化函数返回的结果字典
    
    返回:
    str: 格式化后的文本结果
    """
    if not result_dict or 'purchase_plan' not in result_dict:
        return "错误：无效的结果字典格式"
    
    try:
        text_output = []
        
        # 汇总信息
        summary = result_dict['summary']
        text_output.append("采购方案优化结果")
        text_output.append("=" * 40)
        text_output.append(f"总预算: ¥{summary['budget']:,.2f}")
        text_output.append(f"总采购成本: ¥{summary['total_cost']:,.2f}")
        text_output.append(f"预算剩余: ¥{summary['budget_remaining']:,.2f}")
        text_output.append(f"预算利用率: {summary['budget_utilization']}%")
        text_output.append(f"采购商品种类: {summary['products_purchased']}种")
        text_output.append(f"必须购买商品: {summary['must_buy_products_count']}种")
        text_output.append("")
        
        # 商品采购详情
        text_output.append("商品采购详情:")
        text_output.append("-" * 30)
        
        for i, product in enumerate(result_dict['purchase_plan'], 1):
            must_buy_status = "必须" if product['must_buy'] else "可选"
            moq_status = "达标" if product['meets_moq'] else "未达标"
            
            text_output.append(f"{i}. {product['product_name']} (ID: {product['product_id']})")
            text_output.append(f"   采购数量: {product['purchase_quantity']}件")
            text_output.append(f"   单价: ¥{product['unit_cost']:,.2f} | 总价: ¥{product['total_cost']:,.2f}")
            text_output.append(f"   权重: {product['weight']} | 预算占比: {product['budget_percentage']:.1f}%")
            text_output.append(f"   属性: {must_buy_status}购买 | 起送量{product['min_quantity']}件({moq_status})")
            text_output.append("")
        
        # 约束检查结果
        constraint = result_dict.get('constraint_check', {})
        text_output.append("约束条件检查:")
        text_output.append("-" * 30)
        
        must_buy_status = "通过" if constraint.get('all_must_buy_included', False) else "未通过"
        moq_status = "通过" if constraint.get('all_meet_moq', False) else "未通过"
        
        text_output.append(f"必须购买商品包含: {must_buy_status}")
        text_output.append(f"起送量要求满足: {moq_status}")
        
        # 方案评价
        utilization = summary['budget_utilization']
        if utilization >= 95:
            rating = "优秀"
        elif utilization >= 85:
            rating = "良好"
        else:
            rating = "一般"
        
        text_output.append("")
        text_output.append(f"方案评价: {rating} (预算利用率{utilization}%)")
        
        return "\n".join(text_output)
        
    except Exception as e:
        return f"格式化过程中发生错误: {str(e)}"

#方案优化函数，输入为方案字典，输出为优化后的方案文本
async def optimal_order_plan_scripts(plan_dict):
    # plan_dict = {"content":[{"product_plan":"商品方案名称一","user_budget":2000,"advantage":"商品方案名称一的优点","product":[{"product_id":776,"product_name":"日清UFO炒面","product_weight":0.5,"product_cost":1,"must_buy":True,"spend_upper_bound":500,"spend_lower_bound":200},{"product_id":777,"product_name":"日清合味道海鲜杯","product_weight":0.5,"product_cost":1,"must_buy":True,"spend_upper_bound":500,"spend_lower_bound":200},{"product_id":801,"product_name":"旺仔牛奶","product_weight":0.5,"product_cost":1,"must_buy":True,"spend_upper_bound":500,"spend_lower_bound":200},{"product_id":807,"product_name":"昆仑山矿泉水","product_weight":0.5,"product_cost":1,"must_buy":True,"spend_upper_bound":500,"spend_lower_bound":200}]},{"product_plan":"商品方案名称二","user_budget":1000,"advantage":"商品方案名称二的优点","product":[{"product_id":776,"product_name":"日清UFO炒面","product_weight":0.5,"product_cost":1,"must_buy":True,"spend_upper_bound":500,"spend_lower_bound":200},{"product_id":777,"product_name":"日清合味道海鲜杯","product_weight":0.5,"product_cost":1,"must_buy":False,"spend_upper_bound":500,"spend_lower_bound":200},{"product_id":801,"product_name":"旺仔牛奶","product_weight":0.5,"product_cost":0.2,"must_buy":True,"spend_upper_bound":500,"spend_lower_bound":200},{"product_id":807,"product_name":"昆仑山矿泉水","product_weight":1,"product_cost":1,"must_buy":True,"spend_upper_bound":0,"spend_lower_bound":200}]}]}
    
    try:
        #首先检查plan_dict是否满足要求
        valid_result,reason = validate_product_schema(plan_dict)

        if not valid_result:
            return f'检查发现工具的参数错误，错误原因：{reason}'
        
        else:
            product_data = pd.read_csv(CONFIG["database_path"])
            real_product_ids = product_data['商品id'].tolist()
            product_ids = [product["product_id"] 
                for plan in plan_dict["content"] 
                for product in plan["product"]]
            valid_result,reason = check_ids_all(real_product_ids, product_ids)
            if not valid_result:
                return reason
            else:
                product_data = product_data[product_data['商品id'].isin(product_ids)]
                name_dict = product_data.set_index('商品id')['商品名称'].to_dict()
                cost_dict = product_data.set_index('商品id')['进价'].to_dict()  # 使用进价作为真实cost
                commission_dict = product_data.set_index('商品id')['佣金'].to_dict()
                supplier_dict = product_data.set_index('商品id')['供货商ID'].to_dict()
                mov_dict = product_data.set_index('商品id')['供货商最小发货货值'].to_dict()
                moq_dict = product_data.set_index('商品id')['起送件数'].to_dict()

                #整合优化算法所需要的必要信息
                plan_list = plan_dict["content"]
                for plan in plan_list:
                    for product in plan['product']:
                        pid = product['product_id']
                        # 更新商品名称和成本
                        product['product_name'] = name_dict[pid]  # 更新为真实名称
                        product['product_cost'] = cost_dict[pid]  # 更新为真实进价
                        # 新增字段
                        product['product_commission'] = commission_dict[pid]
                        product['supplier_id'] = supplier_dict[pid]
                        product['supplier_movv'] = mov_dict[pid]
                        product['product_moq'] = moq_dict[pid]
                

                #开始优化算法
                optimal_report = ''
                successes = []
                for plan in plan_list:
                    # plan["product"]
                    # plan["user_budget"]
                    optimal_report += plan['product_plan']
                    success,optimal_plan=optimize_product_purchase(plan["product"], plan["user_budget"])
                    successes.append(success)
                    if not success:
                        #如果不成功，则尝试把所有必买的True变成False看能不能成，还不能成说明真的成不了
                        plan_b = plan.copy()
                        for i in range(len(plan_b['product'])):
                            plan_b['product'][i]['must_buy'] = False
                        success,optimal_plan_b=optimize_product_purchase(plan_b["product"], plan_b["user_budget"])
                        if not success:
                            optimal_report += "\n" + optimal_plan + "\n\n"#真的成不了，那就原模原样告知之前的报错
                        else:
                            optimal_report += f"\n本方案无法给出，原因为{optimal_plan}\n这里尝试给出一个备选方案，你可以参考是否使用，注意，该方案可能无法满足你所列出的所有商品，如果用户对商品数目或者商品对象有严格要求，最后制定方案的时候可能需要向用户解释：\n" + format_optimization_result(optimal_plan_b) + "\n\n"
                    else:
                        optimal_plan_text = format_optimization_result(optimal_plan)
                        optimal_report += "\n" + optimal_plan_text + "\n\n"
                
                if not all(successes):
                    optimal_report += '''如果使用此工具优化得到的方案，注意最终的方案名称以及方案相关的描述性文本可能需要改变，因为该方案优化器可能会舍弃部分商品，导致原来的方案描述不再适用。

                特别注意！发现有方案未满足约束条件！之后如果不能接受备选方案，则可以按照以下过程操作！
                可以通过调整optimal_order_plan工具参数中商品的"must_buy"必买条件重新尝试一次！可以只必买方案中的核心商品，对于不重要的商品设置为选买（False）！本工具之所以告知某个方案无法给出结果，预算少只是一方面，另一方面，很可能是因为必买的商品太多了。你需要竭尽全力保证每一种方案都可以给出一种可下单的结果！哪怕这个方案不如预期的那么好！
                如果接受备选方案，并且备选方案和用户的需求并不完全对齐，比如用户需要方便面和牛奶，备选方案只提供了牛奶，则最终形成方案时需要和用户解释！'''
                else:
                    optimal_report += '''如果使用此工具优化得到的方案，注意最终的方案名称以及方案相关的描述性文本可能需要改变，因为该方案优化器可能会舍弃部分商品，导致原来的方案描述不再适用。'''
                
                return optimal_report
    except:
        return 'optimal_order_plan工具调用出错，未返回分析结果'
        




# description='''【功能】
# 这是一个对商品的订单方案进行自动化求解优化的函数，当你无法给出或者感觉难以给出实际可以发货的订单的时候，可以直接调用此工具帮助你自动化求解满足发货条件和用户预算的订单方案。
# 【调用时机】
# 当你无法给出或者感觉难以给出实际可以发货的订单的时候，或者你在感觉用户的需求比较复杂的时候可以直接调用此函数尝试进行求解，甚至你可以在最开始的时候直接调用此函数进行求解，将其解得得方案作为一种参考。
# 【参数说明】
# plan_dict：一个等待定制方案的候选商品信息的字典，在键content下保存了一个包含各方案信息的json格式文件。其内容形如：{"content":[{"product_plan":商品方案名称一,"user_budget":用户期待的本方案的预算,"advantage":此方案的优点,"product":[{"product_id":商品id,"product_name":商品名称,"product_weight":商品重要性,"product_cost":此商品的单价,"must_buy":此方案中是否必须包含此商品},...]},{"product_plan":商品方案名称二,"user_budget":用户期待的本方案的预算,"advantage":此方案的优点,"product":[{"product_id":商品id,"product_name":商品名称,"product_weight":商品重要性,"product_cost":此商品的单价,"must_buy":此方案中是否必须包含此商品},...]},...（其它方案，如果有的话）]}
# 其中每一个字典为一个方案、字典中的"product_plan"为方案名称（str格式），"user_budget"为用户的预算（int格式），而不是你的这个方案实际花了多少钱，如果用户只给了粗略的预算并给出多个方案，则视作用户对每个方案的预算是一样的，如果用户没有明确预算，则你自己定一个合适的预算就可以，"advantage"为这个方案的优点（str格式），"product"为方案中的商品信息列表，列表中每一个元素则包含商品id、商品名称、商品的重要性信息，其中商品id、商品购买数目和商品单价为int格式，商品名称为字符串格式，商品的重要性为度量该商品重要程度的指标，其值需要介于0-1之间，越大越重要，则在形成方案的时候会优先考虑将更多的预算分配到此商品上。"must_buy"为bool型变量，为True代表此方案中一定要购买该商品，为False则代表该方案中可以选择性的舍弃该商品。不要忘记顶层的content哦！
# 【调用格式示例】
# 假设工具调用格式为 {"tool": "工具名", "arguments": 参数字典}，则调用示例如下：
# 历史上下文: 难以直接给出实际可以发货的订单或者用户的需求比较复杂
# 回答: <|tool_calls_section_begin|><|tool_call_begin|>functions.optimal_order_plan:num<|tool_call_argument_begin|>{"content":json文件}<|tool_call_end|><|tool_calls_section_end|>'''









