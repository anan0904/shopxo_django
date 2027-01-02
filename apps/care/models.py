"""care 业务域数据模型（养老业务扩展）。

服务点、预约时段、服务人员、预约单、意见反馈、热词这些业务概念在原 ShopXO
系统中不存在，是 xsapp 养老小程序迁移时新增的扩展表；表名沿用 sxo_ 前缀约定，
字段口径与 djangosite（xsapp_admin 库）保持一一对应，便于迁移与对照。
"""
from django.db import models


class ServicePoint(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    key = models.CharField(max_length=32, default="", unique=True, verbose_name="唯一标记")
    name = models.CharField(max_length=64, default="", verbose_name="名称")
    address = models.TextField(default="", verbose_name="地址")
    hours = models.CharField(max_length=32, default="", verbose_name="营业时间")
    phone = models.CharField(max_length=32, default="", verbose_name="联系电话")
    latitude = models.DecimalField(max_digits=9, decimal_places=6, default=0, verbose_name="纬度")
    longitude = models.DecimalField(max_digits=9, decimal_places=6, default=0, verbose_name="经度")
    tags = models.TextField(default="", verbose_name="服务标签（、分隔）")
    is_enable = models.SmallIntegerField(default=1, verbose_name="是否启用（0否，1是）")
    sort = models.SmallIntegerField(default=0, verbose_name="顺序")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_service_point"
        verbose_name_plural = "service_point"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class TimeSlot(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    key = models.CharField(max_length=32, default="", unique=True, verbose_name="唯一标记")
    label = models.CharField(max_length=32, default="", verbose_name="时段文案")
    capacity = models.PositiveIntegerField(default=0, verbose_name="总名额")
    remaining = models.PositiveIntegerField(default=0, verbose_name="剩余名额")
    is_enable = models.SmallIntegerField(default=1, verbose_name="是否启用（0否，1是）")
    sort = models.SmallIntegerField(default=0, verbose_name="顺序")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_time_slot"
        verbose_name_plural = "time_slot"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'label', '')}"


class Staff(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    key = models.CharField(max_length=32, default="", unique=True, verbose_name="唯一标记")
    name = models.CharField(max_length=32, default="", verbose_name="姓名")
    description = models.TextField(default="", verbose_name="介绍")
    short = models.CharField(max_length=64, default="", verbose_name="简称（头像字）")
    phone = models.CharField(max_length=32, default="", verbose_name="联系电话（服务人员端登录用）")
    token = models.CharField(max_length=64, default="", verbose_name="登录令牌（服务人员端）")
    sort = models.SmallIntegerField(default=0, verbose_name="顺序")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_staff"
        verbose_name_plural = "staff"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class Booking(models.Model):
    """预约单：一笔服务订单对应的上门预约信息（挂在 ShopXO 订单上）。

    履约闭环状态机：0 待派单 -> 1 已派单 -> 2 已打卡 -> 3 已完成 -> 4 已确认
    （后台派单、服务人员端打卡/完成、用户确认收货/完成触发状态推进）。
    """

    id = models.AutoField(primary_key=True, verbose_name="自增id")
    order_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="订单id")
    user_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="用户id")
    service_date = models.CharField(max_length=10, default="", verbose_name="服务日期（Y-m-d）")
    time_slot_id = models.PositiveIntegerField(default=0, verbose_name="时段id{time_slot}")
    staff_id = models.PositiveIntegerField(default=0, verbose_name="服务人员id{staff}")
    note = models.CharField(max_length=60, default="", verbose_name="备注（原服务人员文案）")
    status = models.SmallIntegerField(default=0, verbose_name="履约状态（0待派单1已派单2已打卡3已完成4已确认）")
    checkin_time = models.PositiveIntegerField(default=0, verbose_name="打卡时间")
    checkin_lat = models.DecimalField(max_digits=9, decimal_places=6, default=0, verbose_name="打卡纬度")
    checkin_lng = models.DecimalField(max_digits=9, decimal_places=6, default=0, verbose_name="打卡经度")
    checkin_note = models.CharField(max_length=120, default="", verbose_name="打卡备注")
    staff_lat = models.DecimalField(max_digits=9, decimal_places=6, default=0, verbose_name="服务人员位置-纬度")
    staff_lng = models.DecimalField(max_digits=9, decimal_places=6, default=0, verbose_name="服务人员位置-经度")
    staff_loc_time = models.PositiveIntegerField(default=0, verbose_name="服务人员位置上报时间")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_booking"
        verbose_name_plural = "booking"

    def __str__(self):
        return f"Booking {self.id} - order {self.order_id}"


class Feedback(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    user_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="用户id（0匿名）")
    type = models.CharField(max_length=32, default="", verbose_name="反馈类型")
    content = models.TextField(default="", verbose_name="反馈内容")
    contact = models.CharField(max_length=32, default="", verbose_name="联系方式")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_feedback"
        verbose_name_plural = "feedback"

    def __str__(self):
        return f"Feedback {self.id}"


class HotKeyword(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    word = models.CharField(max_length=32, default="", unique=True, verbose_name="热词")
    sort = models.SmallIntegerField(default=0, verbose_name="顺序")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_hot_keyword"
        verbose_name_plural = "hot_keyword"

    def __str__(self):
        return f"HotKeyword {self.id} - {getattr(self, 'word', '')}"


class Banner(models.Model):
    """首页轮播图。原 ShopXO 无轮播概念，养老小程序迁移时新增。"""

    id = models.AutoField(primary_key=True, verbose_name="自增id")
    title = models.CharField(max_length=64, default="", verbose_name="标题")
    sub = models.CharField(max_length=120, default="", verbose_name="副标题")
    image = models.CharField(max_length=255, default="", verbose_name="图片地址")
    action = models.CharField(max_length=32, default="", verbose_name="点击动作（category/coupon/...）")
    target = models.CharField(max_length=64, default="", verbose_name="动作目标（分类key等）")
    sort = models.SmallIntegerField(default=0, verbose_name="顺序")
    is_enable = models.SmallIntegerField(default=1, verbose_name="是否启用（0否，1是）")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_banner"
        verbose_name_plural = "banner"

    def __str__(self):
        return f"Banner {self.id} - {getattr(self, 'title', '')}"