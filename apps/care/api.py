"""养老小程序适配 API（care 业务域）。

本模块是 djangosite（xsapp）小程序后端的 ShopXO 适配层：路由契约、请求体、
响应字段、错误文案与 djangosite/xsapi/views.py 完全一致，因此小程序前端页面与
store.js 无需改动，只需 api.js 调整认证方式（Bearer token -> ShopXO 会话 Cookie）。

所有视图均 csrf_exempt（小程序不携带 CSRF token，凭证通过会话 Cookie 传递），
错误统一返回 {"detail": "..."} JSON + 对应 HTTP 状态码，与 djangosite 对齐。

商品/分类的业务标识（type、unit、duration、tag、specs、flow、guarantees、分类 key、
商品 key）在迁移时写入 ShopXO 扩展字段：
- 商品 key      -> Goods.coding
- 分类/子分类 key -> GoodsCategory.key
- type/unit/duration/tag/specs/flow/guarantees -> GoodsParams(scope=1)
"""
from __future__ import annotations

import functools
import json
import math
import re
from datetime import datetime

from django.db import transaction
from django.db.models import Q
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.utils.html import escape
from django.views.decorators.csrf import csrf_exempt

from apps.care.models import Banner, Booking, Feedback, HotKeyword, ServicePoint, Staff, TimeSlot
from apps.cart.models import Cart
from apps.design.models import CustomView
from apps.goods.models import Brand, Goods, GoodsBrowse, GoodsCategory, GoodsCategoryJoin, GoodsComments, GoodsFavor, GoodsParams, GoodsSpecBase
from apps.core.models import Article, Express
from apps.order.models import Order, OrderAddress, OrderDetail, OrderExpress, Payment, OrderAftersale
from apps.user.models import SearchHistory, User, UserAddress
from services import aftersale as aftersale_service
from services import booking as booking_service
from services import config as config_service
from services import design as design_service
from services import i18n as i18n_service
from services import order as order_service
from services import richtext as richtext_service
from services.common import now_ts

PHONE_RE = re.compile(r"^1\d{10}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

CART_MAX_QTY = 99
HISTORY_LIMIT = 30
SEARCH_HISTORY_LIMIT = 10
MAX_CONTENT = 500

DEFAULT_LAT = 34.6245
DEFAULT_LNG = 118.3457
DEFAULT_ADDRESS = "山东省临沂市郯城县归昌乡中心街 18 号 1 号楼 102"
AVATAR = "/assets/common/avatar.png"

# djangosite 订单状态字符串（小程序契约）
ORDER_STATUSES = (
    "pending_pay",
    "pending_send",
    "pending_service",
    "pending_receive",
    "pending_comment",
    "refund",
    "completed",
    "cancelled",
)
ORDER_TRANSITIONS = {
    "pay": (("pending_pay",), None),
    "cancel": (("pending_pay",), "cancelled"),
    "ship": (("pending_send",), "pending_receive"),
    "receive": (("pending_receive",), "pending_comment"),
    "finish": (("pending_service",), "pending_comment"),
    "refund": (("pending_send",), "refund"),
    "comment": (("pending_comment",), "completed"),
}
REFUND_EXTRA_SOURCES = ("pending_service", "pending_receive")

SORT_KEYS = {"default", "sales", "price_asc", "price_desc"}
PRODUCT_TYPES = {"service", "goods"}


class ApiError(Exception):
    """带 HTTP 状态码与 detail 文案的业务异常（与 djangosite 一致）。"""

    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _site_guard():
    """后台「站点设置」落地：home_site_web_state=0 时整站不可用，关闭原因透出给前端。"""
    if config_service.get_int("home_site_web_state", 1) == 0:
        reason = config_service.get("home_site_close_reason", "")
        raise ApiError(503, ("站点已关闭：" + reason) if reason else "站点已关闭，请稍后再试")


def api_view(view):
    """统一装饰器：豁免 CSRF，把 ApiError 转成 {"detail": ...} JSON 响应，并执行站点开关守卫。"""

    @functools.wraps(view)
    @csrf_exempt
    def wrapper(request, *args, **kwargs):
        try:
            _site_guard()
            return view(request, *args, **kwargs)
        except ApiError as exc:
            return JsonResponse({"detail": exc.detail}, status=exc.status)

    return wrapper


# ---------------------------------------------------------------- 工具
def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def ts_str(ts: int) -> str:
    if not ts:
        return now_str()
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


def haversine(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r_earth = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lng / 2) ** 2
    )
    return r_earth * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def format_distance(km: float) -> str:
    if km < 1:
        return f"{max(1, math.floor(km * 1000 + 0.5))} m"
    return f"{km:.2f} km"


def split_list(text: str) -> list[str]:
    return [part.strip() for part in (text or "").split("、") if part.strip()]


def parse_json(text: str):
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return {}


def body_json(request: HttpRequest) -> dict:
    try:
        return json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        raise ApiError(400, "请求体不是合法 JSON")


def current_user_or_401(request: HttpRequest) -> User:
    """从 ShopXO 会话中取当前用户，未登录抛 401（小程序契约）。"""
    user_id = request.session.get("user_id") or 0
    if not user_id:
        raise ApiError(401, "未登录，请先获取登录凭证")
    user = User.objects.filter(id=user_id).first()
    if user is None or user.status == 2:
        raise ApiError(401, "未登录，请先获取登录凭证")
    return user


def goods_params_map(goods_id: int) -> dict:
    return {p.name: p.value for p in GoodsParams.objects.filter(goods_id=goods_id).order_by("id")}


def goods_price(goods: Goods) -> float:
    base = GoodsSpecBase.objects.filter(goods_id=goods.id).order_by("id").first()
    if base:
        return float(base.price)
    return float(goods.min_price or 0)


def goods_original_price(goods: Goods) -> float:
    base = GoodsSpecBase.objects.filter(goods_id=goods.id).order_by("id").first()
    if base:
        return float(base.original_price or 0)
    return float(goods.min_original_price or 0)


def goods_stock(goods: Goods) -> int:
    """后台维护的库存：多规格取各规格之和，单规格取 goods.inventory。"""
    specs = GoodsSpecBase.objects.filter(goods_id=goods.id)
    return sum(s.inventory for s in specs) if specs.exists() else goods.inventory


def cart_qty_limit(goods: Goods) -> int:
    """购物车数量上限：库存与限购数量取小（限购 0 表示不限）。"""
    stock = goods_stock(goods)
    buy_max = goods.buy_max_number or 0
    return min(stock, buy_max) if buy_max else stock


