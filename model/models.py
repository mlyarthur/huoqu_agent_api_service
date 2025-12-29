from datetime import datetime

from sqlalchemy import Column, BigInteger, String, SmallInteger, Integer, DateTime, Date, JSON, TIMESTAMP, \
    PrimaryKeyConstraint
from sqlalchemy import Text, Numeric
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.sql import func
# 同步/异步共用的基类
Base = declarative_base()

class Product(Base):
    """商品信息表（含佣金及起售规格）"""
    __tablename__ = "product"

    id = Column(BigInteger, primary_key=True, autoincrement=True, comment="商品ID（主键）")
    product_code = Column(String(50), nullable=False, unique=True, index=True, comment="商品编码（唯一标识）")
    supplier_id = Column(BigInteger, nullable=False, index=True, comment="所属供应商ID（关联supplier表）")
    name = Column(String(200), nullable=False, index=True, comment="商品名称")
    product_first_category = Column(String(100), nullable=True, comment="商品一级分类（如食品、日用品等）")
    product_second_category = Column(String(100), nullable=True, comment="商品二级分类（食品中如饮料、牛奶）")
    specification = Column(String(100), nullable=False, comment="商品规格（如500ml/瓶、10kg/箱）")
    unit = Column(String(20), nullable=False, comment="计量单位（如个、箱、瓶）")
    min_order_quantity = Column(Integer, nullable=False, default=1, comment="起售数量（最小下单数量）")
    min_order_amount = Column(Numeric(10, 2), nullable=False, comment="最小起运金额")
    min_order_unit = Column(String(20), nullable=False, comment="起售单位（与specification对应，如箱、组）")
    selling_price = Column(Numeric(10, 2), nullable=False, comment="销售单价（元/计量单位）")
    max_commission_rate = Column(Numeric(5, 2), default=0.00, comment="商品默认佣金上限比例（%）")
    min_commission_rate = Column(Numeric(5, 2), nullable=True, comment="商品默认佣金下限比例")
    product_commission_fixed = Column(Numeric(10, 2), nullable=True, comment="商品固定佣金金额（元，若设置则优先于比例计算）")
    product_img = Column(String(500), nullable=True, comment="商品图片（多个用逗号分隔）")
    description = Column(Text, nullable=True, comment="商品详细描述")
    status = Column(SmallInteger, nullable=False, default=1, index=True, comment="状态：0-下架，1-上架，2-库存不足")
    stock_quantity = Column(Integer, nullable=False, default=0, comment="当前库存数量")
    created_time = Column(DateTime, nullable=False, default=datetime.now, comment="创建时间")
    update_time = Column(DateTime, nullable=False, default=datetime.now, onupdate=datetime.now, comment="更新时间")
    is_delete = Column(SmallInteger, nullable=True, comment="是否删除")

    def to_dict(self):
        """将模型对象转换为字典"""
        return {
            "id": self.id,
            "product_code": self.product_code,
            "supplier_id": self.supplier_id,
            "name": self.name,
            "product_first_category": self.product_first_category,
            "product_second_category": self.product_second_category,
            "specification": self.specification,
            "unit": self.unit,
            "min_order_quantity": self.min_order_quantity,
            "min_order_amount": self.min_order_amount,
            "min_order_unit": self.min_order_unit,
            "selling_price": self.selling_price,
            "max_commission_rate": self.max_commission_rate,
            "min_commission_rate": self.min_commission_rate,
            "product_commission_fixed": self.product_commission_fixed,
            "product_img": self.product_img,
            "description": self.description,
            "status": self.status,
            "stock_quantity": self.stock_quantity,
            "created_time": self.created_time,
            "update_time": self.update_time,
            "is_delete": self.is_delete

        }

class SalesmanBrowseRecord(Base):
    """业务员商品浏览记录表"""
    __tablename__ = "salesman_browse_record"

    # 字段定义
    id = Column(BigInteger, primary_key=True, autoincrement=True, comment="记录ID（主键）")
    salesman_id = Column(BigInteger, nullable=False, comment="业务员ID（关联salesman表）")
    product_id = Column(BigInteger, nullable=False, comment="商品ID（关联product表）")
    browse_time = Column(DateTime, nullable=False, default=datetime.now, comment="浏览时间")
    browse_duration = Column(Integer, default=0, comment="浏览时长（秒，可选，用于统计停留时间）")
    supplier_id = Column(BigInteger, nullable=False, comment="商品所属供应商ID（冗余字段，关联supplier表，优化查询）")
    remark = Column(String(200), nullable=True, comment="备注（如浏览来源：搜索/推荐等）")
    created_at = Column(DateTime, nullable=False, comment="创建时间")
    is_delete = Column(SmallInteger, nullable=True, comment="是否删除")

    def to_dict(self):
        """将模型对象转换为字典"""
        return {
            "id": self.id,
            "salesman_id": self.salesman_id,
            "product_id": self.product_id,
            "browse_time": self.browse_time,
            "browse_duration": self.browse_duration,
            "supplier_id": self.supplier_id,
            "remark": self.remark,
            "created_at": self.created_at,
        }

class ProductCollection(Base):
    """业务员商品收藏表"""
    __tablename__ = "product_collection"

    # 字段定义
    id = Column(BigInteger, primary_key=True, autoincrement=True, comment="收藏ID（主键）")
    salesman_id = Column(BigInteger, nullable=False, comment="业务员ID（关联salesman表，谁收藏的）")
    product_id = Column(BigInteger, nullable=False, comment="商品ID（关联product表，收藏的商品）")
    supplier_id = Column(BigInteger, nullable=False, comment="商品所属供应商ID（冗余字段，优化查询）")
    collect_time = Column(DateTime, nullable=False, default=datetime.now, comment="收藏时间")
    is_cancel = Column(SmallInteger, nullable=False, default=0, comment="是否取消收藏：0-正常收藏，1-已取消")
    cancel_time = Column(DateTime, nullable=True, comment="取消收藏时间")
    remark = Column(String(200), nullable=True, comment="收藏备注（如“推荐给A零售店”）")
    is_delete = Column(SmallInteger, nullable=True, comment="是否删除")

    def to_dict(self):
        """将模型对象转换为字典"""
        return {
            "id": self.id,
            "salesman_id": self.salesman_id,
            "product_id": self.product_id,
            "supplier_id": self.supplier_id,
            "collect_time": self.collect_time,
            "is_cancel": self.is_cancel,
            "cancel_time": self.cancel_time,
            "remark": self.remark,
        }

