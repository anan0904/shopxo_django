# 后台管理域 × 小程序 care 契约 对齐记录

日期：2026-12-31。后台入口 https://ygsx.2miu.org/admin/ （ShopXO Django，`templates/admin/base.html` 菜单）。
小程序契约面：`apps/care/api.py`，路由 `/api/care/*`（公网经 nginx 8081 隧道）。
每行结论：已对齐 / 已改（附提交） / 无需对齐（附理由与证据）。

- 商品：已改，提交 8911586a6（库存上限=规格库存和、起购/限购校验、商品透出 `inventory`、默认排序跟随 `sort_level`）。证据：`catalog/products` 含 inventory=[100,100,100]；git log 8911586a6。
- 分类：已对齐，无需改代码。证据：`catalog/categories` 返回 `{"categories":[{"id":"peizhen",...,"subs":[...]}]}`，后台 GoodsCategory 的 key/name/icon/desc/sort/父子关系均透出。
- 订单：已对齐，无需改代码。证据：游客 `orders` 返回 `{"total":0,"list":[],"page":1,"size":20}`；`cart/items` p6 qty=1 → 200；后台发货/关闭/线下收款作用于订单状态，care 按契约映射状态供小程序消费。
- 售后：无需对齐（后台专属域，客服在后台处理工单；小程序契约无售后面）。证据：`GET /api/care/aftersale` → 404；后台 `/admin/aftersale/` 存在。
- 用户：已对齐，无需改代码。证据：游客 `auth/me` → 200 `{"user":{...,"isGuest":true,...}}`；后台停用用户（status）后 care 认证拒绝（401），启停语义一致。
- 支付：已对齐，无需改代码。证据：后台 `/admin/payment/` → 302（未登录跳登录页，域存在）；care 订单 pay 动作走收银台，真实渠道配置缺失按后台配置报收银台不可用。
- 文章：无需对齐（后台内容域，小程序契约无文章面）。证据：`GET /api/care/articles` → 404；后台 `/admin/article/` → 302。
- 轮播：已对齐，无需改代码。证据：`catalog/banners` 返回 `{"banners":[{"id":1,"img":"/assets/banners/banner-1.png",...}]}`，小程序首页消费后台维护的轮播图。
- 站点设置：无需对齐（服务端配置域，小程序契约不消费设置项；care 在服务端按需读配置）。证据：`GET /api/care/settings` → 404；后台 `/admin/setting/` → 302。

## 回归与状态证据（2026-12-31 实测）

- `catalog/categories` 含 `categories` 字段；`catalog/products` 含 `inventory` 字段；`cart/items` 加购 p6 qty=1 → 200。
- `admin/login/` → 200；`systemctl is-active shopxo.service` → active。
- 后台未登录探测：`/admin/payment/`、`/admin/user/`、`/admin/article/`、`/admin/setting/` → 302（跳登录页）。
## 批次1/2 增补（2026-12-31，提交 b6bc2e735 / 34f74c01e）

目标修正为「后台每个标签的每个设置都在小程序落地且有示例」，按域推进：

- 品牌管理：`product_dict` 透出 `brandName`，详情页品牌标签；示例品牌「阳光孝守」（sxo_brand id=1，含 logo/describe/SEO 字段），p6 绑定该品牌。
- 商品 SEO：透出 `seoTitle`（详情页分享标题优先使用）；示例 p6 seo_title=护理床垫·当日达。
- 分类管理：透出 `viceName`（子分类别名）与 `homeRecommended`（首页推荐），目录仅 `is_enable=1`；示例 peizhen（vice_name=专业团队上门服务、is_home_recommended=1）、demo_disabled（is_enable=0，目录中不出现，实测 grep 计数 0）。
- 订单管理：`order_dict` 透出 `expressName`/`expressNumber`（OrderExpress 最新记录 × Express 启用行），订单列表「物流」行；示例订单 2/3（顺丰速运 SF7733221100888 / 中通快递 ZT7733221100999），sxo_express 另插 德邦快递（is_enable=0）作停用示例。
- 支付管理：新增 `/api/care/payments` 仅透出 `is_enable=1` 渠道；小程序订单页「去支付」按渠道选择（单渠道确认弹窗、多渠道 action 面板、全停用提示）；pay 动作校验渠道可用并写 `order.payment_id`，订单透出 `paymentName`；示例 支付宝 is_enable=0（列表不出现），订单 2 paymentName=模拟支付。