def goods_type(goods_id: int) -> str:
    return goods_params_map(goods_id).get("type", "") or "goods"


def goods_unit(goods_id: int) -> str:
    return goods_params_map(goods_id).get("unit", "")


def product_by_key(key: str) -> Goods:
    goods = Goods.objects.filter(coding=key, is_delete_time=0).first()
    if goods is None:
        raise ApiError(404, "服务或商品不存在")
    return goods


def category_by_key(key: str) -> GoodsCategory:
    cat = GoodsCategory.objects.filter(key=key).first()
    if cat is None:
        raise ApiError(404, "分类不存在")
    return cat


def product_image(goods: Goods) -> str:
    # 迁移时已写入小程序本地资源路径（/assets/goods/goods-N.png），直接透传
    return goods.images or ""


def product_dict(goods: Goods, category_name: str = "", lang: str = "") -> dict:
    params = goods_params_map(goods.id)
    extra_flow = parse_json(params.get("flow", "")) if params.get("flow") else []
    extra_guarantees = parse_json(params.get("guarantees", "")) if params.get("guarantees") else []
    # 后台商品管理：品牌与 SEO 标题透出（小程序品牌标签 / 分享标题消费）
    brand = Brand.objects.filter(id=goods.brand_id, is_enable=1).first() if goods.brand_id else None
    # 分类 / 子类信息（经由 GoodsCategoryJoin）
    category_id = ""
    sub = ""
    cat_db_id = 0
    sub_db_id = 0
    join = GoodsCategoryJoin.objects.filter(goods_id=goods.id).order_by("id").first()
    if join:
        subcat = GoodsCategory.objects.filter(id=join.category_id).first()
        if subcat:
            if subcat.pid:
                parent = GoodsCategory.objects.filter(id=subcat.pid).first()
                cat_db_id = parent.id if parent else subcat.id
                sub_db_id = subcat.id
                category_id = parent.key if parent else ""
                category_name = category_name or (parent.name if parent else "")
                sub = subcat.name
            else:
                cat_db_id = subcat.id
                category_id = subcat.key
                category_name = category_name or subcat.name
    # 后台多语言维护：商品/分类名跟随会话语言，未翻译回退中文
    title = goods.title
    if lang and i18n_service.is_valid(lang):
        title = i18n_service.business(lang, "goods", goods.id, "title", goods.title)
        if cat_db_id:
            category_name = i18n_service.business(lang, "goods_category", cat_db_id, "name", category_name)
        if sub_db_id:
            sub = i18n_service.business(lang, "goods_category", sub_db_id, "name", sub)
    return {
        "id": goods.coding,
        "name": title,
        "type": params.get("type", "goods"),
        "price": goods_price(goods),
        "originalPrice": goods_original_price(goods),
        "sales": goods.sales_count,
        "inventory": goods_stock(goods),
        "brandName": brand.name if brand else "",
        "seoTitle": goods.seo_title,
        "tag": params.get("tag", ""),
        "image": product_image(goods),
        "unit": params.get("unit", "") or goods.inventory_unit,
        "duration": params.get("duration", ""),
        "categoryId": category_id,
        "category": category_name,
        "sub": sub,
        "short": goods.simple_desc,
        "detail": goods.content_web,
        "flow": extra_flow,
        "guarantees": extra_guarantees,
        "specs": split_list(params.get("specs", "")),
    }


def user_dict(user: User) -> dict:
    return {
        "id": user.id,
        "phone": user.mobile or "",
        "nickname": user.nickname or user.username,
        "isGuest": not user.mobile,
        "avatar": AVATAR,
    }


def order_item_dict(detail: OrderDetail) -> dict:
    goods = Goods.objects.filter(id=detail.goods_id).first()
    return {
        "productId": goods.coding if goods else str(detail.goods_id),
        "name": detail.title,
        "image": detail.images or "",
        "price": float(detail.price),
        "qty": detail.buy_number,
        "type": goods_type(detail.goods_id),
        "lineTotal": float(detail.total_price),
    }


def order_kind(order: Order) -> str:
    details = OrderDetail.objects.filter(order_id=order.id)
    types = {goods_type(d.goods_id) for d in details}
    return "service" if types == {"service"} else "goods"


def shopxo_status_to_contract(status: int, pay_status: int, order: Order) -> str:
    """ShopXO 整数状态 -> djangosite 契约字符串（含服务/商品分流与退款判定）。"""
    if pay_status == 2:
        return "refund"
    if status in (5, 6):
        return "cancelled"
    if status in (0, 1) and pay_status == 0:
        return "pending_pay"
    if status == 2 and pay_status == 1:
        return "pending_service" if order_kind(order) == "service" else "pending_send"
    if status == 3:
        return "pending_receive"
    if status == 4:
        return "completed" if order.user_is_comments else "pending_comment"
    return "pending_pay"


def order_dict(order: Order) -> dict:
    details = list(OrderDetail.objects.filter(order_id=order.id).order_by("id"))
    address = OrderAddress.objects.filter(order_id=order.id).order_by("-id").first()
    booking = Booking.objects.filter(order_id=order.id).order_by("-id").first()
    comment_row = GoodsComments.objects.filter(order_id=order.id).order_by("-id").first()
    date = ""
    time_slot = ""
    staff_name = ""
    staff_lat = 0.0
    staff_lng = 0.0
    staff_loc_time = ""
    if booking:
        date = booking.service_date
        slot = TimeSlot.objects.filter(id=booking.time_slot_id).first() if booking.time_slot_id else None
        time_slot = slot.label if slot else ""
        staff = Staff.objects.filter(id=booking.staff_id).first() if booking.staff_id else None
        staff_name = staff.name if staff else (booking.note or "")
        staff_lat = float(booking.staff_lat) if booking.staff_lat else 0.0
        staff_lng = float(booking.staff_lng) if booking.staff_lng else 0.0
        staff_loc_time = ts_str(booking.staff_loc_time) if booking.staff_loc_time else ""
    return {
        "bookingStatus": booking.status if booking else None,
        "bookingStatusText": booking_service.booking_status_text(booking.status) if booking else "",
        "id": order.id,
        "kind": order_kind(order),
        "status": shopxo_status_to_contract(order.status, order.pay_status, order),
        "total": float(order.total_price),
        "totalQty": order.buy_number_count,
        "address": address.address if address else "",
        "contactName": address.name if address else "",
        "contactPhone": address.tel if address else "",
        "remark": order.user_note or "",
        "date": date,
        "timeSlot": time_slot,
        "staffName": staff_name,
        "staffLat": staff_lat,
        "staffLng": staff_lng,
        "staffLocTime": staff_loc_time,
        "comment": comment_row.content if comment_row else "",
        "createdAt": ts_str(order.add_time),
        "updatedAt": ts_str(order.collect_time or order.pay_time or order.add_time),
        "items": [order_item_dict(d) for d in details],
        "expressName": _order_express_name(order),
        "expressNumber": _order_express_number(order),
        "paymentName": _order_payment_name(order),
        "aftersale": _order_aftersale_dict(order),
    }