class OrderInfo(Base):
    """订单信息表（含主/子订单及收货坐标）"""
    __tablename__ = "order_info"

    # 字段定义
    id = Column(BigInteger, primary_key=True, autoincrement=True, comment="订单记录ID（主键）")
    main_order_no = Column(String(32), nullable=False, comment="主订单号（同一笔业务的子订单共享主订单号）")
    sub_order_no = Column(String(32), nullable=False, unique=True,
                          comment="子订单号（唯一，区分同一主订单下的不同供应商/商品）")
    # 关键修改：字段类型改为 JSON，注释同步说明 JSON 格式
    order_product_no = Column(JSON, nullable=True,
                              comment="商品列表：JSON格式，示例：[{\"product_id\":1001,\"quantity\":2,\"price\":39.9}]（product_id关联商品表）")
    supplier_id = Column(BigInteger, nullable=False, comment="供应商ID（关联supplier表）")
    salesman_id = Column(BigInteger, nullable=False, comment="业务员ID（关联salesman表）")
    retail_store_id = Column(BigInteger, nullable=True, comment="零售店ID（关联retail_store表）")
    receive_address = Column(String(255), nullable=False, comment="收货详细地址")
    receive_poi_lng = Column(Numeric(10, 6), nullable=True, comment="收货地址经度（POI坐标）")
    receive_poi_lat = Column(Numeric(10, 6), nullable=True, comment="收货地址纬度（POI坐标）")
    belong_region = Column(BigInteger, nullable=False, comment="所属poi_ID（关联poi_info表）")
    receive_contact = Column(String(50), nullable=False, comment="收货人")
    receive_phone = Column(String(20), nullable=False, comment="收货人电话")
    order_amount = Column(Numeric(12, 2), nullable=False, comment="订单总金额（元）")
    commission_amount = Column(Numeric(10, 2), default=0.00, comment="业务员佣金金额（元）")
    commission_rate = Column(Numeric(5, 2), default=0.00, comment="本次订单佣金比例（%）")
    order_status = Column(SmallInteger, nullable=False, comment="订单状态：0-待支付，1-待发货，2-待收货，3-已完成，4-已取消")
    pay_time = Column(DateTime, nullable=True, comment="支付时间")
    delivery_time = Column(DateTime, nullable=True, comment="发货时间")
    receive_time = Column(DateTime, nullable=True, comment="收货时间")
    remark = Column(String(500), nullable=True, comment="订单备注")
    created_time = Column(DateTime, nullable=False, default=datetime.now, comment="创建时间")
    updated_time = Column(DateTime, nullable=False, default=datetime.now, onupdate=datetime.now, comment="更新时间")
    is_delete = Column(SmallInteger, nullable=True, comment="是否删除")

    def to_dict(self):
        """将模型对象转换为字典"""
        return {
            "id": self.id,
            "main_order_no": self.main_order_no,
            "sub_order_no": self.sub_order_no,
            "order_product_no": self.order_product_no,
            "supplier_id": self.supplier_id,
            "salesman_id": self.salesman_id,
            "retail_store_id": self.retail_store_id,
            "receive_address": self.receive_address,
            "receive_poi_lng": self.receive_poi_lng,
            "receive_poi_lat": self.receive_poi_lat,
        }

class ReturnOrder(Base):
    """退货信息表"""
    __tablename__ = "return_order"

    id = Column(BigInteger, primary_key=True, autoincrement=True, comment="退货记录ID（主键）")
    return_no = Column(String(32), nullable=False, unique=True, comment="退货单号（唯一标识）")
    order_id = Column(BigInteger, nullable=False, index=True, comment="关联的订单ID（关联order_info表的id）")
    sub_order_no = Column(String(32), nullable=False, index=True, comment="关联的子订单号（冗余，关联order_info表的sub_order_no）")
    saleman_id = Column(BigInteger, nullable=False, comment="业务员ID（关联salesman表）")
    return_reason = Column(String(500), nullable=False, comment="退货原因")
    return_quantity = Column(Integer, nullable=False, comment="退货数量")
    return_amount = Column(Numeric(10, 2), nullable=False, comment="退货金额（元）")
    return_commission = Column(Numeric(10, 2), default=0.00, comment="需退回的佣金金额（元，若已结算佣金）")
    return_status = Column(SmallInteger, nullable=False, default=0, index=True, comment="退货状态：0-待审核，1-已退款，2-已拒绝")
    audit_time = Column(DateTime, nullable=True, comment="审核时间")
    audit_remark = Column(String(500), nullable=True, comment="审核备注（如拒绝原因）")
    refund_time = Column(DateTime, nullable=True, comment="退款时间（仅状态为1时有效）")
    is_delete = Column(SmallInteger, nullable=False, default=0, index=True, comment="逻辑删除：0-未删除，1-已删除")
    created_time = Column(DateTime, nullable=False, default=datetime.now, comment="创建时间")
    updated_time = Column(DateTime, nullable=False, default=datetime.now, onupdate=datetime.now, comment="更新时间")

    def to_dict(self):
        """将模型对象转换为字典"""
        return {
            "id": self.id,
            "return_no": self.return_no,
            "order_id": self.order_id,
            "sub_order_no": self.sub_order_no,
            "return_reason": self.return_reason,
            "return_quantity": self.return_quantity,
            "return_amount": self.return_amount,
            "return_commission": self.return_commission,
        }

