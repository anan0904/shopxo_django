"""预约履约闭环状态机（批次9）：派单 -> 打卡 -> 完成 -> 确认。

后台派单/改派、服务人员端打卡/完成、用户确认收货/完成各自触发状态推进；
用户侧完成动作在 care order_action 的 receive/finish 分支挂钩。
"""
from __future__ import annotations

from django.db import transaction
from django.db.models import Count

from apps.care.models import Booking, Staff
from apps.order.models import Order
from services.common import now_ts, ok, fail

BOOKING_STATUS_TEXT = {
    0: "待派单",
    1: "已派单",
    2: "已打卡",
    3: "已完成",
    4: "已确认",
}


def booking_status_text(status: int) -> str:
    return BOOKING_STATUS_TEXT.get(int(status), "未知状态")


def staff_load(staff_id: int, service_date: str) -> int:
    """某人员在某天的在途预约数（已派单/已打卡）。"""
    return Booking.objects.filter(staff_id=staff_id, service_date=service_date, status__in=[1, 2]).count()


def recommend_staff(service_date: str, limit: int = 3) -> list:
    """规则派单推荐：同日在途负荷升序，其次 sort/id 升序。"""
    rows = list(Staff.objects.order_by("sort", "id"))
    rows.sort(key=lambda s: (staff_load(s.id, service_date), s.sort, s.id))
    return rows[:limit]


@transaction.atomic
def booking_assign(booking_id: int, staff_id: int, creator_name: str = "管理员") -> dict:
    booking = Booking.objects.filter(id=booking_id).first()
    if not booking:
        return fail("预约单不存在")
    staff = Staff.objects.filter(id=staff_id).first()
    if not staff:
        return fail("服务人员不存在")
    if booking.status not in (0, 1):
        return fail(f"当前履约状态「{booking_status_text(booking.status)}」不可派单")
    booking.staff_id = staff.id
    booking.note = staff.name
    booking.status = 1
    booking.upd_time = now_ts()
    booking.save(update_fields=["staff_id", "note", "status", "upd_time"])
    return ok(msg=f"已派单给 {staff.name}")


@transaction.atomic
def booking_checkin(staff: Staff, booking_id: int, lat, lng, note: str = "") -> dict:
    booking = Booking.objects.filter(id=booking_id).first()
    if not booking:
        return fail("预约单不存在")
    if booking.staff_id != staff.id:
        return fail("该预约单不属于当前服务人员")
    if booking.status != 1:
        return fail(f"当前履约状态「{booking_status_text(booking.status)}」不可打卡")
    booking.status = 2
    booking.checkin_time = now_ts()
    booking.checkin_lat = lat
    booking.checkin_lng = lng
    booking.checkin_note = note
    # 打卡即上报一次服务人员位置，客户小程序可见（后续可手动再上报刷新）
    booking.staff_lat = lat
    booking.staff_lng = lng
    booking.staff_loc_time = booking.checkin_time
    booking.upd_time = now_ts()
    booking.save(update_fields=["status", "checkin_time", "checkin_lat", "checkin_lng", "checkin_note",
                                "staff_lat", "staff_lng", "staff_loc_time", "upd_time"])
    return ok(msg="打卡成功")


@transaction.atomic
def booking_report_location(staff: Staff, booking_id: int, lat, lng) -> dict:
    """服务人员上报当前位置（已派单/已打卡可报，供客户侧查看位置）。"""
    booking = Booking.objects.filter(id=booking_id).first()
    if not booking:
        return fail("预约单不存在")
    if booking.staff_id != staff.id:
        return fail("该预约单不属于当前服务人员")
    if booking.status not in (1, 2):
        return fail(f"当前履约状态「{booking_status_text(booking.status)}」不可上报位置")
    booking.staff_lat = lat
    booking.staff_lng = lng
    booking.staff_loc_time = now_ts()
    booking.upd_time = now_ts()
    booking.save(update_fields=["staff_lat", "staff_lng", "staff_loc_time", "upd_time"])
    return ok(msg="位置已上报")


@transaction.atomic
def booking_complete(staff: Staff, booking_id: int) -> dict:
    booking = Booking.objects.filter(id=booking_id).first()
    if not booking:
        return fail("预约单不存在")
    if booking.staff_id != staff.id:
        return fail("该预约单不属于当前服务人员")
    if booking.status != 2:
        return fail(f"当前履约状态「{booking_status_text(booking.status)}」不可完成")
    booking.status = 3
    booking.upd_time = now_ts()
    booking.save(update_fields=["status", "upd_time"])
    order = Order.objects.filter(id=booking.order_id).first()
    if order and order.status == 4:
        # 用户已先确认完成：直接落到已确认，保留打卡/完成留痕
        booking.status = 4
        booking.save(update_fields=["status"])
    return ok(msg="服务完成")


def booking_confirm_hook(order_id: int) -> None:
    """用户确认收货/完成订单时挂钩：预约单已完成 -> 已确认。"""
    booking = Booking.objects.filter(order_id=order_id).order_by("-id").first()
    if booking and booking.status == 3:
        booking.status = 4
        booking.upd_time = now_ts()
        booking.save(update_fields=["status", "upd_time"])