def _order_express(order: Order):
    return OrderExpress.objects.filter(order_id=order.id).order_by("-id").first()


def _order_express_name(order: Order) -> str:
    row = _order_express(order)
    if not row:
        return ""
    exp = Express.objects.filter(id=row.express_id, is_enable=1).first()
    return exp.name if exp else ""


def _order_express_number(order: Order) -> str:
    row = _order_express(order)
    return row.express_number if row else ""


def _order_payment_name(order: Order) -> str:
    if not order.payment_id:
        return ""
    pay = Payment.objects.filter(id=order.payment_id).first()
    return pay.name if pay else ""


def _order_aftersale_dict(order: Order):
    """后台「售后管理」落地：透出最新售后工单的状态/退款方式/拒绝原因，供小程序订单页展示。"""
    row = OrderAftersale.objects.filter(order_id=order.id).order_by("-id").first()
    if row is None:
        return None
    return {
        "id": row.id,
        "statusText": aftersale_service.status_text(row.status),
        "typeText": aftersale_service.type_text(row.type),
        "refundmentText": aftersale_service.REFUNDMENT_TEXT.get(row.refundment, ""),
        "reason": row.reason,
        "refuseReason": row.refuse_reason,
        "createdAt": ts_str(row.apply_time),
    }


def cart_summary(user: User) -> dict:
    rows = list(Cart.objects.filter(user_id=user.id).order_by("id"))
    items = []
    total_price = 0.0
    checked_qty = 0
    total_qty = 0
    for row in rows:
        goods = Goods.objects.filter(id=row.goods_id).first()
        price = goods_price(goods) if goods else float(row.price)
        subtotal = round(price * row.stock, 2)
        items.append({
            "id": goods.coding if goods else str(row.goods_id),
            "qty": row.stock,
            "checked": bool(row.checked),
            "name": row.title,
            "image": product_image(goods) if goods else row.images,
            "price": price,
            "unit": goods_unit(row.goods_id),
            "type": goods_type(row.goods_id),
            "subtotal": subtotal,
        })
        if row.checked:
            total_price += subtotal
            checked_qty += row.stock
        total_qty += row.stock
    return {
        "items": items,
        "totalPrice": round(total_price, 2),
        "totalQty": total_qty,
        "checkedQty": checked_qty,
        "allChecked": bool(items) and all(i["checked"] for i in items),
        "count": total_qty,
    }


def check_qty(qty: int) -> int:
    if qty < 1 or qty > CART_MAX_QTY:
        raise ApiError(400, f"数量需在 1-{CART_MAX_QTY} 之间")
    return qty


def cart_add_or_update(user: User, goods: Goods, qty: int, checked: bool = True) -> None:
    # 对齐后台商品管理：库存上限与起购/限购数量以后台维护值为准
    buy_min = goods.buy_min_number or 1
    limit = cart_qty_limit(goods)
    if qty > 0:
        if qty < buy_min:
            raise ApiError(400, f"起购数量为 {buy_min}")
        if qty > limit:
            raise ApiError(400, f"库存不足，最多可买 {limit}")
    row = Cart.objects.filter(user_id=user.id, goods_id=goods.id, spec="").first()
    if row:
        row.stock = min(row.stock + qty, CART_MAX_QTY) if qty > 0 else qty
        row.checked = checked
        row.upd_time = now_ts()
        row.save()
    else:
        Cart.objects.create(
            user_id=user.id, goods_id=goods.id, title=goods.title, images=goods.images,
            original_price=goods_original_price(goods), price=goods_price(goods),
            stock=min(qty, CART_MAX_QTY), checked=1 if checked else 0, spec="",
            add_time=now_ts(), upd_time=now_ts(),
        )


# ---------------------------------------------------------------- 认证
@api_view
def auth_guest(request: HttpRequest):
    """建立游客会话：创建游客用户并写入 ShopXO 会话（Cookie 由会话中间件下发）。"""
    user = User.objects.create(
        username=f"guest_{now_ts()}",
        nickname="游客",
        mobile="",
        pwd="",
        salt="",
        add_time=now_ts(),
    )
    request.session["user_id"] = user.id
    return JsonResponse({"token": "", "user": user_dict(user)})


@api_view
def auth_login(request: HttpRequest):
    """手机号登录：把当前会话升级为实名用户，或按手机号查找/创建用户。"""
    body = body_json(request)
    phone = str(body.get("phone", "")).strip()
    nickname = str(body.get("nickname", "")).strip()
    if not PHONE_RE.match(phone):
        raise ApiError(400, "手机号格式不正确，应为 11 位且以 1 开头")

    user_id = request.session.get("user_id") or 0
    current = User.objects.filter(id=user_id).first() if user_id else None
    if current is not None:
        # 当前会话已登录：检查手机号是否被他人占用
        existing = User.objects.filter(mobile=phone).exclude(id=current.id).first()
        if existing is not None:
            raise ApiError(400, "该手机号已被其他账号使用")
        current.mobile = phone
        current.nickname = nickname or current.nickname
        current.upd_time = now_ts()
        current.save()
        request.session["user_id"] = current.id
        return JsonResponse({"token": "", "user": user_dict(current)})

    existing = User.objects.filter(mobile=phone).first()
    if existing is not None:
        existing.nickname = nickname or existing.nickname
        existing.upd_time = now_ts()
        existing.save()
        user = existing
    else:
        user = User.objects.create(
            username=f"user_{phone}", nickname=nickname or "微信用户", mobile=phone,
            pwd="", salt="", add_time=now_ts(),
        )
    request.session["user_id"] = user.id
    return JsonResponse({"token": "", "user": user_dict(user)})


@api_view
def auth_me(request: HttpRequest):
    return JsonResponse({"user": user_dict(current_user_or_401(request))})


@api_view
def auth_logout(request: HttpRequest):
    request.session["user_id"] = 0
    return JsonResponse({"ok": True})