class ProductCategory(Base):
    """商品类别表（支持一级、二级分类）"""
    __tablename__ = "product_category"

    # 字段定义
    id = Column(BigInteger, primary_key=True, autoincrement=True, comment="类别ID（主键）")
    category_name = Column(String(100), nullable=False, comment="类别名称（如“食品”“饮料”）")
    parent_id = Column(BigInteger, nullable=False, default=0, comment="父类别ID：0-一级类别，非0-二级类别（关联本表id）")
    level = Column(SmallInteger, nullable=False, comment="类别层级：1-一级类别，2-二级类别")
    sort = Column(Integer, nullable=False, default=0, comment="排序值（数字越小越靠前，用于前端展示排序）")
    status = Column(SmallInteger, nullable=False, default=1, comment="状态：0-禁用，1-启用")
    remark = Column(String(500), nullable=True, comment="类别备注（如“包含休闲食品、粮油等”）")
    created_time = Column(DateTime, nullable=False, default=datetime.now, comment="创建时间")
    updated_time = Column(DateTime, nullable=False, default=datetime.now, onupdate=datetime.now, comment="更新时间")
    is_delete = Column(SmallInteger, nullable=False, comment="0-未删除  1-已删除")

    def to_dict(self):
        """将模型对象转换为字典"""
        return {
            "id": self.id,
            "category_name": self.category_name,
            "parent_id": self.parent_id,
            "level": self.level,
            "sort": self.sort,
            "status": self.status,
            "remark": self.remark,
        }

class SupplierTargetGmv(Base):
    """供应商GMV目标表"""
    __tablename__ = "supplier_target_gmv"

    id = Column(BigInteger, primary_key=True, comment="主键")  # 注意原表字段名是` id`（带空格），这里修正为标准`id`
    supplier_id = Column(BigInteger, index=True, nullable=True, comment="供应商id")
    expected_gmv = Column(Numeric(10, 2), nullable=True, comment="供应商设置的期望GMV")
    finished_gmv = Column(Numeric(10, 2), nullable=True, comment="供应商已经完成的gmv")
    target_date = Column(Date, index=True, nullable=True, comment="统计日期")
    remark = Column(String(255), nullable=True, comment="备注信息")
    create_time = Column(DateTime, nullable=False, default=datetime.now, onupdate=datetime.now, comment="此记录创建时间")
    update_time = Column(DateTime, nullable=False, default=datetime.now, onupdate=datetime.now, comment="此纪录修改时间")

    def to_dict(self):
        """将模型对象转换为字典"""
        return {
            "id": self.id,
            "supplier_id": self.supplier_id,
            "expected_gmv": self.expected_gmv,
            "finished_gmv": self.finished_gmv,
            "target_date": self.target_date,
            "remark": self.remark,
            "create_time": self.create_time,
        }

class ShoppingCart(Base):
    """购物车信息表（业务员-零售店-商品关联）"""
    __tablename__ = "shopping_cart"

    # 字段定义（与数据库表完全映射）
    id = Column(BigInteger, primary_key=True, autoincrement=True, comment="购物车记录ID（主键）")
    salesman_id = Column(BigInteger, nullable=False, comment="业务员ID（关联salesman表）")
    retail_store_id = Column(BigInteger, nullable=False, comment="零售店ID（关联retail_store表）")
    product_id = Column(BigInteger, nullable=False, comment="商品ID（关联product表）")
    supplier_id = Column(BigInteger, nullable=False, comment="商品所属供应商ID（冗余字段）")
    product_name = Column(String(200), nullable=False, comment="商品名称")
    product_code = Column(String(50), nullable=False, comment="商品编码")
    specification = Column(String(100), nullable=False, comment="商品规格")
    unit = Column(String(20), nullable=False, comment="计量单位")
    selling_price = Column(Numeric(10, 2), nullable=False, comment="加入购物车时的销售单价（元/单位）")
    quantity = Column(Integer, nullable=False, default=1, comment="商品数量（需满足商品起售规格）")
    selected = Column(SmallInteger, nullable=False, default=1, comment="是否选中：0-未选中，1-选中")
    add_time = Column(DateTime, nullable=False, default=datetime.now, comment="加入购物车时间")
    update_time = Column(DateTime, nullable=False, default=datetime.now, onupdate=datetime.now, comment="最后更新时间")
    is_delete = Column(SmallInteger, nullable=False, default=0, comment="逻辑删除：0-未删除，1-已删除")

    def to_dict(self):
        """将模型对象转换为字典"""
        return {
            "id": self.id,
            "salesman_id": self.salesman_id,
            "retail_store_id": self.retail_store_id,
            "product_id": self.product_id,
            "supplier_id": self.supplier_id,
            "product_name": self.product_name,
            "product_code": self.product_code,
            "specification": self.specification,
            "unit": self.unit,
            "selling_price": self.selling_price,
            "quantity": self.quantity,
            "selected": self.selected,
            "add_time": self.add_time,
            "update_time": self.update_time,
            "is_delete": self.is_delete
        }

class PoiInfo(Base):
    """POI信息表（存储地图坐标及关联业务信息）"""
    __tablename__ = "poi_info"

    # 字段定义（与数据库表完全映射，精准匹配类型和约束）
    id = Column(BigInteger, primary_key=True, autoincrement=True, comment="POI主键ID")
    poi_name = Column(String(100), nullable=False, comment="POI名称（如“XX大厦”“XX零售店”）")
    poi_address = Column(String(255), nullable=False, comment="POI详细地址（精确到门牌号）")
    poi_lng = Column(Numeric(12, 8), nullable=False, comment="POI经度（8位小数，厘米级精度）")
    poi_lat = Column(Numeric(12, 8), nullable=False, comment="POI纬度（8位小数，厘米级精度）")
    poi_type = Column(SmallInteger, nullable=False, comment="POI类型：1-零售店地址，2-供应商地址，3-自提点，4-其他")
    related_id = Column(BigInteger, nullable=True, comment="关联业务ID（关联retail_store.id/supplier.id等）")
    poi_remark = Column(String(500), nullable=True, comment="POI备注（如“零售店常用收货点”）")
    city = Column(String(50), nullable=True, comment="所属城市（如“北京市”）")
    district = Column(String(50), nullable=True, comment="所属区县（如“朝阳区”）")
    status = Column(SmallInteger, nullable=False, default=1, comment="状态：0-禁用，1-正常")
    created_time = Column(DateTime, nullable=False, default=datetime.now, comment="创建时间")
    updated_time = Column(DateTime, nullable=False, default=datetime.now, onupdate=datetime.now, comment="更新时间")
    is_delete = Column(SmallInteger, nullable=False, default=0, comment="逻辑删除：0-未删除，1-已删除")

    def to_dict(self):
        """将模型对象转换为字典"""
        return {
            "id": self.id,
            "poi_name": self.poi_name,
            "poi_address": self.poi_address,
            "poi_lng": self.poi_lng,
            "poi_lat": self.poi_lat,
            "poi_type": self.poi_type,
            "related_id": self.related_id,
            "poi_remark": self.poi_remark,
            "city": self.city,
            "district": self.district,
            "status": self.status,
            "created_time": self.created_time,
            "updated_time": self.updated_time,
            "is_delete": self.is_delete
        }

