from fastmcp import FastMCP
from typing import Annotated, List
from pydantic import Field
import pandas as pd
import random
from service.logic.config.load_config import load_config
from service.logic.pure_algo.utils.get_product_data import get_product_data_use_ids_comprehensive_with_commision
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
            return False, f"方案 {i+1} 必须是字典类型"
        
        # 检查必需键是否存在
        required_keys = ["product_plan", "user_budget", "advantage", "product"]
        for key in required_keys:
            if key not in plan:
                return False, f"方案 {i+1} 缺少必需的键 '{key}'"
        
        # 检查 product_plan 类型
        if not isinstance(plan["product_plan"], str):
            return False, f"方案 {i+1} 的 'product_plan' 必须是字符串类型"
        
        # 检查 user_budget 类型
        if not isinstance(plan["user_budget"], int):
            return False, f"方案 {i+1} 的 'user_budget' 必须是整数类型"
        
        # 检查 advantage 类型
        if not isinstance(plan["advantage"], str):
            return False, f"方案 {i+1} 的 'advantage' 必须是字符串类型"
        
        # 检查 product 列表类型
        if not isinstance(plan["product"], list):
            return False, f"方案 {i+1} 的 'product' 必须是列表类型"
        
        if "product_collection_constraint" in plan:
            if not isinstance(plan["product_collection_constraint"], list):
                return False, f"方案 {i+1} 的 'product_collection_constraint' 必须是列表类型"
        
            if len(plan["product_collection_constraint"]) > 0:
                for cons in plan["product_collection_constraint"]:
                    if not isinstance(cons["constraint_name"], str):
                        return False, f"方案 {i+1} 的 'constraint_name' 必须是字符串类型"
                    if not isinstance(cons["product_collection"], list):
                        return False, f"方案 {i+1} 的 'product_collection' 必须是列表类型"
                    if len(cons["product_collection"]) > 0:
                        if not all ([isinstance(item, int) for item in cons['product_collection']]):
                            return False, f"方案 {i+1} 的 'product_collection' 必须是整数的列表类型"
                    if not isinstance(cons["collection_spend_budget"], int):
                        return False, f"方案 {i+1} 的 'collection_spend_budget' 必须是整数类型"
                    
                
                


        
        # 检查有没有重复的product_id
        # all_product_id = [item["product_id"] for item in plan['product']]
        # if len(all_product_id) > len(list(set(all_product_id))):
        #     return False, f"方案 {i+1} 的 'product' 中出现重复的商品id"
        
        # 检查每个商品信息
        for j, product in enumerate(plan["product"]):
            if not isinstance(product, dict):
                return False, f"方案 {i+1} 的商品 {j+1} 必须是字典类型"
            
            product_required_keys = ["product_id", "product_name", "product_weight","product_priority", "product_cost","must_buy"]
            for p_key in product_required_keys:
                if p_key not in product:
                    return False, f"方案 {i+1} 的商品 {j+1} 缺少必需的键 '{p_key}'"
            
            # 检查商品ID类型
            if not isinstance(product["product_id"], int):
                return False, f"方案 {i+1} 的商品 {j+1} 的 'product_id' 必须是整数类型"
            
            # 检查商品名称类型
            if not isinstance(product["product_name"], str):
                return False, f"方案 {i+1} 的商品 {j+1} 的 'product_name' 必须是字符串类型"
            

            #检查商品重要性类型和范围
            if not isinstance(product["product_weight"], (int, float)):
                return False, f"方案 {i+1} 的商品 {j+1} 的 'product_weight' 必须是数字类型"
            

            #检查商品重要性类型和范围
            if not isinstance(product["product_weight"], (int, float)):
                return False, f"方案 {i+1} 的商品 {j+1} 的 'product_weight' 必须是数字类型"
            
            if not (0 <= product["product_weight"] <= 1):
                return False, f"方案 {i+1} 的商品 {j+1} 的 'product_weight' 必须在0-1之间"
            
            #检查商品优先级
            if not isinstance(product["product_priority"], (int, float)):
                return False, f"方案 {i+1} 的商品 {j+1} 的 'product_priority' 必须是数字类型"

            # 检查商品花销的上下限
            if "spend_upper_bound" in product:
                if not isinstance(product["spend_upper_bound"], (int,float)) and product["spend_upper_bound"] is not None:
                    return False, f"方案 {i+1} 的商品 {j+1} 如果需要设置 'spend_upper_bound' 则其必须是数字类型或者null"
                
            if "spend_lower_bound" in product:
                if not isinstance(product["spend_lower_bound"], (int,float)) and product["spend_lower_bound"] is not None:
                    return False, f"方案 {i+1} 的商品 {j+1} 需要设置'spend_lower_bound' 则其必须是数字类型或者null"

            if "spend_lower_bound" in product and "spend_upper_bound" in product:
                if product["spend_lower_bound"] is not None and product["spend_upper_bound"] is not None:
                    if not (0 <= product["spend_lower_bound"] <= product["spend_upper_bound"]):
                        return False, f"方案 {i+1} 的商品 {j+1} 的 'spend_lower_bound' 必须小于等于 'spend_upper_bound'"

            # 检查商品单价类型
            if not isinstance(product["product_cost"], (int, float)):
                return False, f"方案 {i+1} 的商品 {j+1} 的 'product_cost' 必须是数字类型"
            
            # 检查商品必买标志
            if not isinstance(product["must_buy"], (bool)):
                return False, f"方案 {i+1} 的商品 {j+1} 的 'must_buy' 必须是bool类型"
    
    return True, "满足"