# ---------------------------------------------------------------- 目录
@api_view
def catalog_categories(request: HttpRequest):
    # 后台分类管理：停用分类不下发；vice_name / 首页推荐位透出供小程序展示
    # 后台多语言维护：分类名跟随会话语言，未翻译回退中文
    lang = i18n_service.current(request)
    tops = GoodsCategory.objects.filter(pid=0, is_enable=1).order_by("sort", "id")
    subs_all = GoodsCategory.objects.filter(pid__gt=0, is_enable=1).order_by("sort", "id")
    name_map = i18n_service.business_map(lang, "goods_category", [c.id for c in tops] + [s.id for s in subs_all], "name")
    by_cat: dict[int, list[dict]] = {}
    for sub in subs_all:
        by_cat.setdefault(sub.pid, []).append({"id": sub.key, "name": name_map.get(sub.id, sub.name), "icon": sub.icon, "viceName": sub.vice_name})
    cats = [
        {
            "id": c.key,
            "name": name_map.get(c.id, c.name),
            "icon": c.icon,
            "desc": c.describe,
            "homeRecommended": c.is_home_recommended,
            "subs": by_cat.get(c.id, []),
        }
        for c in tops
    ]
    return JsonResponse({"categories": cats})


@api_view
def catalog_banners(request: HttpRequest):
    return JsonResponse({
        "banners": [
            {"id": b.id, "img": b.image, "title": b.title, "sub": b.sub, "action": b.action, "target": b.target}
            for b in Banner.objects.filter(is_enable=1).order_by("sort", "id")
        ]
    })


@api_view
def catalog_products(request: HttpRequest):
    sort = request.GET.get("sort", "default")
    ptype = request.GET.get("type")
    if sort not in SORT_KEYS:
        raise ApiError(400, f"sort 只支持 {'、'.join(sorted(SORT_KEYS))}")
    if ptype is not None and ptype not in PRODUCT_TYPES:
        raise ApiError(400, "type 只支持 service 或 goods")

    qs = Goods.objects.filter(is_delete_time=0, is_shelves=1)
    category = request.GET.get("category")
    sub = request.GET.get("sub")
    keyword = request.GET.get("keyword")
    ids_param = request.GET.get("ids")
    brand = request.GET.get("brand")

    if category:
        cat = category_by_key(category)
        cat_ids = [cat.id] + [s.id for s in GoodsCategory.objects.filter(pid=cat.id)]
        goods_ids = set(GoodsCategoryJoin.objects.filter(category_id__in=cat_ids).values_list("goods_id", flat=True))
        qs = qs.filter(id__in=goods_ids)
    if sub and category:
        cat = category_by_key(category)
        subcat = GoodsCategory.objects.filter(pid=cat.id, name=sub.strip()).first()
        if subcat:
            goods_ids = set(GoodsCategoryJoin.objects.filter(category_id=subcat.id).values_list("goods_id", flat=True))
            qs = qs.filter(id__in=goods_ids)
    if brand is not None:
        # 后台品牌管理：按品牌筛选在售商品（品牌专区页消费）
        if not brand.isdigit():
            raise ApiError(400, "brand 需为数字品牌 id")
        qs = qs.filter(brand_id=int(brand))
    if ptype:
        type_ids = set(GoodsParams.objects.filter(name="type", value=ptype).values_list("goods_id", flat=True))
        qs = qs.filter(id__in=type_ids)
    if keyword:
        kw = keyword.strip()
        qs = qs.filter(
            Q(title__icontains=kw)
            | Q(simple_desc__icontains=kw)
            | Q(content_web__icontains=kw)
        )
    order_map = {
        "default": ["-sort_level", "-sales_count", "min_price", "id"],
        "sales": ["-sales_count", "id"],
        "price_asc": ["min_price", "id"],
        "price_desc": ["-min_price", "id"],
    }
    qs = qs.order_by(*order_map[sort])

    rows = list(qs)
    if ids_param:
        wanted = [x.strip() for x in ids_param.split(",") if x.strip()]
        if not wanted:
            return JsonResponse({"total": 0, "list": [], "page": 1, "size": 20})
        rank = {pid: i for i, pid in enumerate(wanted)}
        rows = [r for r in rows if r.coding in rank]
        rows.sort(key=lambda r: rank.get(r.coding, len(rank)))

    page = max(1, int(request.GET.get("page", 1)))
    size = min(100, max(1, int(request.GET.get("size", 20))))
    total = len(rows)
    page_rows = rows[(page - 1) * size: (page - 1) * size + size]
    lang = i18n_service.current(request)
    return JsonResponse({
        "total": total,
        "list": [product_dict(r, lang=lang) for r in page_rows],
        "page": page,
        "size": size,
    })


@api_view
def catalog_product_detail(request: HttpRequest, product_id: str):
    goods = product_by_key(product_id)
    params = goods_params_map(goods.id)
    category_key = params.get("_cat", "")
    # 同类关联商品：取该商品所属分类下的其他商品
    join = GoodsCategoryJoin.objects.filter(goods_id=goods.id).order_by("id").first()
    related_qs = Goods.objects.filter(is_delete_time=0, is_shelves=1).exclude(id=goods.id)
    if join:
        subcat = GoodsCategory.objects.filter(id=join.category_id).first()
        if subcat and subcat.pid:
            parent = GoodsCategory.objects.filter(id=subcat.pid).first()
            if parent:
                cat_ids = [parent.id] + [s.id for s in GoodsCategory.objects.filter(pid=parent.id)]
                related_ids = set(GoodsCategoryJoin.objects.filter(category_id__in=cat_ids).values_list("goods_id", flat=True))
                related_qs = related_qs.filter(id__in=related_ids)
    related = related_qs.order_by("-sales_count", "id")[:6]
    lang = i18n_service.current(request)
    return JsonResponse({
        "product": product_dict(goods, lang=lang),
        "related": [product_dict(r, lang=lang) for r in related],
    })


@api_view
def catalog_service_points(request: HttpRequest):
    lat = request.GET.get("lat")
    lng = request.GET.get("lng")
    base_lat = float(lat) if lat else DEFAULT_LAT
    base_lng = float(lng) if lng else DEFAULT_LNG
    points = []
    for point in ServicePoint.objects.filter(is_enable=1).order_by("sort", "id"):
        km = haversine(base_lat, base_lng, float(point.latitude), float(point.longitude))
        item = {
            "id": point.key,
            "name": point.name,
            "address": point.address,
            "hours": point.hours,
            "phone": point.phone,
            "latitude": float(point.latitude),
            "longitude": float(point.longitude),
            "tags": split_list(point.tags),
            "distanceKm": round(km, 4),
            "distanceText": format_distance(km),
        }
        points.append((km, item))
    points.sort(key=lambda t: t[0])
    return JsonResponse({
        "servicePoints": [item for _, item in points],
        "location": {"latitude": base_lat, "longitude": base_lng},
    })