class SalemanCategoryPreSort(Base):
    """销售人员/分类预排序结果表"""
    __tablename__ = "saleman_category_pre_sort"

    # 字段定义（精准映射数据库结构，tag 改为 tinyint 对应 SmallInteger）
    id = Column(BigInteger, primary_key=True, autoincrement=True, comment="主键ID")
    saleman_or_category_id = Column(BigInteger, nullable=False, comment="销售人员ID或分类ID")
    pre_sort_result = Column(JSON, nullable=True, comment="预排序结果（JSONL格式，存储为JSON数组或原始JSONL文本）")
    stat_day = Column(Date, nullable=True, comment="统计日期")  # 新增日期字段
    tag = Column(SmallInteger, nullable=False, comment="类型标记：1=销售人员，2=分类")
    is_delete = Column(SmallInteger, nullable=True, default=0, comment="逻辑删除 0-未删除  1-已删除")  # 新增逻辑删除

    def to_dict(self):
        """将模型对象转换为字典"""
        return {
            "id": self.id,
            "saleman_or_category_id": self.saleman_or_category_id,
            "pre_sort_result": self.pre_sort_result,
            "stat_day": self.stat_day,
            "tag": self.tag,
            "is_delete": self.is_delete
        }

from sqlalchemy import Column, Integer, String, BigInteger, SmallInteger, Float, DateTime, DECIMAL, Boolean, text
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime

Base = declarative_base()