def check_ids_all(real_product_ids, product_ids):
    # 检查product_ids中的每个id是否都在real_product_ids中
    for pid in product_ids:
        if pid not in real_product_ids:
            return (False, f"ID {pid} 不在商品表格中")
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
    product_collection_constraint: List[Dict],
    lambda_param: float = 1.0,
    lambda_variety:float = 1.0,
    lambda_commission_user:float = 0.5,
    lambda_commission_platform:float = 0.5,
    lambda_weighted = 0.2,
    lambda_collection_constraint = 2.0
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

        # 创建绝对偏差变量（每个商品一个）
        abs_dev_vars = {}  # 存储每个商品的绝对偏差变量

        for product in product_list:
            product_id = product['product_id']
            # 非负变量，表示 |实际成本 - 预期成本|
            abs_dev_vars[product_id] = pulp.LpVariable(
                f"abs_dev_{product_id}", lowBound=0
            )
        
        # 4. 构建目标函数
        # 4.1 最大化加权总成本
        weighted_total_cost = pulp.lpSum([
            product['product_weight'] * product['product_cost'] * x_vars[product['product_id']]
            for product in product_list
        ])
        # 4.2 增加商品种类奖励
        variety_bonus = pulp.lpSum([z_vars[product['product_id']] for product in product_list]) 
        # 4.3 加入佣金奖励
        commission_bonus_user = pulp.lpSum([product['user_commission'] * x_vars[product['product_id']] for product in product_list])
        commission_bonus_platform = pulp.lpSum([product['platform_commission'] * x_vars[product['product_id']] for product in product_list])
        # 4.4 计算总绝对偏差成本
        for product in product_list:
            product_id = product['product_id']
            expected_ratio = product['product_weight']
            # 计算基于权重的预期成本
            expected_cost = expected_ratio * user_budget
            # 计算实际成本
            actual_cost = product['product_cost'] * x_vars[product_id]
            
            # 定义绝对偏差的线性化约束
            # 约束1: abs_dev >= actual_cost - expected_cost
            model += abs_dev_vars[product_id] >= actual_cost - expected_cost, f"Abs_Dev_Pos_{product_id}"
            # 约束2: abs_dev >= -(actual_cost - expected_cost) 即 abs_dev >= expected_cost - actual_cost
            model += abs_dev_vars[product_id] >= expected_cost - actual_cost, f"Abs_Dev_Neg_{product_id}"
        weighted_delta = pulp.lpSum([abs_dev_vars[product['product_id']] for product in product_list])

        #4.5 计算商品集合约束的偏差
        if len(product_collection_constraint) > 0:
            collection_abs_dev_vars = {}  # 存储每个集合约束的绝对偏差变量
            collection_deviations = []    # 用于存放所有集合的绝对偏差项，方便加入目标函数

            for i, constraint in enumerate(product_collection_constraint):
                constraint_name = constraint['constraint_name']
                product_id_list = constraint['product_collection']
                target_budget = constraint['collection_spend_budget']
                
                # 为该集合约束创建一个非负的绝对偏差变量
                abs_dev_var = pulp.LpVariable(f"coll_abs_dev_{i}", lowBound=0)
                collection_abs_dev_vars[constraint_name] = abs_dev_var
                collection_deviations.append(abs_dev_var)
                
                # 计算该集合内所有商品的真实总花费
                # 注意：这里假设x_vars中存储的是购买数量，需要乘以商品单价
                actual_collection_spend = pulp.lpSum([
                    x_vars[pid] * next(p['product_cost'] for p in product_list if p['product_id'] == pid)
                    for pid in product_id_list
                ])
                
                # 线性化绝对偏差：|actual_collection_spend - target_budget|
                # 约束1: abs_dev_var >= actual_collection_spend - target_budget
                model += abs_dev_var >= actual_collection_spend - target_budget, f"Coll_Abs_Dev_Pos_{i}"
                # 约束2: abs_dev_var >= target_budget - actual_collection_spend
                model += abs_dev_var >= target_budget - actual_collection_spend, f"Coll_Abs_Dev_Neg_{i}"

            # 计算所有集合约束的总绝对偏差成本（可以加权）
            total_collection_dev_cost = pulp.lpSum(collection_deviations) 
        else:
            # 当没有集合约束时，创建一个固定为0的变量或表达式
            total_collection_dev_cost = 0

        
        # 最终目标函数：最大化加权成本 + λ_variety ×多样性奖励 - λ_delta × 预算差值
        # lambda_variety*user_budget*variety_bonus的含义为，每新增一个商品，等于增加lambda_variety倍的weighted_total_cost带来的奖励，也意味着宁愿损失lambda_variety的总成本，也要把商品数目加一个，这是可以接受的，因为lambda_variety在0.1-0.2的水平
        model += weighted_total_cost + lambda_variety*user_budget*variety_bonus - lambda_param * delta + lambda_commission_platform*commission_bonus_platform + lambda_commission_user*commission_bonus_user - lambda_weighted*weighted_delta - lambda_collection_constraint*total_collection_dev_cost
        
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
                    min_order_value = supplier_products[0].get('supplier_mov', 0)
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
        # 5.6 总购买数量非零约束：确保至少购买一件商品
        total_quantity = pulp.lpSum([x_vars[product['product_id']] for product in product_list])
        model += total_quantity >= 1, "Total_Quantity_Non_Zero"


        # 6.1 商品上下限约束
        for p in product_list:
            product_id = p['product_id']
            actual_cost = p['product_cost'] * x_vars[product_id]
            # 为每个商品创建一个二进制辅助变量，y[product_id] = 1 表示该商品被选中
            y = pulp.LpVariable(f"y_{product_id}", cat='Binary')
            
            # 约束1：如果x_vars[product_id] > 0，则y必须为1 (x <= M * y)
            model += x_vars[product_id] <= M * y, f"Force_y_if_x_positive_{product_id}"
            
            # 约束2：如果y为1，则强制实际成本满足上下限
            # 注意：这里用y来“激活”关于实际成本的上下限约束
            model += actual_cost <= p['spend_upper_bound'] + M * (1 - y), f"Enforce_upper_bound_{product_id}"
            model += actual_cost >= p['spend_lower_bound'] - M * (1 - y), f"Enforce_lower_bound_{product_id}"
            
            # 如果没有上下限约束，允许实际成本在预期成本的±20%范围内波动
            #if p['spend_upper_bound'] is None and p['spend_lower_bound'] is None:
            # if expected_cost > 1000:
            #     if p['product_cost'] >= 400:
            #         model += actual_cost >= (expected_cost - p['product_cost']*0.5)
            #         model += actual_cost <= (expected_cost + p['product_cost']*0.5)
            #     else:
            #         model += actual_cost >= 0.8 * expected_cost
            #         model += actual_cost <= 1.2 * expected_cost
            # else:
            #     if p['product_cost'] > 100:
            #         model += actual_cost >= (expected_cost - p['product_cost'])
            #         model += actual_cost <= (expected_cost + p['product_cost'])
            #     else:
            #         model += actual_cost <= (expected_cost + 100)
                    # 不设下限，允许为0购买量，因为必买的商品已经在上面做过约束了

            # 如果有上下限约束，严格按照上下限来
            # else:
            #     if p['spend_upper_bound'] is not None:#有上限要求一律按照上限要求执行
            #         model += actual_cost <= p['spend_upper_bound']
            #     if p['spend_lower_bound'] is not None and p['must_buy']:#有下限要求且是必买商品一律按照下限要求执行
            #         model += actual_cost >= p['spend_lower_bound']

        # 7. 商品库存约束
        for p in product_list:
            product_id = p['product_id']
            #actual_cost = p['product_cost'] * x_vars[product_id]
            model += x_vars[product_id] <= p['product_storage']

            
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
                return False, f"必须购买的商品的数目过多，必须购买商品的最低成本{must_buy_cost}超过预算{user_budget}。"
            else:
                return False, "无可行解：约束条件无法同时满足。"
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
        utilization = round(summary['budget_utilization'],2)
        
        # 预算利用率警告（仍在开头显示，但只显示简短提示）
        # if utilization < 70:
        #     text_output.append("⚠️  重要通知：预算利用度不足70%")
        #     text_output.append("=" * 50)
        #     text_output.append("由于预算利用度不足70%，本方案不得通过。")
        #     text_output.append("建议采取以下改进措施：")
        #     text_output.append("1. 加入新的商品以提升预算利用率")
        #     text_output.append("2. 在符合用户要求的情况下提升商品购买金额上限")
        #     text_output.append("3. 重新调整商品采购组合以优化预算分配")
        #     text_output.append("")
        
        text_output.append("采购方案设计")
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
        if utilization >= 90:
            rating = "优秀"
        elif utilization >= 70:
            rating = "优秀"
        elif utilization >= 50:
            rating = "一般"
        else:
            rating = "不合格，预算利用率低于50%的下限"
        
        text_output.append("")
        text_output.append(f"方案评价: {rating} (预算利用率{utilization}%）")
        # 改进建议移到方案评价之后
        if utilization < 50:
            text_output.append("")
            text_output.append("💡 改进建议:")
            text_output.append("-" * 20)
            text_output.append("• 考虑增加高权重商品的采购数量")
            text_output.append("• 引入新的符合用户需求的商品到采购方案（推荐）")
            text_output.append("• 调整商品权重分配以优化预算使用")
            text_output.append("• 检查是否存在不必要的采购限制条件")
        
        return "\n".join(text_output)
        
    except Exception as e:
        return f"格式化过程中发生错误: {str(e)}"