## 批次3/4 增补（2026-12-31，提交 c6c3d8510 / b74ed1077）

- 站点设置：`home_site_name` → 首页导航栏/分享标题兜底/mine 页脚；`home_site_web_state`+`home_site_close_reason` → 平台层中间件已做整站 503 维护页（实测置 0 后 `/api/care/catalog/categories` 返回 503 + 原因文案，恢复后 200），care 另加 `_site_guard` 兜底；`common_shop_notice` → 首页公告栏；`common_shop_tel` → 订单页联系服务/mine 客服弹窗电话；`common_aftersale_time` → 服务端售后时限校验（超限 400）+ 前端提示；`common_order_auto_close_time` → 未支付超时订单懒自动关闭（shell 实测 1→5）。示例：sxo_config 7 行。
- 文章管理：新增 `/api/care/articles`（列表+单篇，仅 `is_enable=1`，content 去标签透出）；小程序新增 `pages/article` 列表/详情页，mine 页「平台文章」入口；示例两篇（启用+首页推荐 / 停用，停用单篇实测 404「文章不存在或已停用」）。

## 剩余域审计结论（2026-12-31）

- 品牌管理：批次1 已落地（`brandName` 详情页标签）；小程序无独立品牌列表面（商品按分类组织），品牌信息经商品详情透出。
- 支付管理：批次2 已落地（payments 门控+渠道选择+paymentName）；插件市场的支付插件与 `sxo_payment` 联动，落地即同一 payments 列表。
- 用户管理/售后管理/通知日志/i18n/DIY装修/布局/主题素材/自定义页面：小程序无用户面设置（后台专属域或服务端渲染域），证据：对应模板为服务端渲染后台 UI，care 契约无对应面；小程序登录/售后申请等已尊重相应后台状态（停用用户 401、售后申请走 refund 动作）。

## 批次5/6 增补（2027-01-01，提交 1359793a6 / 09cb211a5）

上方「剩余域审计结论」中的售后管理、i18n、自定义页面三项已由批次5/6 落地，本节取代其结论；品牌管理列表页一并补齐。