@api_view
def catalog_meta(request: HttpRequest):
    return JsonResponse({
        "timeSlots": [{"id": s.key, "label": s.label, "left": s.remaining} for s in TimeSlot.objects.filter(is_enable=1).order_by("sort", "id")],
        "staffList": [{"id": s.key, "name": s.name, "desc": s.description, "short": s.short} for s in Staff.objects.order_by("sort", "id")],
        "hotKeywords": [h.word for h in HotKeyword.objects.order_by("sort", "id")],
        "cartMaxQty": CART_MAX_QTY,
        "siteName": config_service.get("home_site_name", ""),
        "shopNotice": config_service.get("common_shop_notice", ""),
        "shopTel": config_service.get("common_shop_tel", ""),
        "aftersaleDays": config_service.get_int("common_aftersale_time", 0),
        "lang": i18n_service.current(request),
    })


# ---------------------------------------------------------------- 文章（后台「文章管理」落地）
def article_dict(article: Article) -> dict:
    return {
        "id": article.id,
        "title": article.title,
        "desc": article.describe,
        "cover": article.cover,
        "homeRecommended": article.is_home_recommended,
        "content": re.sub(r"<[^>]+>", "", article.content or "").strip(),
        "createdAt": ts_str(article.add_time),
    }


@api_view
def articles_view(request: HttpRequest, article_id: str = ""):
    article_id = article_id or request.GET.get("id", "")
    qs = Article.objects.filter(is_enable=1)
    if article_id:
        article = qs.filter(id=int(article_id) if article_id.isdigit() else 0).first()
        if article is None:
            raise ApiError(404, "文章不存在或已停用")
        return JsonResponse({"article": article_dict(article)})
    rows = qs.order_by("-is_home_recommended", "-add_time", "-id")[:50]
    return JsonResponse({"articles": [article_dict(a) for a in rows]})


# ---------------------------------------------------------------- 品牌 / 多语言（后台「品牌管理」「多语言维护」落地）
@api_view
def brands_view(request: HttpRequest):
    """后台「品牌管理」：仅透出启用品牌（按 sort 排序）及各品牌在售商品数。"""
    result = []
    for b in Brand.objects.filter(is_enable=1).order_by("sort", "id"):
        count = Goods.objects.filter(brand_id=b.id, is_delete_time=0, is_shelves=1).count()
        result.append({
            "id": b.id,
            "name": b.name,
            "logo": b.logo,
            "describe": b.describe,
            "websiteUrl": b.website_url,
            "seoTitle": b.seo_title,
            "productCount": count,
        })
    return JsonResponse({"brands": result})


@api_view
def languages_view(request: HttpRequest):
    """后台「多语言维护」：可用语言列表 + 当前会话语言。"""
    return JsonResponse({"languages": i18n_service.languages(), "current": i18n_service.current(request)})


@api_view
def lang_view(request: HttpRequest):
    """GET 返回当前语言；POST {"lang": ...} 切换会话语言（走现成的 i18n.set_lang）。"""
    if request.method == "POST":
        body = body_json(request)
        lang = str(body.get("lang", "")).strip()
        if not i18n_service.is_valid(lang):
            raise ApiError(400, "语言不受支持，可用：" + "、".join(item["code"] for item in i18n_service.languages()))
        i18n_service.set_lang(request, lang)
        return JsonResponse({"ok": True, "lang": lang, "langName": i18n_service.lang_name(lang)})
    current = i18n_service.current(request)
    return JsonResponse({"lang": current, "langName": i18n_service.lang_name(current)})


# ---------------------------------------------------------------- 自定义页面（后台「自定义页面」落地，小程序 webview 消费）
@api_view
def custom_views_list(request: HttpRequest):
    """后台「自定义页面」：列出启用页面，供小程序自定义页面中枢选择。"""
    rows = CustomView.objects.filter(is_enable=1).order_by("-id")
    return JsonResponse({"views": [{"id": v.id, "name": v.name, "seoTitle": v.seo_title} for v in rows]})


@api_view
def custom_view_page(request: HttpRequest, view_id: str):
    """把自定义页渲染成独立 HTML 文档（text/html）供小程序 webview 加载；停用/不存在 404。

    口径与后台 /page/<id>/ 一致：html 走白名单清洗，css/js 原样嵌入（管理端可信输入），
    另做 </style>、</script> 转义防块逃逸；每次渲染累加访问次数。
    """
    view = CustomView.objects.filter(id=int(view_id) if view_id.isdigit() else 0, is_enable=1).first()
    if view is None:
        raise ApiError(404, "页面不存在或已停用")
    html = richtext_service.clean(view.html_content)
    css = (view.css_content or "").replace("</style", "<\\/style")
    js = (view.js_content or "").replace("</script", "<\\/script")
    CustomView.objects.filter(id=view.id).update(access_count=view.access_count + 1)
    doc = (
        '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escape(view.seo_title or view.name)}</title>"
        f"<style>{css}</style></head><body>{html}<script>{js}</script></body></html>"
    )
    return HttpResponse(doc, content_type="text/html")


@api_view
def diy_image(request: HttpRequest):
    """把首页装修渲染成图片（image/png）：服务端无头浏览器对 DIY 块流截图，带缓存。

    小程序原生固定布局无法 1:1 渲染装修 HTML，故渲染为图片供展示；
    无生效装修页时 404。
    """
    png = design_service.render_home_image()
    if png is None:
        raise ApiError(404, "暂无生效的装修页面")
    return HttpResponse(png.read_bytes(), content_type="image/png")


# ---------------------------------------------------------------- 购物车
@api_view
def cart_get(request: HttpRequest):
    return JsonResponse(cart_summary(current_user_or_401(request)))


@api_view
def cart_items_post(request: HttpRequest):
    user = current_user_or_401(request)
    body = body_json(request)
    product_id = str(body.get("productId", ""))
    qty = check_qty(int(body.get("qty", 1)))
    goods = product_by_key(product_id)
    cart_add_or_update(user, goods, qty, checked=True)
    return JsonResponse(cart_summary(user))