def normalize_product_weights(plan_dict):
    """
    对每个方案内的商品product_weight进行归一化，使每个方案内的权重之和为1
    
    Args:
        plan_dict: 包含商品方案数据的字典
        
    Returns:
        dict: 归一化后的字典
    """
    # 深拷贝原始字典，避免修改原数据
    import copy
    normalized_dict = copy.deepcopy(plan_dict)
    
    # 遍历每个方案
    for plan in normalized_dict["content"]:
        # 提取当前方案中所有商品的权重
        weights = [product["product_weight"] for product in plan["product"]]
        
        # 计算权重总和
        total_weight = sum(weights)
        
        # 对每个商品的权重进行归一化
        for product in plan["product"]:
            product["product_weight"] = round(product["product_weight"] / total_weight,3)
    
    return normalized_dict

def check_plan_uniqueness(optimal_plan_list):
    """
    检查最优方案列表中的各个方案在商品ID和采购数量上是否唯一。

    Args:
        optimal_plan_list: 包含多个采购方案字典的列表。

    Returns:
        tuple: (是否所有方案都唯一, 结果信息)
              如果唯一，返回 (True, '通过方案差异性检验')
              如果发现重复，返回 (False, f'方案{idx_i}和方案{idx_j}完全一样')
    """
    # 1. 为每个方案生成一个“指纹”（核心信息的无序集合）
    plan_fingerprints = []
    for plan_dict in optimal_plan_list:
        # 从每个方案的 'purchase_plan' 中提取关键信息
        purchase_plan = plan_dict['purchase_plan']
        # 创建一个集合，集合中的每个元素是 (product_id, purchase_quantity) 元组
        # 使用集合是因为它无序，能自动忽略商品顺序差异[2,8](@ref)
        key_set = set((item['product_id'], item['purchase_quantity']) for item in purchase_plan)
        plan_fingerprints.append(key_set)
    
    # 2. 检查“指纹”是否有重复
    n = len(plan_fingerprints)
    for i in range(n):
        for j in range(i + 1, n): # 避免重复比较和自比较
            if plan_fingerprints[i] == plan_fingerprints[j]:
                # 发现重复方案，立即返回
                return (False, f'方案{i+1}和方案{j+1}完全一样')
    
    # 3. 所有方案均唯一
    return (True, '通过方案差异性检验')

