from typing import Optional, List
from pydantic import BaseModel, Field

# 定义业务员相关的查询参数模型
class HuoQuAgentsRequest(BaseModel):

    # 搜索关键词
    keyword: Optional[str] = Field(
        None,
        description="业务员用户输入的提示词"
    )

    # 业务员ID（字符串类型，可选，前端传参用 saleman_id）
    salesman_id: Optional[str] = Field(
        None,
        description="业务员ID（可选参数）"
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