@api_view
def cart_items_update(request: HttpRequest, product_id: str):
    user = current_user_or_401(request)
    goods = product_by_key(product_id)
    if request.method == "DELETE":
        Cart.objects.filter(user_id=user.id, goods_id=goods.id).delete()
        return JsonResponse(cart_summary(user))
    body = body_json(request)
    row = Cart.objects.filter(user_id=user.id, goods_id=goods.id).first()
    if row is None:
        raise ApiError(404, "购物车中没有该商品")
    qty = body.get("qty")
    checked = body.get("checked")
    if qty is None and checked is None:
        raise ApiError(400, "请提供 qty 或 checked")
    if qty is not None:
        qty = check_qty(int(qty))
        buy_min = goods.buy_min_number or 1
        if qty < buy_min:
            raise ApiError(400, f"起购数量为 {buy_min}")
        limit = cart_qty_limit(goods)
        if qty > limit:
            raise ApiError(400, f"库存不足，最多可买 {limit}")
        row.stock = qty
    if checked is not None:
        row.checked = 1 if checked else 0
    row.upd_time = now_ts()
    row.save()
    return JsonResponse(cart_summary(user))


@api_view
def cart_checked(request: HttpRequest):
    user = current_user_or_401(request)
    if request.method == "DELETE":
        Cart.objects.filter(user_id=user.id, checked=1).delete()
    else:
        body = body_json(request)
        checked = 1 if bool(body.get("checked")) else 0
        Cart.objects.filter(user_id=user.id).update(checked=checked, upd_time=now_ts())
    return JsonResponse(cart_summary(user))


# ---------------------------------------------------------------- 订单
def _create_cart_order(request: HttpRequest, user: User, body: dict):
    items = body.get("items") or []
    if not items:
        raise ApiError(400, "请选择要结算的商品")
    # 按商品 key 合并数量（同一商品多次出现时累加）
    merged: dict[str, tuple[Goods, int]] = {}
    for entry in items:
        goods = product_by_key(str(entry.get("productId", "")))
        qty = check_qty(int(entry.get("qty", 1)))
        if goods.coding in merged:
            g, q = merged[goods.coding]
            merged[goods.coding] = (g, q + qty)
        else:
            merged[goods.coding] = (goods, qty)
    goods_list = list(merged.values())

    total = round(sum(goods_price(g) * qty for g, qty in goods_list), 2)
    total_qty = sum(qty for _, qty in goods_list)
    order_no = order_service.order_no_create()
    with transaction.atomic():
        order = Order.objects.create(
            order_no=order_no, user_id=user.id, status=1, pay_status=0,
            price=total, total_price=total, pay_price=0, refund_price=0,
            buy_number_count=total_qty, user_note=str(body.get("remark", "")).strip(),
            client_type="weixin", add_time=now_ts(),
        )
        for goods, qty in goods_list:
            price = goods_price(goods)
            OrderDetail.objects.create(
                order_id=order.id, goods_id=goods.id, title=goods.title,
                images=goods.images, original_price=goods_original_price(goods),
                price=price, buy_number=qty, total_price=round(price * qty, 2),
                spec="", inventory_unit=goods.inventory_unit,
            )
        OrderAddress.objects.create(
            order_id=order.id, user_id=user.id,
            name=str(body.get("contactName", "")).strip(),
            tel=str(body.get("contactPhone", "")).strip(),
            address=str(body.get("address", "")).strip(),
        )
        Cart.objects.filter(user_id=user.id, goods_id__in=[g.id for g, _ in goods_list]).delete()
    return {"order": order_dict(order)}


def _create_booking_order(request: HttpRequest, user: User, body: dict):
    goods = product_by_key(str(body.get("productId", "")))
    if goods_type(goods.id) != "service":
        raise ApiError(400, "该商品不是服务，无法预约")
    service_date = str(body.get("serviceDate", "")).strip()
    if not DATE_RE.match(service_date):
        raise ApiError(400, "请选择服务日期，格式为 YYYY-MM-DD")
    if datetime.strptime(service_date, "%Y-%m-%d").date() < datetime.now().date():
        raise ApiError(400, "服务日期不能早于今天")
    slot = TimeSlot.objects.filter(key=str(body.get("timeSlotId", ""))).first()
    if slot is None:
        raise ApiError(404, "时段不存在")
    if slot.remaining <= 0:
        raise ApiError(400, "该时段已约满")
    staff = Staff.objects.filter(key=str(body.get("staffId", "any"))).first()
    if staff is None:
        raise ApiError(404, "服务人员不存在")
    address = str(body.get("address", "")).strip()
    contact_name = str(body.get("contactName", "")).strip()
    contact_phone = str(body.get("contactPhone", "")).strip()
    if not address:
        raise ApiError(400, "请填写服务地址")
    if not contact_name:
        raise ApiError(400, "请填写联系人")
    if not PHONE_RE.match(contact_phone):
        raise ApiError(400, "联系人手机号格式不正确")

    price = goods_price(goods)
    order_no = order_service.order_no_create()
    with transaction.atomic():
        slot.remaining -= 1
        slot.upd_time = now_ts()
        slot.save()
        order = Order.objects.create(
            order_no=order_no, user_id=user.id, status=1, pay_status=0,
            price=price, total_price=round(price, 2), pay_price=0, refund_price=0,
            buy_number_count=1, user_note=str(body.get("remark", "")).strip(),
            client_type="weixin", add_time=now_ts(),
        )
        OrderDetail.objects.create(
            order_id=order.id, goods_id=goods.id, title=goods.title,
            images=goods.images, original_price=goods_original_price(goods),
            price=price, buy_number=1, total_price=round(price, 2),
            spec="", inventory_unit=goods.inventory_unit,
        )
        OrderAddress.objects.create(
            order_id=order.id, user_id=user.id, name=contact_name,
            tel=contact_phone, address=address,
        )
        Booking.objects.create(
            order_id=order.id, user_id=user.id, service_date=service_date,
            time_slot_id=slot.id, staff_id=staff.id, note=staff.name, status=1, add_time=now_ts(),
        )
    return {"order": order_dict(order)}