class Salesman(Base):
    """用户表"""
    __tablename__ = "eb_user"

    # 字段定义（完全映射数据库表结构）
    id = Column(Integer, primary_key=True, autoincrement=True, comment="用户id")
    account = Column(String(32), nullable=False, default='', comment="用户账号")
    pwd = Column(String(32), nullable=False, default='', comment="用户密码")
    real_name = Column(String(25), nullable=False, default='', comment="真实姓名")
    birthday = Column(String(32), nullable=False, default='', comment="生日")
    identity_card_no = Column(String(20), nullable=False, default='', comment="身份证号码")
    tag_id = Column(String(255), nullable=False, default='', comment="标签id,英文逗号分隔")
    nickname = Column(String(255), nullable=False, default='', comment="用户昵称")
    avatar = Column(String(256), nullable=False, default='', comment="用户头像")
    phone = Column(String(50), nullable=False, default='', comment="手机号码")
    country = Column(String(20), nullable=False, default='CN', comment="国家，中国CN，其他OTHER")
    province = Column(String(20), nullable=False, default='', comment="省份")
    city = Column(String(20), nullable=False, default='', comment="城市")
    district = Column(String(64), nullable=False, default='', comment="区")
    address = Column(String(255), nullable=False, default='', comment="详细地址")
    sex = Column(SmallInteger, nullable=False, default=1, comment="性别，0未知，1男，2女，3保密")
    integral = Column(Integer, nullable=False, default=0, comment="用户积分")
    experience = Column(Integer, nullable=False, default=0, comment="用户经验")
    now_money = Column(DECIMAL(16, 2), nullable=False, default=000, comment="用户余额")
    brokerage_price = Column(DECIMAL(8, 2), nullable=False, default=000, comment="佣金金额")
    level = Column(SmallInteger, nullable=False, default=0, comment="等级")
    sign_num = Column(Integer, nullable=False, default=0, comment="连续签到天数")
    is_wechat_public = Column(SmallInteger, nullable=False, default=0, comment="是否关联公众号")
    is_wechat_routine = Column(SmallInteger, nullable=False, default=0, comment="是否关联小程序")
    pay_count = Column(Integer, nullable=False, default=0, comment="用户购买次数")
    is_promoter = Column(SmallInteger, nullable=False, default=0, comment="是否为业务员")
    promoter_time = Column(DateTime, nullable=True, comment="成为分销员时间")
    spread_uid = Column(Integer, nullable=False, default=0, comment="上级推广员id")
    spread_time = Column(DateTime, nullable=True, comment="绑定上级推广员时间")
    spread_count = Column(Integer, nullable=False, default=0, comment="下级人数")
    register_type = Column(String(32), nullable=False, default='', comment="注册类型：public-公众号，mini-小程序，H5-H5,iosWx-微信ios，androidWx-微信安卓，ios-ios")
    add_ip = Column(String(16), nullable=False, default='', comment="创建ip")
    last_ip = Column(String(16), nullable=False, default='', comment="最后一次登录ip")
    last_login_time = Column(DateTime, nullable=True, comment="最后一次登录时间")
    status = Column(SmallInteger, nullable=False, default=1, comment="1为正常，0为禁止")
    mark = Column(String(255), nullable=False, default='', comment="备注")
    create_time = Column(DateTime, nullable=False, default=datetime.now, comment="添加时间")
    update_time = Column(DateTime, nullable=False, default=datetime.now, onupdate=datetime.now, comment="更新时间")
    is_logoff = Column(SmallInteger, nullable=False, default=0, comment="是否注销")
    logoff_time = Column(DateTime, nullable=True, comment="注销时间")
    is_wechat_ios = Column(SmallInteger, nullable=False, default=0, comment="是否关联微信ios")
    is_wechat_android = Column(SmallInteger, nullable=False, default=0, comment="是否关联微信android")
    is_binding_ios = Column(SmallInteger, nullable=False, default=0, comment="是否关联ios")
    signature = Column(String(100), nullable=False, default='', comment="用户签名")
    is_paid_member = Column(SmallInteger, nullable=False, default=0, comment="是否付费会员")
    paid_member_expiration_time = Column(DateTime, nullable=True, comment="付费会员到期时间")
    is_permanent_paid_member = Column(SmallInteger, nullable=False, default=0, comment="是否永久付费会员")
    is_wechat_pc = Column(SmallInteger, nullable=False, default=0, comment="是否关联微信网站应用PC")
    review_status = Column(SmallInteger, nullable=True, comment="0待审核，1审核通过，2审核拒绝")
    review_reson = Column(String(500), nullable=True, default=None, comment="拒绝原因")
    bind_mer_id = Column(Integer, nullable=True, default=None, comment="绑定供应商ID")
    bind_time = Column(String(255), nullable=True, default=None, comment="绑定供应商时间")
    now_unmoney = Column(DECIMAL(16, 2), nullable=False, default=000, comment="用户未结算余额")

    def to_dict(self):
        """将模型对象转换为字典"""
        return {
            "id": self.id,
            "account": self.account,
            "pwd": self.pwd,
            "real_name": self.real_name,
            "birthday": self.birthday,
            "identity_card_no": self.identity_card_no,
            "tag_id": self.tag_id,
            "nickname": self.nickname,
            "avatar": self.avatar,
            "phone": self.phone,
            "country": self.country,
            "province": self.province,
            "city": self.city,
            "district": self.district,
            "address": self.address,
            "sex": self.sex,
            "integral": self.integral,
            "experience": self.experience,
            "now_money": float(self.now_money) if self.now_money else 000,
            "brokerage_price": float(self.brokerage_price) if self.brokerage_price else 000,
            "level": self.level,
            "sign_num": self.sign_num,
            "is_wechat_public": self.is_wechat_public,
            "is_wechat_routine": self.is_wechat_routine,
            "pay_count": self.pay_count,
            "is_promoter": self.is_promoter,
            "promoter_time": self.promoter_time.strftime('%Y-%m-%d %H:%M:%S') if self.promoter_time else None,
            "spread_uid": self.spread_uid,
            "spread_time": self.spread_time.strftime('%Y-%m-%d %H:%M:%S') if self.spread_time else None,
            "spread_count": self.spread_count,
            "register_type": self.register_type,
            "add_ip": self.add_ip,
            "last_ip": self.last_ip,
            "last_login_time": self.last_login_time.strftime('%Y-%m-%d %H:%M:%S') if self.last_login_time else None,
            "status": self.status,
            "mark": self.mark,
            "create_time": self.create_time.strftime('%Y-%m-%d %H:%M:%S') if self.create_time else None,
            "update_time": self.update_time.strftime('%Y-%m-%d %H:%M:%S') if self.update_time else None,
            "is_logoff": self.is_logoff,
            "logoff_time": self.logoff_time.strftime('%Y-%m-%d %H:%M:%S') if self.logoff_time else None,
            "is_wechat_ios": self.is_wechat_ios,
            "is_wechat_android": self.is_wechat_android,
            "is_binding_ios": self.is_binding_ios,
            "signature": self.signature,
            "is_paid_member": self.is_paid_member,
            "paid_member_expiration_time": self.paid_member_expiration_time.strftime('%Y-%m-%d %H:%M:%S') if self.paid_member_expiration_time else None,
            "is_permanent_paid_member": self.is_permanent_paid_member,
            "is_wechat_pc": self.is_wechat_pc,
            "review_status": self.review_status,
            "review_reson": self.review_reson,
            "bind_mer_id": self.bind_mer_id,
            "bind_time": self.bind_time,
            "now_unmoney": float(self.now_unmoney) if self.now_unmoney else 000
        }

class ProductCluster(Base):
    """商品聚类表（关联商品与所属分类集群）"""
    __tablename__ = "product_cluster"

    # 字段定义（完全映射数据库表结构）
    id = Column(BigInteger, primary_key=True, comment="主键")  # 注意：表结构未显式声明AUTO_INCREMENT，若需自增可添加 autoincrement=True
    product_id = Column(BigInteger, nullable=False, comment="商品表id,关联商品表主键id")
    cluster_num = Column(Integer, nullable=True, comment="商品所属分类的类别id")
    created_time = Column(DateTime, nullable=False, default=datetime.now, comment="创建时间")
    updated_time = Column(DateTime, nullable=False, default=datetime.now, onupdate=datetime.now, comment="更新时间")

    def to_dict(self):
        """将模型对象转换为字典"""
        return {
            "id": self.id,
            "product_id": self.product_id,
            "cluster_num": self.cluster_num,
            "created_time": self.created_time,
            "updated_time": self.updated_time
        }


class EbBrowseRecord(Base):
    """浏览记录表（存储用户-商品的浏览关联）"""
    __tablename__ = "eb_browse_record"

    # 字段定义（完全映射数据库表结构）
    uid = Column(Integer, nullable=False, default=0, comment="用户id")
    product_id = Column(Integer, nullable=False, default=0, comment="商品id")
    date = Column(String(12), nullable=False, default="", comment="日期：年-月-日")
    create_time = Column(TIMESTAMP,
        nullable=True,
        default=datetime.now,
        onupdate=datetime.now,
        comment="创建时间（更新时自动刷新）"
    )

    # 核心修改：添加 uid + product_id 复合主键
    __table_args__ = (
        # 复合主键：确保同一用户对同一商品仅存一条浏览记录
        PrimaryKeyConstraint("uid", "product_id", name="PRIMARY"),
        # 保留原有的日期索引（如需）
        # Index("date", "date", comment="日期索引（按日期筛选浏览记录）"),
    )
    def to_dict(self):
        """将模型对象转换为字典"""
        return {
            "uid": self.uid,
            "product_id": self.product_id,
            "date": self.date,
            "create_time": self.create_time
        }