- 售后管理：`order_dict` 透出最新 `OrderAftersale` 工单（`aftersale` 字段：statusText/typeText/refundmentText/reason/refuseReason/createdAt，文案复用 `services/aftersale.py` 的 STATUS_TEXT/REFUNDMENT_TEXT）；小程序订单页新增「售后」行（状态+拒绝原因+退款方式）。示例：工单经 `aftersale.apply()` 真实流程创建——订单 7（送餐上门，仅退款/原路退回）申请后由商家拒绝，拒绝原因「经核实配送在承诺时效内完成，不符合退款条件」；订单 8（护理床垫）工单「待确认」。实测 shell `order_dict` 两单均透出。
- 多语言维护：新增 `/api/care/languages`（可用语言列表+当前会话语言）与 `/api/care/lang`（GET 读当前、POST 切换会话语言，走现成 `i18n.set_lang`；非法语言 400）；`catalog/categories`（business_map 批量）、`catalog/products`、商品详情、收藏/足迹按会话语言透出商品/分类名，未翻译回退中文（business() 缺行即回原文，不露语言键）；`catalog/meta` 透出 `lang`；mine 页新增「语言」入口（ActionSheet 选语言→切换→toast）。示例：en-US 两行（goods_category=1 陪诊陪护→Accompanied Care、goods=6 护理床垫→Nursing Mattress）+ zh-TW 一行（分类名）。实测切 en-US 后首页陪诊陪护分类变英文、其余分类/商品保持中文，p6 标题变 Nursing Mattress、分类仍中文；非法语言 400。lang_pack 界面文案不被原生小程序消费（wxml 文案硬编码），仅业务数据翻译落地。
- 品牌管理（列表页）：新增 `/api/care/brands`（仅 `is_enable=1`，按 sort 排序，含 logo/describe/websiteUrl/seoTitle/productCount 在售商品数）；`catalog/products` 新增 `brand` 参数（非数字 400）；小程序新增「品牌专区」页（品牌卡片→按品牌筛选的商品列表，复用 list 页 brand 模式）+ mine 入口。示例：p7（折叠助行器）绑定品牌「阳光孝守」（productCount=2），实测 brand=1 筛出 p6+p7。
- 自定义页面：新增 `/api/care/custom`（启用页列表）与 `/api/care/custom/<id>`（独立 text/html 文档：html 走 `richtext.clean` 白名单清洗，css/js 原样嵌入并转义 `</style>`/`</script>` 防块逃逸，口径与后台 `/page/<id>/` 一致，每次渲染累加 access_count；停用/不存在 404）；小程序新增 webview 中枢页（启用页仅一个直接打开、多个列选择）+ mine 入口。示例：「关于我们」（启用，含 css/js 演示）+「停用页面演示」（停用）。实测：列表仅含启用页、custom/1 200 text/html、custom/2 与 custom/999 404、access_count 0→1。**注意：小程序 webview 需在微信控制台把 ygsx.2miu.org 配置为业务域名**（request 域名已配置，业务域名状态待 owner 核实）；开发者工具勾选「不校验合法域名」可先行验证。

## 批次7 结论：DIY装修/布局/主题素材（2027-01-01）

结论：三域维持「服务端渲染域、小程序无用户面」的文档结论，不做代码落地。证据与理由：

1. `services/design.py` + `templates/admin/diy_*/layout_list/theme_list.html` 把 DIY 组件流（`Diy`/组件增删移序）、布局绑定（`Layout`/`layout_map`/`bind_layout`/`active_diy`）与主题数据（`ThemeData`）在服务端渲染为首页 HTML 块流；后台入口 `/admin/diy/`、`/admin/layout/`、`/admin/theme/`（shopxo/urls.py 确认）。
2. 小程序为原生固定布局页面，无法 1:1 渲染该 HTML；可原生映射的后台数据块已在前批落地（轮播 `catalog/banners`、公告 `common_shop_notice`、分类推荐 `is_home_recommended`、站点名称、客服电话等）。
3. 全覆盖需「原生组件白名单收窄」方案（方案A：约定公告/文本/轮播/优惠券组件子集，DIY `is_enable`/`direction`/`index` 决定开关与顺序，主题 data 提供品牌色应用到首页 hero），成本中高且需 owner 定组件白名单；当前 `ThemeData` 表为空、无此需求，故记录方案B结论，owner 要求全覆盖时再上方案A。
4. 用户管理/通知日志/插件市场维持此前审计结论（无用户面设置；支付插件联动即批次2 payments 门控）。

## 批次7 增补：DIY 装修渲染为图片落地（2027-01-01，owner 决定）

owner 决定不走方案A（原生组件白名单收窄），改为「服务端把首页装修渲染成图片供小程序展示」，已落地：