@api_view
def orders_view(request: HttpRequest):
    user = current_user_or_401(request)
    if request.method == "POST":
        body = body_json(request)
        mode = body.get("mode", "cart")
        if mode == "cart":
            return JsonResponse(_create_cart_order(request, user, body))
        if mode == "booking":
            return JsonResponse(_create_booking_order(request, user, body))
        raise ApiError(400, "mode 只支持 cart 或 booking")
    # 列表
    status = request.GET.get("status", "all")
    page = max(1, int(request.GET.get("page", 1)))
    size = min(100, max(1, int(request.GET.get("size", 20))))
    qs = Order.objects.filter(user_id=user.id, user_is_delete_time=0)
    if status != "all":
        if status == "pending_pay":
            qs = qs.filter(Q(status__in=[0, 1]) & Q(pay_status=0))
        elif status == "pending_send":
            qs = qs.filter(status=2, pay_status=1)
        elif status == "pending_receive":
            qs = qs.filter(status=3, pay_status=1)
        elif status == "pending_comment":
            qs = qs.filter(status=4, pay_status=1, user_is_comments=0)
        elif status == "completed":
            qs = qs.filter(status=4, pay_status=1) | qs.filter(status=4, pay_status=1, user_is_comments__gt=0)
        elif status == "refund":
            qs = qs.filter(pay_status=2)
        elif status == "cancelled":
            qs = qs.filter(status__in=[5, 6])
        elif status in ("pending_service",):
            qs = qs.filter(status=2, pay_status=1)
        else:
            raise ApiError(400, f"status 取值无效，可用：all、{'、'.join(ORDER_STATUSES)}")
    qs = qs.order_by("-add_time", "-id")
    total = qs.count()
    rows = qs[(page - 1) * size: (page - 1) * size + size]
    for o in rows:
        _auto_close_unpaid(o)
    return JsonResponse({"total": total, "list": [order_dict(o) for o in rows], "page": page, "size": size})


def _auto_close_unpaid(order: Order) -> None:
    """站点设置 common_order_auto_close_time 落地：未支付超时订单自动关闭（0 不启用）。"""
    minutes = config_service.get_int("common_order_auto_close_time", 0)
    if minutes > 0 and order.status in (0, 1) and order.pay_status == 0:
        if now_ts() - order.add_time > minutes * 60:
            order.status = 5
            order.cancel_time = now_ts()
            order.save()


def _restore_slot(order: Order) -> None:
    """服务订单取消/退款时回补时段名额（与 djangosite 一致）。"""
    booking = Booking.objects.filter(order_id=order.id).order_by("-id").first()
    if booking and booking.time_slot_id:
        slot = TimeSlot.objects.filter(id=booking.time_slot_id).first()
        if slot:
            slot.remaining += 1
            slot.upd_time = now_ts()
            slot.save()


@api_view
def order_detail(request: HttpRequest, order_id: str):
    user = current_user_or_401(request)
    order = Order.objects.filter(id=int(order_id) if order_id.isdigit() else 0, user_id=user.id, user_is_delete_time=0).first()
    if order is None:
        raise ApiError(404, "订单不存在")
    _auto_close_unpaid(order)
    return JsonResponse({"order": order_dict(order)})


@api_view
def payments_view(request: HttpRequest):
    """后台「支付管理」落地：只透出 is_enable=1 的支付渠道。"""
    rows = Payment.objects.filter(is_enable=1).order_by("sort", "id")
    return JsonResponse({"payments": [
        {"id": p.id, "name": p.name, "payment": p.payment, "logo": p.logo, "desc": p.desc}
        for p in rows
    ]})


@api_view
def order_action(request: HttpRequest, order_id: str, action: str):
    user = current_user_or_401(request)
    order = Order.objects.filter(id=int(order_id) if order_id.isdigit() else 0, user_id=user.id, user_is_delete_time=0).first()
    if order is None:
        raise ApiError(404, "订单不存在")
    _auto_close_unpaid(order)

    # 售后申请时限（站点设置 common_aftersale_time，0 不限）落地
    if action == "refund":
        days = config_service.get_int("common_aftersale_time", 0)
        if days > 0 and order.pay_time and now_ts() - order.pay_time > days * 86400:
            raise ApiError(400, f"已超出售后申请时限（支付后 {days} 天内）")

    # 再来一次：把订单商品重新加回购物车（不参与状态机）
    if action == "reorder":
        for detail in OrderDetail.objects.filter(order_id=order.id):
            goods = Goods.objects.filter(id=detail.goods_id).first()
            if goods and goods.is_delete_time == 0:
                cart_add_or_update(user, goods, min(detail.buy_number, CART_MAX_QTY), checked=True)
        return JsonResponse({"cart": cart_summary(user)})

    current_status = shopxo_status_to_contract(order.status, order.pay_status, order)
    allowed_from, _target = ORDER_TRANSITIONS.get(action, (None, None))
    if allowed_from is None:
        raise ApiError(404, f"未知订单操作 {action}")
    sources = set(allowed_from)
    if action == "refund":
        sources |= set(REFUND_EXTRA_SOURCES)
    if current_status not in sources:
        raise ApiError(409, f"订单当前状态为「{current_status}」，不支持该操作")

    with transaction.atomic():
        if action == "pay":
            # 演示支付：标记已支付，状态推进到待发货/待服务（与 djangosite 行为一致）。
            # 支付渠道来自后台「支付管理」：只允许已启用的渠道，停用即不可支付。
            body = body_json(request)
            code = (body.get("payment") or "").strip()
            if code:
                pay = Payment.objects.filter(payment=code, is_enable=1).first()
                if pay is None:
                    raise ApiError(400, f"支付渠道不可用：{code}（后台支付管理已停用该渠道）")
            else:
                pay = Payment.objects.filter(is_enable=1).order_by("sort", "id").first()
                if pay is None:
                    raise ApiError(400, "暂无启用的支付渠道，请在后台支付管理启用")
            order.payment_id = pay.id
            order.pay_status = 1
            order.pay_time = now_ts()
            order.status = 2
            order.save()
        elif action == "cancel":
            _restore_slot(order)
            order.status = 5
            order.cancel_time = now_ts()
            order.save()
        elif action == "ship":
            order.status = 3
            order.delivery_time = now_ts()
            order.save()
        elif action == "receive":
            order.status = 4
            order.collect_time = now_ts()
            order.save()
            booking_service.booking_confirm_hook(order.id)
        elif action == "finish":
            # 服务订单完成：待服务(2) -> 待评价(4)
            order.status = 4
            order.collect_time = now_ts()
            order.save()
            booking_service.booking_confirm_hook(order.id)
        elif action == "refund":
            _restore_slot(order)
            order.pay_status = 2
            order.refund_price = order.total_price
            order.save()
        elif action == "comment":
            body = body_json(request)
            content = str(body.get("content", "")).strip()
            if not content or len(content) > 200:
                raise ApiError(400, "评价内容需在 1-200 字之间")
            detail = OrderDetail.objects.filter(order_id=order.id).order_by("id").first()
            if detail:
                GoodsComments.objects.create(
                    user_id=user.id, order_id=order.id, goods_id=detail.goods_id,
                    business_type="order", content=content, rating=5,
                    is_show=1, is_anonymous=0, add_time=now_ts(),
                )
            order.user_is_comments = now_ts()
            order.comments_time = now_ts()
            order.save()

    if action == "pay":
        return JsonResponse({"order": order_dict(order), "status": shopxo_status_to_contract(order.status, order.pay_status, order)})
    return JsonResponse({"status": shopxo_status_to_contract(order.status, order.pay_status, order)})