class EbMerchantOrder(Base):
    """商户订单表"""
    __tablename__ = "eb_merchant_order"

    # 字段定义（完全映射数据库表结构，含默认值和约束）
    id = Column(Integer, primary_key=True, autoincrement=True, comment="订单ID")
    order_no = Column(String(32), nullable=True, comment="订单号")
    mer_id = Column(Integer, nullable=False, comment="商户ID")
    uid = Column(Integer, nullable=False, comment="用户id")
    real_name = Column(String(32), nullable=False, default="", comment="收货人姓名")
    user_phone = Column(String(18), nullable=False, default="", comment="收货人电话")
    user_address = Column(String(100), nullable=False, default="", comment="收货详细地址")
    total_num = Column(Integer, nullable=False, default=0, comment="订单商品总数")
    pro_total_price = Column(Numeric(8, 2), nullable=False, comment="商品总价")
    total_postage = Column(Numeric(8, 2), nullable=False, comment="邮费")
    total_price = Column(Numeric(8, 2), nullable=False, comment="订单总价")
    pay_price = Column(Numeric(8, 2), nullable=False, comment="实际支付金额")
    pay_postage = Column(Numeric(8, 2), nullable=False, comment="支付邮费")
    use_integral = Column(Integer, nullable=False, default=0, comment="使用积分")
    integral_price = Column(Numeric(8, 2), nullable=False, comment="积分抵扣金额")
    coupon_id = Column(Integer, nullable=False, default=0, comment="优惠券id")
    coupon_price = Column(Numeric(8, 2), nullable=False, comment="优惠券金额")
    pay_type = Column(String(20), nullable=False, default="", comment="支付方式:weixin,alipay,yue")
    pay_channel = Column(String(20), nullable=False, default="",
                         comment="支付渠道：public-公众号,mini-小程序，h5-网页支付,yue-余额，wechatIos-微信Ios，wechatAndroid-微信Android,alipay-支付宝，alipayApp-支付宝App")
    gain_integral = Column(Integer, nullable=False, default=0, comment="赠送积分")
    user_remark = Column(String(255), nullable=False, default="", comment="用户备注")
    merchant_remark = Column(String(255), nullable=False, default="", comment="商户备注")
    shipping_type = Column(SmallInteger, nullable=False, default=1, comment="配送方式 1=快递 ，2=门店自提,3=虚拟发货")
    first_brokerage = Column(Numeric(8, 2), nullable=False, comment="一级返佣金额")
    second_brokerage = Column(Numeric(8, 2), nullable=False, comment="二级返佣金额")
    commission_charge = Column(Numeric(8, 2), nullable=False, comment="平台手续费")
    verify_code = Column(String(12), nullable=False, default="", comment="核销码")
    delivery_type = Column(String(20), nullable=False, default="express",
                           comment="发货类型：express-快递,fictitious-虚拟发货,merchant-商家配送，noNeed-无需发货")
    is_split_delivery = Column(SmallInteger, nullable=False, default=0, comment="是否拆分发货")
    seckill_id = Column(Integer, nullable=False, default=0, comment="秒杀商品ID 0-非砍价商品")
    bargain_user_id = Column(Integer, nullable=False, default=0, comment="用户砍价活动id 0-没有")
    bargain_id = Column(Integer, nullable=False, default=0, comment="砍价id 0-没有砍价")
    pink_id = Column(Integer, nullable=False, default=0, comment="拼团id 0-没有拼团")
    combination_id = Column(Integer, nullable=False, default=0, comment="拼团商品id 0-一般商品")
    clerk_id = Column(Integer, nullable=False, default=0, comment="核销员id")
    type = Column(Integer, nullable=False, default=0, comment="订单类型:0-基础订单,1-秒杀订单,2-拼团订单")
    create_time = Column(TIMESTAMP, nullable=True, default=datetime.now, comment="创建时间")
    update_time = Column(TIMESTAMP, nullable=False, default=datetime.now, onupdate=datetime.now, comment="更新时间")
    mer_coupon_price = Column(Numeric(8, 2), nullable=False, comment="商户优惠券金额")
    plat_coupon_price = Column(Numeric(8, 2), nullable=False, comment="平台优惠券金额")
    svip_discount_price = Column(Numeric(8, 2), nullable=False, comment="svip优惠金额")
    is_svip = Column(SmallInteger, nullable=False, default=0, comment="是否svip订单")
    second_type = Column(Integer, nullable=False, default=0,
                         comment="订单二级类型:0-普通订单，1-积分订单，2-虚拟订单，4-视频号订单，5-云盘订单，6-卡密订单")