- 后端 `services/design.py`：新增 `render_home_html()`（当前生效 DIY 装修 → 独立 HTML：内联站点 style.css，`/assets/`、`/static/` 素材地址改写为 file:// 供无头 Chrome 离线加载）与 `render_home_image(width=750, height=4200)`（Chrome 无头 `--screenshot` → PIL 按背景色裁掉底部空白 → 以渲染 HTML 的 md5 缓存于 `.cache/diy/`，配置/数据变化自动重渲）。
- care 契约：新增 `GET /api/care/diy/image`（image/png；无生效装修页 404「暂无生效的装修页面」）。
- 示例数据：创建 DIY 装修页「首页装修示例」（绑定 home 布局、is_enable=1），组件：轮播（banner-1/2/3.png 带标题）+公告+分类导航（6 类）+标题栏+热销推荐（6 商品）+商城资讯（3 文章）。实测渲染 750×2111 PNG，公网 `https://ygsx.2miu.org/api/care/diy/image` 200 image/png。
- 小程序：新增「装修预览」页 `pages/diy/diy`（`<image src=care图片端点 mode="widthFix">` 展示，加载失败兜底文案）+ mine「装修预览」入口；网络图片经 `<image>` 展示不受 request 合法域名白名单限制（开发者工具勾「不校验合法域名」可先行验证）。
- 布局绑定（Layout）与主题素材（ThemeData）仍为服务端渲染域（ThemeData 表当前为空，无落地需求）。

## 批次8 增补：养老业务域后台管理页（2027-01-02，owner 拍板）

背景：小程序有服务点/预约时段/服务人员用户面（附近服务点页、首页定位选择器、预约流程），但后台此前无管理面，数据只经 migrate_legacy/seed_demo 写入。owner 决定补齐后台页面。

落地：
- 后台视图 `apps/adminpanel/views.py` 新增三组路由页：`/admin/service-point/`、`/admin/time-slot/`、`/admin/staff/`（列表 + 表单增改 + 删除 + 启用/停用；Staff 模型无 is_enable 字段，故不提供启用停用）。
- 列表按 sort/id 排序；TimeSlot/Staff 列表展示预约引用计数（Booking.time_slot_id/staff_id）；被预约引用的 TimeSlot/Staff 不可删除；TimeSlot 表单剩余名额夹到总名额内；ServicePoint 表单校验经纬度数值范围；新增行 key 自动生成（sp/ts/st+时间戳）。
- 模板 `templates/admin/{servicepoint,timeslot,staff}_{list,form}.html` 沿用品牌管理模式；`base.html` 新增「养老业务」菜单组（服务点管理/预约时段/服务人员）。
- care 契约与小程序不改：`/api/care/catalog/service-points` 已读 ServicePoint(is_enable=1, sort 序)。
- 验证：19 项定向脚本全绿（管理员登录/菜单/三列表/增改删启用停用/care 契约联动/删除守卫/非法经纬度拒绝）；smoke_test 不受影响。

## 批次9 增补：care 履约闭环状态机（2027-01-02，owner 拍板 Phase1）

背景：owner 选定后续履约方向 Phase1「care 层履约闭环（Booking 状态机+规则派单+打卡+完成确认结算）」，服务人员端载体选「独立 app」（技术形态待 owner 定，故本批 API 做载体中立）。

