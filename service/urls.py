from . import views
from fastapi import APIRouter


router = APIRouter(prefix='/agents')


# 根据关键词进行搜索
router.add_api_route('/huoqu', views.huoqu_recomment_products, methods=['POST'])
# 根据类别进行搜索
router.add_api_route('/huoya', views.huoya_recomment_products, methods=['POST'])


# 这是我用来测试货涯的接口，
router.add_api_route('/huoya_stream', views.huoya_recomment_products_stream, methods=['POST'])

# 根据类别进行搜索
router.add_api_route('/huoya_product_recommend', views.huoya_recommend_products_stream, methods=['POST'])

#  获取货渠推荐
router.add_api_route('/huoqu_product_recommend', views.huoqu_recommend_products_stream, methods=['POST'])