def remove_duplicate_products(plan_dict):
    for plan in plan_dict["content"]:
        seen = {}
        for product in plan["product"]:
            seen[product["product_id"]] = product  # 相同ID的商品会被覆盖
        plan["product"] = list(seen.values())  # 转换为列表
    return plan_dict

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


#方案优化函数，输入为方案字典，输出为优化后的方案文本
async def optimal_order_plan_scripts(plan_dict,para_main):
    # plan_dict = {"content":[{"product_plan":"商品方案名称一","user_budget":2000,"advantage":"商品方案名称一的优点","product":[{"product_id":0,"product_name":"84消毒液","product_weight":0.5,"product_cost":1,"must_buy":True,"spend_upper_bound":5000,"spend_lower_bound":2000},{"product_id":4,"product_name":"七匹狼皮带","product_weight":0.5,"product_cost":1,"must_buy":True,"spend_upper_bound":500,"spend_lower_bound":200},{"product_id":8,"product_name":"三全凌汤圆","product_weight":0.5,"product_cost":1,"must_buy":True,"spend_upper_bound":500,"spend_lower_bound":200},{"product_id":26,"product_name":"云南白药牙膏","product_weight":0.5,"product_cost":1,"must_buy":True,"spend_upper_bound":500,"spend_lower_bound":200}]},{"product_plan":"商品方案名称二","user_budget":1000,"advantage":"商品方案名称二的优点","product":[{"product_id":0,"product_name":"84消毒液","product_weight":0.5,"product_cost":1,"must_buy":True,"spend_upper_bound":5000,"spend_lower_bound":2000},{"product_id":4,"product_name":"七匹狼皮带","product_weight":0.5,"product_cost":1,"must_buy":True,"spend_upper_bound":500,"spend_lower_bound":200},{"product_id":8,"product_name":"三全凌汤圆","product_weight":0.5,"product_cost":1,"must_buy":True,"spend_upper_bound":500,"spend_lower_bound":200},{"product_id":26,"product_name":"云南白药牙膏","product_weight":0.5,"product_cost":1,"must_buy":True,"spend_upper_bound":500,"spend_lower_bound":200}]}]}


    try:
        #首先检查plan_dict是否满足要求
        valid_result,reason = validate_product_schema(plan_dict)
        
        if not valid_result:
            return f'检查发现工具的参数错误，错误原因：{reason}'
        
        else:
            # 将重复的商品id去掉
            plan_dict = remove_duplicate_products(plan_dict)

            # 归一化商品的重要性权重
            plan_dict = normalize_product_weights(plan_dict)
            if CONFIG["simulation_data"]:
                product_data_full = pd.read_csv(CONFIG["database_path"])
            else:
                ids = list(set([item['product_id'] for plan in plan_dict['content'] for item in plan['product']]))
                product_data_full = await get_product_data_use_ids_comprehensive_with_commision(ids,para_main)

            real_product_ids = product_data_full['商品id'].tolist()
            product_ids = [product["product_id"] 
                for plan in plan_dict["content"] 
                for product in plan["product"]]
            valid_result,reason = check_ids_all(real_product_ids, product_ids)
            if not valid_result:
                return reason
            else:
                product_data = product_data_full[product_data_full['商品id'].isin(product_ids)]
                name_dict = product_data.set_index('商品id')['商品名称'].to_dict()
                cost_dict = product_data.set_index('商品id')['进价'].to_dict()  # 使用进价作为真实cost
                #commission_dict = product_data.set_index('商品id')['佣金'].to_dict()
                user_commission_dict = product_data.set_index('商品id')['用户佣金'].to_dict()
                platform_commission_dict = product_data.set_index('商品id')['平台佣金'].to_dict()
                supplier_dict = product_data.set_index('商品id')['供货商ID'].to_dict()
                mov_dict = product_data.set_index('商品id')['供货商最小发货货值'].to_dict()
                moq_dict = product_data.set_index('商品id')['起送件数'].to_dict()
                storage_dict = product_data.set_index('商品id')['库存'].to_dict()

                # 检查商品名称是否和agent认为的一致
                plan_list = plan_dict["content"]
                
                for plan in plan_list:
                    delect_id = []
                    for (index,product) in enumerate(plan['product']):
                        pid = product['product_id']
                        product_real_name = name_dict[pid].replace(" ", "").replace(",", "").replace("（", "").replace("）", "")
                        product_estimate_name = product['product_name'].replace(" ", "").replace(",", "").replace("（", "").replace("）", "")
                        if len(set(product_real_name) & set(product_estimate_name)) == 0:
                            search_result = comprehensive_search(product_data_full, product["product_name"])
                            # 第一要务是找一个接近的商品替补上
                            if len(plan['product']) <= 5:#如果方案里的商品数目很少，则告知错误
                                return f'注意，商品ID {product["product_id"]} 对应的实际商品名称为{name_dict[pid]}，并不是我认为的{product["product_name"]}。我需要重新到数据库中搜索{product["product_name"]}商品的ID。'
                            else:#若方案中的商品数目很多，则直接删去该商品
                                delect_id.append(index)
                                
                    plan['product'] = [plan['product'][i] for i in range(len(plan['product'])) if i not in delect_id]
                                
                
                #整合优化算法所需要的必要信息
                plan_list = plan_dict["content"]
                for plan in plan_list:
                    for product in plan['product']:
                        pid = product['product_id']
                        # 更新商品名称和成本
                        product['product_name'] = name_dict[pid]  # 更新为真实名称
                        product['product_cost'] = cost_dict[pid]  # 更新为真实进价
                        # 新增字段
                        product['user_commission'] = user_commission_dict[pid]
                        product['platform_commission'] = platform_commission_dict[pid]
                        product['supplier_id'] = supplier_dict[pid]
                        product['supplier_mov'] = mov_dict[pid]
                        product['product_moq'] = moq_dict[pid]
                        product['product_storage'] = storage_dict[pid] if storage_dict[pid] is not None else 0
                        if 'spend_upper_bound' in product:
                            if product['spend_upper_bound'] is None:
                                product['spend_upper_bound'] = plan['user_budget']
                        if 'spend_upper_bound' not in product:
                            product['spend_upper_bound'] = plan['user_budget']
                        
                        if 'spend_lower_bound' in product:
                            if product['spend_lower_bound'] is None:
                                product['spend_lower_bound'] = 0
                        if 'spend_lower_bound' not in product:
                            product['spend_lower_bound'] = 0

                    if "product_collection_constraint" not in plan:
                        plan["product_collection_constraint"] = []

                #检查每个方案中，商品的上限价格相加是否超过总预算的50%，并统一返回是哪些方案的总预算利用率不足
                insufficient_budget_plans = []
                for plan in plan_list:
                    total_upper_bound = sum([product['spend_upper_bound'] for product in plan['product']])
                    if total_upper_bound < 0.5 * plan['user_budget']:
                        insufficient_budget_plans.append(plan['product_plan'])
                
                if insufficient_budget_plans:
                    return_text = '注意，发现以下方案中，每个必买商品的商品级别的预算上限总和不足以覆盖用户预算的50%，可能导致无法充分利用预算：' + '，'.join(['《' + plan + '》' for plan in insufficient_budget_plans]) + '。建议提升符合用户需求的必买商品的数目，或者引入新的符合用户需求的商品，或者提升这些方案中每个商品的商品级别的预算上限后再次尝试调用本工具进行优化求解！\n\n'
                    return return_text

                
                #开始优化算法
                optimal_plan_list = []
                optimal_report = ''
                successes = []
                for (plan_id,plan) in enumerate(plan_list):
                    
                    # plan["product"]
                    # plan["user_budget"]
                    success = False
                    num_must_buy = sum([item["must_buy"] for item in plan["product"]])
                    
                    if num_must_buy > 0:
                        for n in range(num_must_buy):
                            success,optimal_plan=optimize_product_purchase(plan["product"], plan["user_budget"],plan["product_collection_constraint"])
                            successes.append(success)
                            if not success:
                                # 筛选出must_buy为True的元素索引
                                must_buy_indices = [i for i, item in enumerate(plan["product"]) if item["must_buy"]]
                                # 在这些索引中找到product_priority最小的那个索引
                                target_index = min(must_buy_indices, key=lambda i: plan["product"][i]["product_priority"])
                                plan["product"][target_index]["must_buy"] = False
                            else:
                                break
                    else:
                        success,optimal_plan=optimize_product_purchase(plan["product"], plan["user_budget"],plan["product_collection_constraint"])
                    
                    if not success:
                        # # 不成功则直接不返回方案，直接报错的策略
                        # optimal_report += "\n" + optimal_plan + "\n\n"

                        #不成功则尝试备用方案策略:
                        #如果不成功，则尝试把所有必买的True变成False看能不能成，还不能成说明真的成不了
                        plan_b = plan.copy()
                        for i in range(len(plan_b['product'])):
                            plan_b['product'][i]['must_buy'] = False
                            plan_b['product'][i]['spend_upper_bound'] = plan['user_budget']
                            plan_b['product'][i]['spend_lower_bound'] = 0
                        success,optimal_plan_b=optimize_product_purchase(plan_b["product"], plan_b["user_budget"],plan_b["product_collection_constraint"])
                        if not success:
                            optimal_report += plan['product_plan']
                            optimal_report += "\n" + optimal_plan + "\n\n"#真的成不了，那就原模原样告知之前的报错
                        else:
                            if "不合格，预算利用率低于" in format_optimization_result(optimal_plan_b):
                                optimal_report += plan['product_plan']
                                optimal_report += "\n本方案无法给出，原因为预算利用率低于50%的下限。\n\n你需要增多必买的商品或者提升每个商品的预算上下限后再次尝试调用本工具进行优化求解！\n"
                            else:
                                optimal_report += f'方案{plan_id+1}（待重新命，原方案名称为{plan["product_plan"]}，需要根据商品组成重命名合适的名称），注意，此方案的商品构成较原预期发生偏移，可能需要改变方案名称或者告知用户偏移原因'
                                optimal_report += f"\n由于发生{optimal_plan}导致求解出现故障。\n不过，这里尝试给出一个备选方案，如果满足用户需求的话可以直接使用，但是可能需要和用户解释一下故障的原因（简单解释下就行，不要透露任何工具调用的信息）\n" + format_optimization_result(optimal_plan_b) + "\n\n"
                                optimal_plan_list.append(optimal_plan_b)
                    else:
                        optimal_report += f'方案{plan_id+1}（待重新命，原方案名称为{plan["product_plan"]}，需要根据商品组成重命名合适的名称）'
                        optimal_plan_text = format_optimization_result(optimal_plan)
                        optimal_report += "\n" + optimal_plan_text + "\n\n"
                        optimal_plan_list.append(optimal_plan)



                    # success,optimal_plan=optimize_product_purchase(plan["product"], plan["user_budget"],plan["product_collection_constraint"])
                    # successes.append(success)
                    # if not success:

                    #     # # 不成功则直接不返回方案，直接报错的策略
                    #     # optimal_report += "\n" + optimal_plan + "\n\n"

                    #     #不成功则尝试备用方案策略:
                    #     #如果不成功，则尝试把所有必买的True变成False看能不能成，还不能成说明真的成不了
                    #     plan_b = plan.copy()
                    #     for i in range(len(plan_b['product'])):
                    #         plan_b['product'][i]['must_buy'] = False
                    #         plan_b['product'][i]['spend_upper_bound'] = plan['user_budget']
                    #         plan_b['product'][i]['spend_lower_bound'] = 0
                    #     success,optimal_plan_b=optimize_product_purchase(plan_b["product"], plan_b["user_budget"],plan_b["product_collection_constraint"])
                    #     if not success:
                    #         optimal_report += plan['product_plan']
                    #         optimal_report += "\n" + optimal_plan + "\n\n"#真的成不了，那就原模原样告知之前的报错
                    #     else:
                    #         if "不合格，预算利用率低于" in format_optimization_result(optimal_plan_b):
                    #             optimal_report += plan['product_plan']
                    #             optimal_report += "\n本方案无法给出，原因为预算利用率低于50%的下限。\n\n你需要增多必买的商品或者提升每个商品的预算上下限后再次尝试调用本工具进行优化求解！\n"
                    #         else:
                    #             optimal_report += f'方案{plan_id+1}（待重新命，原方案名称为{plan["product_plan"]}，需要根据商品组成重命名合适的名称），注意，此方案的商品构成较原预期发生偏移，可能需要改变方案名称或者告知用户偏移原因'
                    #             optimal_report += f"\n由于发生{optimal_plan}导致求解出现故障。\n不过，这里尝试给出一个备选方案，如果满足用户需求的话可以直接使用，但是可能需要和用户解释一下故障的原因（简单解释下就行，不要透露任何工具调用的信息）\n" + format_optimization_result(optimal_plan_b) + "\n\n"
                    #             optimal_plan_list.append(optimal_plan_b)
                    # else:
                    #     optimal_report += f'方案{plan_id+1}（待重新命，原方案名称为{plan["product_plan"]}，需要根据商品组成重命名合适的名称）'
                    #     optimal_plan_text = format_optimization_result(optimal_plan)
                    #     optimal_report += "\n" + optimal_plan_text + "\n\n"
                    #     optimal_plan_list.append(optimal_plan)
                
                
                
                if not all(successes):
                    optimal_report += '''如果使用此工具优化得到的方案，注意最终的方案名称以及方案相关的描述性文本可能需要改变，因为该方案优化器可能会舍弃部分商品，导致原来的方案描述不再适用。'''
                

                # 特别注意！如果预算利用度不足，可按照方案后的建议进行调整。
                # 如果发现有方案未满足约束条件且不能接受备选方案，则可以按照以下过程操作！
                # 可以通过调整optimal_order_plan工具参数中商品的"product_weight"比例、商品级别的购买预算上下限以及"must_buy"必买条件重新尝试一次！可以只必买方案中的用户需要的核心商品，对于不重要的商品"must_buy"设置为选买（False）！比如用户需要牛奶和方便面，而此时出现未满足约束条件的问题，则可以可以把方便面中的核心产品设置为True，牛奶中的核心产品设置为True，其它非核心产品设置为False，再次调用optimal_order_plan工具进行优化求解！不可以顾此失彼，只把方便面设置为True，而牛奶全设置为False了。
                # 如果接受备选方案，并且备选方案和用户的需求并不完全对齐，比如用户需要方便面和牛奶，备选方案只提供了牛奶，则最终形成方案时需要和用户解释！'''
                else:
                    optimal_report += '''如果使用此工具优化得到的方案，注意最终的方案名称以及方案相关的描述性文本可能需要改变，因为该方案优化器可能会舍弃部分商品，导致原来的方案描述不再适用。'''
                
                # 检验方案差异性
                check_result,check_report = check_plan_uniqueness(optimal_plan_list)

                if check_result:
                    return optimal_report
                else:
                    return f'注意，优化工具优化出了完全一样的方案，报错如下：{check_report}\n请注意将优化工具入参中的方案的差异性设置的更大一些，可以增加各方案中商品种类的差异性，也可以改变商品必买或者非必买的条件提升差异性。'
    except Exception as e:
        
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