class EbOrder(Base):
    """订单表（区分业务员统一下单，关联供应商与业务员）"""
    __tablename__ = "eb_order"

    #  字段定义
    id = Column(Integer, primary_key=True, autoincrement=True, comment='订单ID')
    order_no = Column(String(32), nullable=False, comment='订单号', index=True)
    order_unify_no = Column(String(32), nullable=False, comment='统一订单号（区分业务员统一下单id）')
    mer_id = Column(Integer, nullable=False, default=0, comment='供应商ID,商户订单等级有值')
    uid = Column(Integer, nullable=False, comment='业务员id')
    total_num = Column(Integer, nullable=False, default=0, comment='订单商品总数')
    pro_total_price = Column(DECIMAL(8, 2), nullable=False, comment='商品总价')
    total_postage = Column(DECIMAL(8, 2), nullable=False, comment='邮费')
    total_price = Column(DECIMAL(8, 2), nullable=False, comment='订单总价')
    coupon_price = Column(DECIMAL(8, 2), nullable=False, comment='优惠券金额')
    use_integral = Column(Integer, nullable=False, default=0, comment='使用积分')
    integral_price = Column(DECIMAL(8, 2), nullable=False, comment='积分抵扣金额')
    pay_price = Column(DECIMAL(8, 2), nullable=False, comment='实际支付金额')
    pay_postage = Column(DECIMAL(8, 2), nullable=False, comment='支付邮费')
    # 用 SmallInteger 替代 TinyInteger（MySQL 中 TINYINT 对应 SmallInteger）
    paid = Column(SmallInteger, nullable=False, default=0, comment='支付状态')
    pay_time = Column(TIMESTAMP, nullable=True, comment='支付时间')
    pay_type = Column(String(32), nullable=False, default='', comment='支付方式:weixin,alipay,yue')
    pay_channel = Column(String(20), nullable=False, default='', comment='支付渠道：public-公众号,mini-小程序，h5-网页支付,yue-余额，wechatIos-微信Ios，wechatAndroid-微信Android,alipay-支付宝，alipayApp-支付宝App')
    status = Column(SmallInteger, nullable=False, default=0, comment='订单状态（0：待支付，1：待发货,2：部分发货， 3：待核销，4：待收货,5：已收货,6：已完成，9：已取消）')
    refund_status = Column(SmallInteger, nullable=False, default=0, comment='退款状态：0 未退款 ，1 退款待审核， 2 同意退款，3拒绝退款')
    cancel_status = Column(SmallInteger, nullable=False, default=0, comment='取消状态：0-未取消，1 取消待审核， 2 同意取消，3 拒绝取消')
    after_sales_status = Column(SmallInteger, nullable=False, default=0, comment='当前售后状态：0 正常，1 退款待审核， 2 同意退款，3拒绝退款，4 取消待审核， 5 同意取消，6 拒绝取消')
    is_user_del = Column(SmallInteger, nullable=False, default=0, comment='用户是否删除')
    is_merchant_del = Column(SmallInteger, nullable=False, default=0, comment='供应商是否删除')
    gain_integral = Column(Integer, nullable=False, default=0, comment='赠送积分')
    out_trade_no = Column(String(32), nullable=False, default='', comment='供应商系统内部的订单号,32个字符内、可包含字母, 其他说明见商户订单号')
    redirect = Column(String(500), nullable=False, default='', comment='支付重定向地址')
    type = Column(Integer, nullable=False, default=0, comment='订单类型:0-基础订单,1-秒杀订单,2-拼团订单')
    level = Column(Integer, nullable=False, default=0, comment='订单等级:0-平台订单，1-商户订单')
    plat_order_no = Column(String(32), nullable=False, default='', comment='平台订单号')
    is_del = Column(SmallInteger, nullable=True, default=0, comment='是否删除')
    receiving_time = Column(TIMESTAMP, nullable=True, comment='收货时间')
    create_time = Column(TIMESTAMP, nullable=True, default=func.current_timestamp(), comment='创建时间')
    update_time = Column(TIMESTAMP, nullable=False, default=func.current_timestamp(), onupdate=func.current_timestamp(), comment='更新时间')
    mer_coupon_price = Column(DECIMAL(8, 2), nullable=False, comment='供应商优惠券金额')
    plat_coupon_price = Column(DECIMAL(8, 2), nullable=False, comment='平台优惠券金额')
    plat_coupon_id = Column(Integer, nullable=False, default=0, comment='平台优惠券id')
    svip_discount_price = Column(DECIMAL(8, 2), nullable=False, comment='svip优惠金额')
    is_svip = Column(SmallInteger, nullable=False, default=0, comment='是否svip订单')
    second_type = Column(Integer, nullable=False, default=0, comment='订单二级类型:0-普通订单，1-积分订单，2-虚拟订单，4-视频号订单，5-云盘订单，6-卡密订单')
    redeem_integral = Column(Integer, nullable=False, default=0, comment='兑换积分')
    system_form_id = Column(Integer, nullable=False, default=0, comment='系统表单ID')
    order_extend = Column(String(1024), nullable=False, default='', comment='系统表单数据')
    group_buy_record_status = Column(Integer, nullable=False, default=99, comment='拼团订单状态：0=进行中，10=已成功，-1=已失败, 99=非拼团订单')
    order_type = Column(Integer, nullable=True, comment='订单类型：1一方订单，2三方订单')
    settlement_status = Column(Integer, nullable=True, comment='结算状态：0未结算，1已结算')
    settlement_time = Column(TIMESTAMP, nullable=True, comment='结算时间')
    cancel_time = Column(TIMESTAMP, nullable=True, comment='订单取消时间')
    real_name = Column(String(32), nullable=True, default='', comment='收货人姓名')
    user_phone = Column(String(18), nullable=True, default='', comment='收货人电话')
    user_address = Column(String(100), nullable=True, default='', comment='收货详细地址')
    shipping_type = Column(SmallInteger, nullable=True, default=1, comment='配送方式 1=货车配送 ，2=快递配送')
    user_remark = Column(String(255), nullable=True, default='', comment='用户备注')
    merchant_remark = Column(String(255), nullable=True, default='', comment='商户备注')
    belong_region = Column(BigInteger, nullable=True, comment='归属区域')
    salesman_longitude = Column(String(255), nullable=True, comment='下单地址（经度）')
    salesman_latitude = Column(String(255), nullable=True, comment='下单地址（纬度）')
    receive_longitude = Column(String(255), nullable=True, comment='收货人地址（经度）')
    receive_latitude = Column(String(255), nullable=True, comment='收货人地址（纬度）')
    belonging_region = Column(Text, nullable=True, comment='订单所属区域')