# ---------------------------------------------------------------- 用户数据
@api_view
def user_profile(request: HttpRequest):
    return JsonResponse({"user": user_dict(current_user_or_401(request))})


@api_view
def user_favorites(request: HttpRequest):
    user = current_user_or_401(request)
    if request.method == "POST":
        body = body_json(request)
        goods = product_by_key(str(body.get("productId", "")))
        existing = GoodsFavor.objects.filter(user_id=user.id, goods_id=goods.id).first()
        if existing:
            existing.delete()
            return JsonResponse({"isFavorite": False})
        GoodsFavor.objects.create(user_id=user.id, goods_id=goods.id, add_time=now_ts())
        return JsonResponse({"isFavorite": True})
    rows = GoodsFavor.objects.filter(user_id=user.id).order_by("-id")
    goods_ids = [r.goods_id for r in rows]
    goods_map = {g.id: g for g in Goods.objects.filter(id__in=goods_ids)}
    lang = i18n_service.current(request)
    return JsonResponse({"products": [product_dict(goods_map[gid], lang=lang) for gid in goods_ids if gid in goods_map]})


@api_view
def user_history(request: HttpRequest):
    user = current_user_or_401(request)
    if request.method == "POST":
        body = body_json(request)
        goods = product_by_key(str(body.get("productId", "")))
        browse = GoodsBrowse.objects.filter(user_id=user.id, goods_id=goods.id).first()
        if browse:
            browse.access_count += 1
            browse.upd_time = now_ts()
            browse.save()
        else:
            GoodsBrowse.objects.create(user_id=user.id, goods_id=goods.id, access_count=1, add_time=now_ts(), upd_time=now_ts())
        keep = [r.id for r in GoodsBrowse.objects.filter(user_id=user.id).order_by("-upd_time", "-id")[:HISTORY_LIMIT]]
        GoodsBrowse.objects.filter(user_id=user.id).exclude(id__in=keep).delete()
        count = GoodsBrowse.objects.filter(user_id=user.id).count()
        return JsonResponse({"count": count})
    rows = GoodsBrowse.objects.filter(user_id=user.id).order_by("-upd_time", "-id")[:HISTORY_LIMIT]
    goods_ids = [r.goods_id for r in rows]
    goods_map = {g.id: g for g in Goods.objects.filter(id__in=goods_ids)}
    lang = i18n_service.current(request)
    return JsonResponse({"products": [product_dict(goods_map[gid], lang=lang) for gid in goods_ids if gid in goods_map]})


@api_view
def user_search_history(request: HttpRequest):
    user = current_user_or_401(request)
    if request.method == "DELETE":
        SearchHistory.objects.filter(user_id=user.id).delete()
        return JsonResponse({"keywords": []})
    if request.method == "POST":
        body = body_json(request)
        keyword = str(body.get("keyword", "")).strip()
        if not keyword or len(keyword) > 20:
            raise ApiError(400, "搜索词需在 1-20 字之间")
        row = SearchHistory.objects.filter(user_id=user.id, keywords=keyword).first()
        if row:
            row.add_time = now_ts()
            row.save()
        else:
            SearchHistory.objects.create(user_id=user.id, keywords=keyword, add_time=now_ts())
        keep = [r.id for r in SearchHistory.objects.filter(user_id=user.id).order_by("-add_time", "-id")[:SEARCH_HISTORY_LIMIT]]
        SearchHistory.objects.filter(user_id=user.id).exclude(id__in=keep).delete()
    rows = SearchHistory.objects.filter(user_id=user.id).order_by("-add_time", "-id")[:SEARCH_HISTORY_LIMIT]
    return JsonResponse({"keywords": [r.keywords for r in rows]})


@api_view
def user_address(request: HttpRequest):
    user = current_user_or_401(request)
    if request.method == "PUT":
        body = body_json(request)
        phone = str(body.get("phone", "")).strip()
        if phone and not PHONE_RE.match(phone):
            raise ApiError(400, "手机号格式不正确")
        address = str(body.get("address", "")).strip()
        if not address:
            raise ApiError(400, "请填写服务地址")
        addr = UserAddress.objects.filter(user_id=user.id).order_by("-id").first()
        if addr is None:
            addr = UserAddress.objects.create(
                user_id=user.id, alias="服务地址", name=str(body.get("name", "")).strip(),
                tel=phone, address=address, is_default=1, add_time=now_ts(),
            )
        else:
            addr.name = str(body.get("name", "")).strip()
            addr.tel = phone
            addr.address = address
            addr.save()
    else:
        addr = UserAddress.objects.filter(user_id=user.id).order_by("-id").first()
        if addr is None:
            addr = UserAddress.objects.create(
                user_id=user.id, alias="服务地址", name=user.nickname or "",
                tel=user.mobile or "", address=DEFAULT_ADDRESS, is_default=1, add_time=now_ts(),
            )
    return JsonResponse({"address": {"name": addr.name, "phone": addr.tel, "address": addr.address}})


# ---------------------------------------------------------------- 反馈
@api_view
def feedback_view(request: HttpRequest):
    user = current_user_or_401(request)
    if request.method == "POST":
        body = body_json(request)
        content = str(body.get("content", "")).strip()
        if not content or len(content) > MAX_CONTENT:
            raise ApiError(400, f"反馈内容需在 1-{MAX_CONTENT} 字之间")
        fb = Feedback.objects.create(
            user_id=user.id, type=str(body.get("type", "")).strip(),
            content=content, contact=str(body.get("contact", "")).strip(), add_time=now_ts(),
        )
        return JsonResponse({"id": fb.id})
    rows = Feedback.objects.filter(user_id=user.id).order_by("-id")[:50]
    return JsonResponse({
        "list": [
            {"id": r.id, "type": r.type, "content": r.content, "contact": r.contact, "createdAt": ts_str(r.add_time)}
            for r in rows
        ]
    })