# aaa = '''<|tool_calls_section_begin|><|tool_call_begin|>functions.optimal_order_plan:num<|tool_call_argument_begin|>{\"content\":[{\"product_plan\":\"均衡实用型方案\",\"user_budget\":200,\"advantage\":\"品类覆盖全面，兼顾学习生活的方方面面，性价比突出\",\"product\":[{\"product_id\":1,\"product_name\":\"BOP漱口水\",\"product_weight\":0.6,\"product_priority\":0.7,\"product_cost\":20,\"must_buy\":true},{\"product_id\":19,\"product_name\":\"丝蕴水润洗发水\",\"product_weight\":0.7,\"product_priority\":0.8,\"product_cost\":30,\"must_buy\":true},{\"product_id\":20,\"product_name\":\"中华牙膏\",\"product_weight\":0.6,\"product_priority\":0.7,\"product_cost\":25,\"must_buy\":true},{\"product_id\":27,\"product_name\":\"五月花抽纸\",\"product_weight\":0.8,\"product_priority\":0.9,\"product_cost\":28,\"must_buy\":true},{\"product_id\":61,\"product_name\":\"六神清凉沐浴露\",\"product_weight\":0.7,\"product_priority\":0.8,\"product_cost\":20,\"must_buy\":true},{\"product_id\":158,\"product_name\":\"奥妙洗衣液\",\"product_weight\":0.7,\"product_priority\":0.8,\"product_cost\":30,\"must_buy\":true},{\"product_id\":3,\"product_name\":\"七匹狼袜子\",\"product_weight\":0.5,\"product_priority\":0.6,\"product_cost\":20,\"must_buy\":true},{\"product_id\":92,\"product_name\":\"南极人棉拖鞋\",\"product_weight\":0.5,\"product_priority\":0.6,\"product_cost\":25,\"must_buy\":true},{\"product_id\":103,\"product_name\":\"双枪砧板\",\"product_weight\":0.4,\"product_priority\":0.5,\"product_cost\":30,\"must_buy\":false},{\"product_id\":164,\"product_name\":\"妙洁保鲜膜\",\"product_weight\":0.4,\"product_priority\":0.5,\"product_cost\":10,\"must_buy\":false},{\"product_id\":193,\"product_name\":\"小米电水壶\",\"product_weight\":0.6,\"product_priority\":0.7,\"product_cost\":60,\"must_buy\":true},{\"product_id\":254,\"product_name\":\"斧头牌洗洁精\",\"product_weight\":0.5,\"product_priority\":0.6,\"product_cost\":12,\"must_buy\":true},{\"product_id\":299,\"product_name\":\"欧普照明灯泡\",\"product_weight\":0.4,\"product_priority\":0.5,\"product_cost\":10,\"must_buy\":false},{\"product_id\":213,\"product_name\":\"康师傅红烧牛肉面\",\"product_weight\":0.8,\"product_priority\":0.9,\"product_cost\":12,\"must_buy\":true},{\"product_id\":217,\"product_name\":\"开小灶自热米饭\",\"product_weight\":0.7,\"product_priority\":0.8,\"product_cost\":16,\"must_buy\":true},{\"product_id\":353,\"product_name\":\"湾仔码头水饺\",\"product_weight\":0.7,\"product_priority\":0.8,\"product_cost\":25,\"must_buy\":true},{\"product_id\":179,\"product_name\":\"安井手抓饼\",\"product_weight\":0.6,\"product_priority\":0.7,\"product_cost\":15,\"must_buy\":true},{\"product_id\":206,\"product_name\":\"广州酒家流沙包\",\"product_weight\":0.6,\"product_priority\":0.7,\"product_cost\":18,\"must_buy\":true},{\"product_id\":111,\"product_name\":\"可口可乐\",\"product_weight\":0.8,\"product_priority\":0.9,\"product_cost\":30,\"must_buy\":true},{\"product_id\":84,\"product_name\":\"北冰洋汽水\",\"product_weight\":0.6,\"product_priority\":0.7,\"product_cost\":20,\"must_buy\":true},{\"product_id\":41,\"product_name\":\"伊利纯牛奶\",\"product_weight\":0.9,\"product_priority\":1.0,\"product_cost\":48,\"must_buy\":true},{\"product_id\":255,\"product_name\":\"新希望纯牛奶\",\"product_weight\":0.7,\"product_priority\":0.8,\"product_cost\":30,\"must_buy\":true}]},{\"product_plan\":\"品质升级型方案\",\"user_budget\":2000,\"advantage\":\"注重品质体验，选择知名品牌高端产品，提升生活品质\",\"product\":[{\"product_id\":100,\"product_name\":\"参半漱口水\",\"product_weight\":0.6,\"product_priority\":0.7,\"product_cost\":22,\"must_buy\":true},{\"product_id\":121,\"product_name\":\"吕滋养洗发水\",\"product_weight\":0.8,\"product_priority\":0.9,\"product_cost\":50,\"must_buy\":true},{\"product_id\":74,\"product_name\":\"冷酸灵抗敏牙膏\",\"product_weight\":0.6,\"product_priority\":0.7,\"product_cost\":25,\"must_buy\":true},{\"product_id\":27,\"product_name\":\"五月花抽纸\",\"product_weight\":0.8,\"product_priority\":0.9,\"product_cost\":28,\"must_buy\":true},{\"product_id\":112,\"product_name\":\"可悠然美肌沐浴露\",\"product_weight\":0.8,\"product_priority\":0.9,\"product_cost\":40,\"must_buy\":true},{\"product_id\":140,\"product_name\":\"多芬滋养沐浴露\",\"product_weight\":0.7,\"product_priority\":0.8,\"product_cost\":25,\"must_buy\":true},{\"product_id\":159,\"product_name\":\"奥妙洗衣皂\",\"product_weight\":0.6,\"product_priority\":0.7,\"product_cost\":20,\"must_buy\":true},{\"product_id\":92,\"product_name\":\"南极人棉拖鞋\",\"product_weight\":0.5,\"product_priority\":0.6,\"product_cost\":25,\"must_buy\":true},{\"product_id\":222,\"product_name\":\"张小泉剪刀\",\"product_weight\":0.5,\"product_priority\":0.6,\"product_cost\":30,\"must_buy\":true},{\"product_id\":171,\"product_name\":\"威猛先生油烟净\",\"product_weight\":0.5,\"product_priority\":0.6,\"product_cost\":15,\"must_buy\":true},{\"product_id\":227,\"product_name\":\"彩虹电热毯\",\"product_weight\":0.7,\"product_priority\":0.8,\"product_cost\":80,\"must_buy\":true},{\"product_id\":424,\"product_name\":\"立白洗衣粉\",\"product_weight\":0.6,\"product_priority\":0.7,\"product_cost\":25,\"must_buy\":true},{\"product_id\":259,\"product_name\":\"日清合味道海鲜杯\",\"product_weight\":0.8,\"product_priority\":0.9,\"product_cost\":30,\"must_buy\":true},{\"product_id\":218,\"product_name\":\"开小灶自热米饭\",\"product_weight\":0.7,\"product_priority\":0.8,\"product_cost\":16,\"must_buy\":true},{\"product_id\":207,\"product_name\":\"广州酒家虾饺\",\"product_weight\":0.7,\"product_priority\":0.8,\"product_cost\":20,\"must_buy\":true},{\"product_id\":180,\"product_name\":\"安井手抓饼\",\"product_weight\":0.6,\"product_priority\":0.7,\"product_cost\":15,\"must_buy\":true},{\"product_id\":110,\"product_name\":\"可口可乐\",\"product_weight\":0.8,\"product_priority\":0.9,\"product_cost\":30,\"must_buy\":true},{\"product_id\":308,\"product_name\":\"汉口二厂汽水\",\"product_weight\":0.6,\"product_priority\":0.7,\"product_cost\":15,\"must_buy\":true},{\"product_id\":375,\"product_name\":\"特仑苏纯牛奶\",\"product_weight\":0.9,\"product_priority\":1.0,\"product_cost\":60,\"must_buy\":true},{\"product_id\":58,\"product_name\":\"光明纯牛奶\",\"product_weight\":0.8,\"product_priority\":0.9,\"product_cost\":48,\"must_buy\":true},{\"product_id\":397,\"product_name\":\"现代牧业纯牛奶\",\"product_weight\":0.7,\"product_priority\":0.8,\"product_cost\":30,\"must_buy\":true}]}]}<|tool_call_end|><|tool_calls_section_end|>
# '''
# para_main = {"salesman_id":"127",
#                 "session_id":"1",
#                 "longitude":"117.227",
#                 "latitude":"31.820",
#                 "type":"salesperson"}
# import asyncio
# import re
# pattern = r'<\|tool_call_argument_begin\|>(.*?)<\|tool_call_end\|>'
# match = re.search(pattern, aaa.strip(), re.DOTALL)
# bbb = json.loads(match[1])
# ccc = asyncio.run(optimal_order_plan_scripts(bbb,para_main))
# print(ccc)