落地：
- 模型/迁移：`Booking` 新增 `status`（0待派单/1已派单/2已打卡/3已完成/4已确认）、`checkin_time/checkin_lat/checkin_lng/checkin_note`、`upd_time`；`Staff` 新增 `phone`（服务人员端登录手机号）、`token`（登录令牌）；迁移 `care/0002_booking_status_staff_token.py`。
- 状态机 `services/booking.py`：`booking_assign`（后台派单/改派，仅 0/1 可派，写 note=人员名）、`booking_checkin`（仅指派人员、仅状态1可打卡，留痕经纬度/备注/时间）、`booking_complete`（仅指派人员、仅状态2可完成；若订单已 4 则直接落 4 保留打卡留痕）、`booking_confirm_hook`（用户确认收货/完成挂钩：预约单 3→4）、`recommend_staff`（规则派单推荐：同日在途负荷升序，其次 sort/id）、`staff_load`、`booking_status_text`。
- 服务人员端 HTTP API `apps/care/staff_api.py`（载体中立，独立 app/小程序/H5 均可消费）：请求头 `X-Staff-Phone`+`X-Staff-Token` 匹配 `Staff.phone/token`（无凭证/错凭证 401）；端点 `/api/staff/login`（返回人员信息）、`/api/staff/bookings`（本人预约单+时段+客户联系方式/地址）、`/api/staff/booking/<id>/checkin`（经纬度数值与范围校验 400、非本人/状态不符 409）、`/api/staff/booking/<id>/complete`。
- care 契约挂钩：`order_dict` 透出 `bookingStatus`/`bookingStatusText`；`order_action` 的 receive/finish 分支保存后调 `booking_confirm_hook`（双向顺序兼容：用户先确认则预约单保持留痕状态、服务人员后完成时直接落 4）；`_create_booking_order` 建预约单即 `status=1`（下单时已选服务人员）。小程序无需改动（确认收货仍走现有 receive/finish）。
- 后台页面：`/admin/booking/` 派单管理（状态筛选 tab、订单号/时段/客户/地址/履约状态/打卡时间、待派单默认选中推荐人员、派单/改派按钮）；`/admin/booking/assign/` 派单/改派；`/admin/staff/token-reset/` 重置令牌（返回新令牌供复制）；服务人员表单新增「电话」字段，新增人员自动生成 `token`（`secrets.token_urlsafe(24)`），同秒新建 key 加随机后缀防唯一键冲突（原 `st+时间戳` 同秒碰撞）。`base.html` 养老业务菜单组新增「派单管理」。

验证：39 项定向脚本全绿（后台登录/派单页/增员令牌自动生成/重置落库/错凭证401/缺凭证401/规则推荐排序/派单改派/服务人员登录与预约列表含客户联系方式/非本人打卡409/非法经纬度400/打卡留痕/完成/用户finish挂钩3→4/用户先确认不越级+服务人员后完成直落4/订单详情透出履约状态/后台未登录302）；smoke_test 全绿。迁移已在开发库应用。

## 批次10 增补：服务人员端导航前往 + 位置同步客户小程序（2027-01-02，owner 指定）

背景：owner 指定「客户提交订单 - 服务人员 app 订单列表 - 前往 导航 - 以及位置同步到客户小程序」。

落地：
- 模型/迁移：`Booking` 新增 `staff_lat/staff_lng/staff_loc_time`（服务人员最新位置与上报时间）；迁移 `care/0003_booking_staff_location.py`。
- 状态机 `services/booking.py`：新增 `booking_report_location`（仅指派人员、仅状态 1/2 可上报）；`booking_checkin` 打卡即同步上报一次位置（`staff_loc_time=checkin_time`），后续可手动再报刷新。
- 服务人员端 API `apps/care/staff_api.py`：新增 `POST /api/staff/booking/<id>/location`（经纬度数值/范围校验 400、非本人/状态不符 409、成功「位置已上报」）；`_booking_dict` 新增 `customerLat/customerLng`（OrderAddress 经纬度，供 app「前往」导航）。
- care 契约 `order_dict` 新增 `staffLat/staffLng/staffLocTime`（未上报时 0/空串）。
- 小程序订单页 `pages/orders`：服务订单 `staffLocTime` 非空时展示「服务人员位置：<时间> 已上报」，订单操作栏新增「查看服务人员位置」动作（`wx.openLocation` 打开地图视图）。
- 服务人员端 app carestaff-android：订单列表（状态 1/2）新增「前往客户」「上报位置」。「前往」：客户地址有坐标优先拉起高德 app `androidamap://route`，未装回落浏览器打开 `uri.amap.com/navigation` 网页导航；无坐标浏览器打开 `ditu.amap.com/search?query=地址`。「上报位置」POST GPS 到 location 端点（无定位信号时手动输入坐标，对话框与打卡共用）。
- 验证：14 项定向脚本全绿（缺凭证401/错令牌401/非法纬度400/非数值400/上报成功落库/已完成409/打卡同步位置/bookings 含客户坐标/order_dict 透出位置/未上报为空）；smoke_test 全绿。迁移已在开发库应用。
