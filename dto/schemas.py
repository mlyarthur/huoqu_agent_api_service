from typing import Optional, List
from pydantic import BaseModel, Field

# ===================== 货渠Agent请求参数模型 =====================
# 用于 /huoqu_product_recommend 和 /huoya_product_recommend 等接口
# FastAPI 会自动根据此模型校验请求体的 JSON 字段类型
class HuoQuAgentsRequest(BaseModel):

    # 用户输入的搜索关键词/需求描述，如 "我需要方便面和碳酸饮料，预算5000元"
    keyword: Optional[str] = Field(
        None,
        description="业务员用户输入的提示词"
    )

    # 业务员唯一标识，用于加载该业务员的历史上下文和记忆
    salesman_id: Optional[str] = Field(
        None,
        description="业务员ID（可选参数）"
    )
    # 业务员当前经度，用于位置变动检测和地理相关推荐
    # 【注意】当前 huoqu_recommend_products_stream 视图层未将此字段传递给业务逻辑层，
    # 业务逻辑层使用的是默认值 "111.111"。如需启用地理推荐功能，需要在视图层补充传参。
    salesman_longitude: Optional[float] = Field(
        None,
        description="业务员经纬度-经度"
    )
    # 业务员当前纬度，同上，当前未被视图层传递
    salesman_latitude: Optional[float] = Field(
        None,
        description="业务员经纬度-纬度"
    )


    # 配置模型参数（可选，指定前端传参的格式）
    class Config:
        # 允许前端用 snake_case（下划线）或 camelCase（驼峰）传参，自动映射到后端的 snake_case
        populate_by_name = True

# 货物佣金请求类
class HuoYaAgentRequest(BaseModel):
    """商品相关接口入参模型（接收商品ID列表和业务员ID）"""

    # salesman_id：业务员ID，字符串类型，可选（根据实际需求调整是否必填）
    retailer_id: Optional[str] = Field(
        None,
        description="零售店id"
    )
    # 业务员经纬度-经度
    salesman_longitude: Optional[float] = Field(
        None,
        description="业务员经纬度-经度"
    )
    # 业务员经纬度-纬度
    salesman_latitude: Optional[float] = Field(
        None,
        description="业务员经纬度-纬度"
    )

    class Config:
        populate_by_name = True  # 支持前后端命名映射（如需兼容其他命名可启用）

