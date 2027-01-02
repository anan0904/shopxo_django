"""服务人员端 API（批次9，载体中立：独立 app/小程序/H5 均可消费）。

认证：请求头 X-Staff-Phone + X-Staff-Token 匹配 Staff.phone/token；
token 由后台「服务人员」页生成/重置。业务逻辑全部在服务端状态机
（services/booking.py），载体只做交互。
"""
from __future__ import annotations

import json

from django.http import HttpRequest, JsonResponse

from apps.care.api import ApiError, api_view, ts_str
from apps.care.models import Booking, Staff, TimeSlot
from apps.order.models import OrderAddress
from services import booking as booking_service


def _staff_auth(request: HttpRequest) -> Staff:
    phone = request.headers.get("X-Staff-Phone", "")
    token = request.headers.get("X-Staff-Token", "")
    if not phone or not token:
        raise ApiError(401, "缺少服务人员凭证")
    staff = Staff.objects.filter(phone=phone, token=token).first()
    if staff is None or not staff.token:
        raise ApiError(401, "服务人员凭证无效")
    return staff


def _booking_dict(booking: Booking, slot_label: str) -> dict:
    address = OrderAddress.objects.filter(order_id=booking.order_id).order_by("-id").first()
    lat = float(address.lat) if address and address.lat else 0
    lng = float(address.lng) if address and address.lng else 0
    return {
        "id": booking.id,
        "order_id": booking.order_id,
        "serviceDate": booking.service_date,
        "timeSlot": slot_label,
        "customerName": address.name if address else "",
        "customerPhone": address.tel if address else "",
        "address": address.address if address else "",
        "customerLat": lat,
        "customerLng": lng,
        "status": booking.status,
        "statusText": booking_service.booking_status_text(booking.status),
        "checkinTime": ts_str(booking.checkin_time) if booking.checkin_time else "",
        "createdAt": ts_str(booking.add_time),
    }


def _staff_result_to_error(result: dict):
    if result.get("code") != 0:
        raise ApiError(409, result.get("msg") or "操作失败")


@api_view
def staff_login(request: HttpRequest):
    staff = _staff_auth(request)
    return JsonResponse({"staff": {
        "id": staff.id, "name": staff.name, "short": staff.short, "description": staff.description,
    }})


@api_view
def staff_bookings(request: HttpRequest):
    staff = _staff_auth(request)
    slots = {s.id: s.label for s in TimeSlot.objects.all()}
    rows = Booking.objects.filter(staff_id=staff.id).order_by("-service_date", "-id")[:100]
    return JsonResponse({"bookings": [
        _booking_dict(b, slots.get(b.time_slot_id, "")) for b in rows
    ]})


@api_view
def staff_booking_checkin(request: HttpRequest, booking_id: int):
    staff = _staff_auth(request)
    try:
        body = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, TypeError):
        raise ApiError(400, "请求体不是合法 JSON")
    try:
        lat = float(str(body.get("lat", "")).strip())
        lng = float(str(body.get("lng", "")).strip())
    except (TypeError, ValueError):
        raise ApiError(400, "打卡经纬度须为数值")
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise ApiError(400, "打卡经纬度超出有效范围")
    _staff_result_to_error(booking_service.booking_checkin(
        staff, booking_id, lat, lng, (body.get("note") or "").strip()[:120]
    ))
    return JsonResponse({"code": 0, "msg": "打卡成功"})


@api_view
def staff_booking_complete(request: HttpRequest, booking_id: int):
    staff = _staff_auth(request)
    _staff_result_to_error(booking_service.booking_complete(staff, booking_id))
    return JsonResponse({"code": 0, "msg": "服务完成"})


@api_view
def staff_booking_location(request: HttpRequest, booking_id: int):
    """服务人员上报当前位置：客户小程序订单页可见服务人员位置。"""
    staff = _staff_auth(request)
    try:
        body = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, TypeError):
        raise ApiError(400, "请求体不是合法 JSON")
    try:
        lat = float(str(body.get("lat", "")).strip())
        lng = float(str(body.get("lng", "")).strip())
    except (TypeError, ValueError):
        raise ApiError(400, "位置经纬度须为数值")
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise ApiError(400, "位置经纬度超出有效范围")
    _staff_result_to_error(booking_service.booking_report_location(staff, booking_id, lat, lng))
    return JsonResponse({"code": 0, "msg": "位置已上报"})