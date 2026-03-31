from . import views
from fastapi import APIRouter


router = APIRouter(prefix='/agents')


# ===================== 非流式接口（旧版） =====================
# 货渠：根据关键词进行商品推荐（非流式，一次性返回全部结果）
router.add_api_route('/huoqu', views.huoqu_recomment_products, methods=['POST'])
# 货涯：根据类别进行商品推荐（非流式）
router.add_api_route('/huoya', views.huoya_recomment_products, methods=['POST'])

# ===================== 流式接口（测试/旧版） =====================
# 【测试接口】货涯流式输出测试，调用的是 llm_stream_generator（demo级别）
router.add_api_route('/huoya_stream', views.huoya_recomment_products_stream, methods=['POST'])

# ===================== 流式接口（当前生产使用） =====================
# 货涯智能推荐（流式），内部使用"货涯需求整理 + 货渠数据库查询 + 货涯方案总结"三段式流程
router.add_api_route('/huoya_product_recommend', views.huoya_recommend_products_stream, methods=['POST'])

# 货渠智能推荐（流式），当前主要使用的接口
# 内部流程: 意图识别 -> MCP工具调用(查商品数据库) -> 生成推荐方案/订单
# 支持多轮工具调用、长短期记忆、位置感知
router.add_api_route('/huoqu_product_recommend', views.huoqu_recommend_products_stream, methods=['POST'])