class EbOrderDetail(Base):
    """订单详情表（存储订单关联的商品明细信息）"""
    __tablename__ = "eb_order_detail"

    # 字段定义（完全映射数据库表结构，含默认值和约束）
    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键")
    order_no = Column(String(32), nullable=True, comment="订单号（关联eb_order表order_no）")
    mer_id = Column(Integer, nullable=False, comment="供应商ID")
    uid = Column(Integer, nullable=False, comment="业务员id")
    product_id = Column(Integer, nullable=False, default=0, comment="商品ID")
    product_name = Column(String(128), nullable=False, comment="商品名称")
    image = Column(String(256), nullable=False, comment="商品图片")
    attr_value_id = Column(Integer, nullable=False, comment="商品规格值 ID")
    sku = Column(String(128), nullable=False, comment="商品sku")
    price = Column(Numeric(8, 2), nullable=False, comment="商品单价")
    vip_price = Column(Numeric(8, 2), nullable=False, comment="会员价格")
    pay_price = Column(Numeric(8, 2), nullable=False, comment="实际支付金额")
    pay_num = Column(Integer, nullable=False, default=0, comment="购买数量")
    weight = Column(Numeric(8, 2), nullable=False, comment="重量")
    volume = Column(Numeric(8, 2), nullable=False, comment="体积")
    is_reply = Column(SmallInteger, nullable=False, default=0, comment="是否评价，0-未评价，1-已评价")
    is_receipt = Column(SmallInteger, nullable=False, default=0, comment="是否收货，0-未收货，1-已收货")
    sub_brokerage_type = Column(SmallInteger, nullable=False, default=0,
                                comment="分佣类型:0-不参与分佣，1-单独分佣，2-默认分佣")
    brokerage = Column(Integer, nullable=False, default=0, comment="一级返佣比例")
    brokerage_two = Column(Integer, nullable=False, default=0, comment="二级返佣比例")
    freight_fee = Column(Numeric(8, 2), nullable=False, comment="运费金额")
    coupon_price = Column(Numeric(8, 2), nullable=False, comment="优惠券金额")
    use_integral = Column(Integer, nullable=False, default=0, comment="使用积分")
    integral_price = Column(Numeric(8, 2), nullable=False, comment="积分抵扣金额")
    gain_integral = Column(Integer, nullable=False, default=0, comment="赠送积分")
    product_type = Column(Integer, nullable=False, default=0,
                          comment="基础类型：0=普通商品,1-积分商品,2-虚拟商品,4=视频号,5-云盘商品,6-卡密商品")
    first_brokerage_fee = Column(Numeric(8, 2), nullable=False, comment="一级返佣金额")
    second_brokerage_fee = Column(Numeric(8, 2), nullable=False, comment="二级返佣金额")
    delivery_num = Column(Integer, nullable=False, default=0, comment="发货数量")
    apply_refund_num = Column(Integer, nullable=False, default=0, comment="申请退款数量")
    refund_num = Column(Integer, nullable=False, default=0, comment="退款数量")
    refund_price = Column(Numeric(8, 2), nullable=False, comment="退款金额")
    refund_use_integral = Column(Integer, nullable=False, default=0, comment="退使用积分")
    refund_integral_price = Column(Numeric(8, 2), nullable=False, comment="退款积分抵扣金额")
    refund_gain_integral = Column(Integer, nullable=False, default=0, comment="退赠送积分")
    refund_first_brokerage_fee = Column(Numeric(8, 2), nullable=False, comment="退一级返佣金额")
    refund_second_brokerage_fee = Column(Numeric(8, 2), nullable=False, comment="退二级返佣金额")
    create_time = Column(TIMESTAMP, nullable=True, default=datetime.now, comment="创建时间")
    update_time = Column(TIMESTAMP, nullable=False, default=datetime.now, onupdate=datetime.now, comment="更新时间")
    mer_coupon_price = Column(Numeric(8, 2), nullable=False, comment="供应商优惠券金额")
    plat_coupon_price = Column(Numeric(8, 2), nullable=False, comment="平台优惠券金额")
    refund_plat_coupon_price = Column(Numeric(8, 2), nullable=False, comment="退还平台优惠券金额")
    refund_freight_fee = Column(Numeric(8, 2), nullable=False, comment="退运费金额")
    expand = Column(String(512), nullable=False, default="", comment="拓展文本，例云盘链接")
    card_secret_ids = Column(String(255), nullable=False, default="", comment="卡密ID字符串")
    is_svip = Column(SmallInteger, nullable=False, default=0, comment="是否svip订单")
    is_paid_member_product = Column(SmallInteger, nullable=False, default=0, comment="是否付费会员商品")
    product_marketing_type = Column(Integer, nullable=False, default=0, comment="营销类型：0=基础商品,1=秒杀,2=拼团")
    redeem_integral = Column(Integer, nullable=False, default=0, comment="兑换积分")
    pro_refund_switch = Column(SmallInteger, nullable=False, default=1, comment="商品是否支持退款")
    group_buy_activity_id = Column(Integer, nullable=False, default=0, comment="拼团活动id")


class OrderBelongArea(Base):
    """订单归属区域表"""
    __tablename__ = "order_belong_area"
    # 字段定义（完全映射数据库表结构，含默认值和约束）
    id = Column(BigInteger, primary_key=True, autoincrement=True, comment="主键")
    order_unify_no = Column(String(32), nullable=False, comment="统一订单号（区分业务员统一下单id）")
    order_no = Column(String(32), nullable=False, comment="订单号")
    supplier_id = Column(Integer, nullable=False, default=0, comment="供应商ID,商户订单等级有值")
    salesman_id = Column(Integer, nullable=False, comment="业务员id")
    belong_region = Column(Integer, nullable=False, comment="归属区域ID")
    stat_date = Column(Date, nullable=True, comment="统计日期")
    remark = Column(String(255), nullable=True, comment="备注信息")
    create_time = Column(DateTime, nullable=False, default=func.current_timestamp(), comment="此记录创建时间")
    update_time = Column(DateTime, nullable=False, default=func.current_timestamp(), onupdate=func.current_timestamp(), comment="此纪录修改时间")

class RetailerRecordInfo(Base):
    __tablename__ = "retailer_record_info"

    id = Column(BigInteger, primary_key=True, autoincrement=True, comment="主键ID")
    retailer_store_id = Column(String(64), nullable=False, comment="零售店ID")
    address_latitude = Column(DECIMAL(10, 6), nullable=False, comment="地址纬度")
    address_longitude = Column(DECIMAL(11, 6), nullable=False, comment="地址经度")
    contact_info = Column(String(255), default="", comment="联系方式")
    phone_number = Column(String(20), nullable=False, comment="手机号")
    poi_id = Column(BigInteger, nullable=True, comment="所属POI ID")
    create_time = Column(DateTime, default=datetime.now, nullable=False, comment="创建时间")
    update_time = Column(DateTime, default=datetime.now, onupdate=datetime.now, nullable=False, comment="修改时间")
    is_delete = Column(Boolean, default=False, comment="0-未删除 1-删除")


