"""ShopXO Django 版路由表。

对应原系统三个入口：
    index.php  -> 前台商城（/）
    admin.php  -> 后台管理（/admin/）
    api.php    -> 数据接口（/api/）
"""
from django.urls import path, re_path

from apps.adminpanel import views as admin_views
from apps.api import views as api_views
from apps.care import api as care_api
from apps.care import staff_api
from apps.cart import views as cart_views
from apps.core import views as core_views
from apps.design import views as design_views
from apps.goods import views as goods_views
from apps.order import views as order_views
from apps.plugins import views as plugin_views
from apps.user import views as user_views

urlpatterns = [
    # ---------------------------------------------------------------- 前台
    path("", core_views.home, name="home"),
    path("lang/<str:code>/", core_views.set_lang, name="set_lang"),
    path("category/", goods_views.category, name="category"),
    path("category/<int:category_id>/", goods_views.category, name="category_detail"),
    path("search/", goods_views.search, name="search"),
    path("goods/<int:goods_id>/", goods_views.detail, name="goods_detail"),
    path("goods/<int:goods_id>/comments/", goods_views.comments, name="goods_comments"),
    path("brand/", goods_views.brand_list, name="brand_list"),
    path("brand/<int:brand_id>/", goods_views.brand_list, name="brand_detail"),
    path("article/", core_views.article_list, name="article_list"),
    path("article/<int:article_id>/", core_views.article_detail, name="article_detail"),

    # DIY 装修预览 / 自定义页面
    path("diy/preview/<int:diy_id>/", design_views.diy_preview, name="diy_preview"),
    path("page/<int:view_id>/", design_views.custom_page, name="custom_page"),

    # 购物车
    path("cart/", cart_views.index, name="cart"),
    path("cart/add/", cart_views.add, name="cart_add"),
    path("cart/stock/", cart_views.update_stock, name="cart_stock"),
    path("cart/delete/", cart_views.delete, name="cart_delete"),
    path("cart/total/", cart_views.total, name="cart_total"),

    # 下单
    path("buy/confirm/", order_views.buy_confirm, name="buy_confirm"),
    path("order/create/", order_views.order_create, name="order_create"),
    path("order/pay/", order_views.order_pay, name="order_pay"),
    path("order/pay/<str:order_ids>/", order_views.order_pay, name="order_pay_ids"),
    path("order/pay/result/", order_views.order_pay_result, name="order_pay_result"),

    # 支付网关（模拟渠道 + 真实渠道 + 异步回调）
    path("pay/gateway/<str:log_no>/", order_views.pay_gateway, name="pay_gateway"),
    path("pay/wechat/<str:log_no>/", order_views.pay_wechat, name="pay_wechat"),
    path("pay/qrcode/<str:log_no>/", order_views.pay_qrcode, name="pay_qrcode"),
    path("pay/notify/<str:payment>/", order_views.pay_notify, name="pay_notify"),

    path("region/children/", user_views.region_children, name="region_children"),

    # 用户中心
    path("user/login/", user_views.login_view, name="user_login"),
    path("user/code/send/", user_views.code_send, name="user_code_send"),
    path("user/register/", user_views.register_view, name="user_register"),
    path("user/logout/", user_views.logout_view, name="user_logout"),
    path("user/", user_views.center, name="user_center"),
    path("user/profile/", user_views.profile, name="user_profile"),
    path("user/password/", user_views.password, name="user_password"),
    path("user/orders/", user_views.orders, name="user_orders"),
    path("user/order/<int:order_id>/", user_views.order_detail, name="user_order_detail"),
    path("user/order/cancel/", user_views.order_cancel, name="user_order_cancel"),
    path("user/order/collect/", user_views.order_collect, name="user_order_collect"),
    path("user/order/delete/", user_views.order_delete, name="user_order_delete"),
    path("user/address/", user_views.address_index, name="user_address"),
    path("user/address/save/", user_views.address_save, name="user_address_save"),
    path("user/address/delete/", user_views.address_delete, name="user_address_delete"),
    path("user/favor/", user_views.favor, name="user_favor"),
    path("user/favor/toggle/", user_views.favor_toggle, name="user_favor_toggle"),
    path("user/message/", user_views.message_list, name="user_message"),

    # 售后 / 退款
    path("user/aftersale/", order_views.aftersale_list, name="user_aftersale"),
    path("user/aftersale/apply/", order_views.aftersale_apply, name="user_aftersale_apply"),
    path("user/aftersale/cancel/", order_views.aftersale_cancel, name="user_aftersale_cancel"),
    path("user/aftersale/delivery/", order_views.aftersale_delivery, name="user_aftersale_delivery"),
    path("user/aftersale/<int:aftersale_id>/", order_views.aftersale_detail, name="user_aftersale_detail"),

    # ---------------------------------------------------------------- 后台
    path("admin/login/", admin_views.login_view, name="admin_login"),
    path("admin/logout/", admin_views.logout_view, name="admin_logout"),
    path("admin/password/", admin_views.password_view, name="admin_password"),
    path("admin/", admin_views.dashboard, name="admin_dashboard"),
    path("admin/goods/", admin_views.goods_list, name="admin_goods"),
    path("admin/goods/form/", admin_views.goods_form, name="admin_goods_add"),
    path("admin/goods/form/<int:goods_id>/", admin_views.goods_form, name="admin_goods_edit"),
    path("admin/goods/delete/", admin_views.goods_delete, name="admin_goods_delete"),
    path("admin/goods/status/", admin_views.goods_status, name="admin_goods_status"),
    path("admin/category/", admin_views.category_list, name="admin_category"),
    path("admin/category/form/", admin_views.category_form, name="admin_category_add"),
    path("admin/category/form/<int:category_id>/", admin_views.category_form, name="admin_category_edit"),
    path("admin/category/delete/", admin_views.category_delete, name="admin_category_delete"),
    path("admin/brand/", admin_views.brand_list, name="admin_brand"),
    path("admin/brand/form/", admin_views.brand_form, name="admin_brand_add"),
    path("admin/brand/form/<int:brand_id>/", admin_views.brand_form, name="admin_brand_edit"),
    path("admin/brand/delete/", admin_views.brand_delete, name="admin_brand_delete"),
    path("admin/order/", admin_views.order_list, name="admin_order"),
    path("admin/order/<int:order_id>/", admin_views.order_detail, name="admin_order_detail"),
    path("admin/order/operate/", admin_views.order_operate, name="admin_order_operate"),
    path("admin/aftersale/", admin_views.aftersale_list, name="admin_aftersale"),
    path("admin/aftersale/operate/", admin_views.aftersale_operate, name="admin_aftersale_operate"),
    path("admin/aftersale/<int:aftersale_id>/", admin_views.aftersale_detail, name="admin_aftersale_detail"),
    path("admin/user/", admin_views.user_list, name="admin_user"),
    path("admin/user/status/", admin_views.user_status, name="admin_user_status"),
    path("admin/payment/", admin_views.payment_list, name="admin_payment"),
    path("admin/payment/status/", admin_views.payment_status, name="admin_payment_status"),
    path("admin/article/", admin_views.article_list, name="admin_article"),
    path("admin/setting/", admin_views.setting, name="admin_setting"),

    # 插件市场
    path("admin/plugin/", plugin_views.plugin_list, name="admin_plugin"),
    path("admin/plugin/operate/", plugin_views.plugin_operate, name="admin_plugin_operate"),
    path("admin/plugin/sync/", plugin_views.plugin_sync, name="admin_plugin_sync"),
    path("admin/plugin/config/<str:code>/", plugin_views.plugin_config, name="admin_plugin_config"),

    # 多语言维护
    path("admin/i18n/", admin_views.i18n_list, name="admin_i18n"),
    path("admin/i18n/save/", admin_views.i18n_save, name="admin_i18n_save"),
    path("admin/i18n/delete/", admin_views.i18n_delete, name="admin_i18n_delete"),
    path("admin/i18n/default/", admin_views.i18n_default, name="admin_i18n_default"),
    path("admin/i18n/seed/", admin_views.i18n_seed, name="admin_i18n_seed"),

    # DIY 装修 / 主题素材 / 自定义页面 / 布局
    path("admin/diy/", design_views.diy_list, name="admin_diy"),
    path("admin/diy/create/", design_views.diy_create, name="admin_diy_create"),
    path("admin/diy/edit/<int:diy_id>/", design_views.diy_edit, name="admin_diy_edit"),
    path("admin/diy/delete/", design_views.diy_delete, name="admin_diy_delete"),
    path("admin/diy/layout/", design_views.diy_layout, name="admin_diy_layout"),
    path("admin/layout/", design_views.layout_list, name="admin_layout"),
    path("admin/theme/", design_views.theme_list, name="admin_theme"),
    path("admin/theme/delete/", design_views.theme_delete, name="admin_theme_delete"),

    # 养老业务域：服务点 / 预约时段 / 服务人员
    path("admin/service-point/", admin_views.servicepoint_list, name="admin_servicepoint"),
    path("admin/service-point/form/", admin_views.servicepoint_form, name="admin_servicepoint_add"),
    path("admin/service-point/form/<int:sp_id>/", admin_views.servicepoint_form, name="admin_servicepoint_edit"),
    path("admin/service-point/delete/", admin_views.servicepoint_delete, name="admin_servicepoint_delete"),
    path("admin/service-point/status/", admin_views.servicepoint_status, name="admin_servicepoint_status"),
    path("admin/time-slot/", admin_views.timeslot_list, name="admin_timeslot"),
    path("admin/time-slot/form/", admin_views.timeslot_form, name="admin_timeslot_add"),
    path("admin/time-slot/form/<int:ts_id>/", admin_views.timeslot_form, name="admin_timeslot_edit"),
    path("admin/time-slot/delete/", admin_views.timeslot_delete, name="admin_timeslot_delete"),
    path("admin/time-slot/status/", admin_views.timeslot_status, name="admin_timeslot_status"),
    path("admin/staff/", admin_views.staff_list, name="admin_staff"),
    path("admin/staff/form/", admin_views.staff_form, name="admin_staff_add"),
    path("admin/staff/form/<int:staff_id>/", admin_views.staff_form, name="admin_staff_edit"),
    path("admin/staff/delete/", admin_views.staff_delete, name="admin_staff_delete"),
    path("admin/staff/token-reset/", admin_views.staff_token_reset, name="admin_staff_token_reset"),
    path("admin/booking/", admin_views.booking_list, name="admin_booking"),
    path("admin/booking/assign/", admin_views.booking_assign, name="admin_booking_assign"),
    path("admin/notify/", admin_views.notify_logs, name="admin_notify_logs"),
    path("admin/custom/", design_views.custom_list, name="admin_custom"),
    path("admin/custom/delete/", design_views.custom_delete, name="admin_custom_delete"),

    # ---------------------------------------------------------------- 接口
    path("api/csrf/", api_views.csrf_token, name="api_csrf"),
    path("api/goods/list/", api_views.goods_list, name="api_goods_list"),
    path("api/goods/detail/", api_views.goods_detail, name="api_goods_detail"),
    path("api/goods/category/", api_views.goods_category, name="api_goods_category"),
    path("api/goods/search/", api_views.goods_list, name="api_goods_search"),
    path("api/cart/index/", api_views.cart_index, name="api_cart_index"),
    path("api/cart/save/", api_views.cart_save, name="api_cart_save"),
    path("api/cart/stock/", api_views.cart_stock, name="api_cart_stock"),
    path("api/cart/delete/", api_views.cart_delete, name="api_cart_delete"),
    path("api/buy/confirm/", api_views.buy_confirm, name="api_buy_confirm"),
    path("api/order/create/", api_views.order_create, name="api_order_create"),
    path("api/order/list/", api_views.order_list, name="api_order_list"),
    path("api/order/detail/", api_views.order_detail, name="api_order_detail"),
    path("api/order/cancel/", api_views.order_cancel, name="api_order_cancel"),
    path("api/order/collect/", api_views.order_collect, name="api_order_collect"),
    path("api/pay/index/", api_views.pay_index, name="api_pay_index"),
    path("api/pay/notify/<str:payment>/", api_views.pay_notify, name="api_pay_notify"),
    path("api/user/login/", api_views.user_login, name="api_user_login"),
    path("api/user/login/code/", api_views.user_login_code, name="api_user_login_code"),
    path("api/user/code/send/", api_views.user_code_send, name="api_user_code_send"),
    path("api/user/register/", api_views.user_register, name="api_user_register"),
    path("api/user/logout/", api_views.user_logout, name="api_user_logout"),
    path("api/user/info/", api_views.user_info, name="api_user_info"),
    path("api/user/address/", api_views.user_address, name="api_user_address"),
    path("api/user/address/save/", api_views.user_address_save, name="api_user_address_save"),
    path("api/user/address/delete/", api_views.user_address_delete, name="api_user_address_delete"),
    path("api/index/", api_views.index, name="api_index"),

    # ---------------------------------------------------------------- 养老小程序适配接口（care 业务域，契约对齐 djangosite/xsapi）
    path("api/care/auth/guest", care_api.auth_guest, name="care_auth_guest"),
    path("api/care/auth/login", care_api.auth_login, name="care_auth_login"),
    path("api/care/auth/me", care_api.auth_me, name="care_auth_me"),
    path("api/care/auth/logout", care_api.auth_logout, name="care_auth_logout"),
    path("api/care/catalog/categories", care_api.catalog_categories, name="care_catalog_categories"),
    path("api/care/catalog/banners", care_api.catalog_banners, name="care_catalog_banners"),
    path("api/care/catalog/products", care_api.catalog_products, name="care_catalog_products"),
    path("api/care/catalog/products/<str:product_id>", care_api.catalog_product_detail, name="care_catalog_product_detail"),
    path("api/care/catalog/service-points", care_api.catalog_service_points, name="care_catalog_service_points"),
    path("api/care/catalog/meta", care_api.catalog_meta, name="care_catalog_meta"),
    path("api/care/cart", care_api.cart_get, name="care_cart_get"),
    path("api/care/cart/items", care_api.cart_items_post, name="care_cart_items_post"),
    path("api/care/cart/items/<str:product_id>", care_api.cart_items_update, name="care_cart_items_update"),
    path("api/care/cart/checked", care_api.cart_checked, name="care_cart_checked"),
    path("api/care/payments", care_api.payments_view, name="care_payments"),
    path("api/care/articles", care_api.articles_view, name="care_articles"),
    path("api/care/articles/<str:article_id>", care_api.articles_view, name="care_articles_detail"),
    path("api/care/brands", care_api.brands_view, name="care_brands"),
    path("api/care/languages", care_api.languages_view, name="care_languages"),
    path("api/care/lang", care_api.lang_view, name="care_lang"),
    path("api/care/custom", care_api.custom_views_list, name="care_custom_list"),
    path("api/care/custom/<str:view_id>", care_api.custom_view_page, name="care_custom_page"),
    path("api/care/diy/image", care_api.diy_image, name="care_diy_image"),
    path("api/care/orders", care_api.orders_view, name="care_orders"),
    path("api/care/orders/<str:order_id>", care_api.order_detail, name="care_order_detail"),
    path("api/care/orders/<str:order_id>/<str:action>", care_api.order_action, name="care_order_action"),
    path("api/care/user/profile", care_api.user_profile, name="care_user_profile"),
    path("api/care/user/favorites", care_api.user_favorites, name="care_user_favorites"),
    path("api/care/user/history", care_api.user_history, name="care_user_history"),
    path("api/care/user/search-history", care_api.user_search_history, name="care_user_search_history"),
    path("api/care/user/address", care_api.user_address, name="care_user_address"),
    path("api/care/feedback", care_api.feedback_view, name="care_feedback"),
    # 服务人员端履约 API（批次9，载体中立：独立 app/小程序/H5 均可消费）
    path("api/staff/login", staff_api.staff_login, name="staff_login"),
    path("api/staff/bookings", staff_api.staff_bookings, name="staff_bookings"),
    path("api/staff/booking/<int:booking_id>/checkin", staff_api.staff_booking_checkin, name="staff_booking_checkin"),
    path("api/staff/booking/<int:booking_id>/complete", staff_api.staff_booking_complete, name="staff_booking_complete"),
    path("api/staff/booking/<int:booking_id>/location", staff_api.staff_booking_location, name="staff_booking_location"),
]

handler404 = "apps.core.views.page_not_found"
handler500 = "apps.core.views.server_error"
