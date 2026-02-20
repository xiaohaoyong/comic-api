import uuid
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime, timedelta
from typing import List
from app.database import get_db
from app.models import (
    User, PointsRecord, VIPCard, VIPCardStatus, VIPCardType,
    SystemConfig, VIPRedemptionLog
)
from app.schemas import (
    UserResponse, UserUpdate, PointsRecordResponse,
    VIPActivate, PaginatedResponse, ChangePassword, ChangeEmail
)
from app.utils import get_current_user, verify_code, get_client_ip, get_beijing_now, format_datetime, verify_password, get_password_hash, validate_password_strength

router = APIRouter(prefix="/user", tags=["用户"])


def get_config_value(db: Session, key: str, default: str) -> str:
    config = db.query(SystemConfig).filter(SystemConfig.key == key).first()
    return config.value if config else default


def get_daily_signin_points(db: Session) -> int:
    try:
        return int(get_config_value(db, "points_daily_signin", "10"))
    except:
        return 10


def add_points(
    db: Session,
    user: User,
    amount: int,
    record_type: str,
    description: str,
    related_id: int = None
) -> PointsRecord:
    user.points += amount
    record = PointsRecord(
        user_id=user.id,
        change_amount=amount,
        balance_after=user.points,
        type=record_type,
        description=description,
        related_id=related_id
    )
    db.add(record)
    return record


def check_ip_redemption_limit(ip_address: str, db: Session) -> bool:
    from app.utils import BEIJING_TZ
    now = datetime.now(BEIJING_TZ)
    twenty_four_hours_ago = now - timedelta(hours=24)
    count = db.query(func.count(VIPRedemptionLog.id)).filter(
        VIPRedemptionLog.ip_address == ip_address,
        VIPRedemptionLog.created_at >= twenty_four_hours_ago
    ).scalar()
    return count < 3


@router.get("/profile")
def get_profile(user: User = Depends(get_current_user)):
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "email_verified": user.email_verified,
        "points": user.points,
        "is_vip": user.is_vip,
        "vip_expire_time": format_datetime(user.vip_expire_time),
        "avatar_url": user.avatar_url,
        "created_at": format_datetime(user.created_at)
    }


@router.put("/profile")
def update_profile(
    data: UserUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if data.username:
        existing = db.query(User).filter(
            User.username == data.username,
            User.id != user.id
        ).first()
        if existing:
            raise HTTPException(status_code=400, detail="用户名已存在")
        user.username = data.username
    
    if data.avatar_url:
        user.avatar_url = data.avatar_url
    
    db.commit()
    db.refresh(user)
    
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "email_verified": user.email_verified,
        "points": user.points,
        "is_vip": user.is_vip,
        "vip_expire_time": format_datetime(user.vip_expire_time),
        "avatar_url": user.avatar_url,
        "created_at": format_datetime(user.created_at)
    }


@router.get("/points")
def get_points(user: User = Depends(get_current_user)):
    return {"points": user.points}


@router.get("/points/records")
def get_points_records(
    page: int = 1,
    page_size: int = 20,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    query = db.query(PointsRecord).filter(PointsRecord.user_id == user.id)
    total = query.count()
    
    records = query.order_by(PointsRecord.created_at.desc()) \
        .offset((page - 1) * page_size) \
        .limit(page_size) \
        .all()
    
    items = []
    for r in records:
        items.append({
            "id": r.id,
            "change_amount": r.change_amount,
            "balance_after": r.balance_after,
            "type": r.type,
            "description": r.description,
            "created_at": format_datetime(r.created_at)
        })
    
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size
    }


@router.post("/checkin")
def daily_checkin(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    from app.utils import BEIJING_TZ
    now = datetime.now(BEIJING_TZ)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    
    existing = db.query(PointsRecord).filter(
        PointsRecord.user_id == user.id,
        PointsRecord.type == "signin",
        PointsRecord.created_at >= today_start
    ).first()
    
    if existing:
        raise HTTPException(status_code=400, detail="今日已签到")
    
    points = get_daily_signin_points(db)
    add_points(db, user, points, "signin", "每日签到")
    db.commit()
    
    return {"message": "签到成功", "points": points, "total": user.points}


@router.post("/vip/activate")
async def activate_vip(
    data: VIPActivate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    from app.utils import BEIJING_TZ
    if not user.email_verified:
        raise HTTPException(status_code=400, detail="请先验证邮箱")
    
    ip_address = get_client_ip(request)
    
    if not check_ip_redemption_limit(ip_address, db):
        raise HTTPException(
            status_code=429, 
            detail="兑换次数过多，请24小时后再试"
        )
    
    card = db.query(VIPCard).filter(
        VIPCard.card_number == data.card_number
    ).first()
    
    if not card:
        raise HTTPException(status_code=404, detail="VIP卡不存在")
    
    if card.status == VIPCardStatus.USED:
        raise HTTPException(status_code=400, detail="VIP卡已被使用")
    
    if card.status == VIPCardStatus.EXPIRED:
        raise HTTPException(status_code=400, detail="VIP卡已过期")
    
    now = datetime.now(BEIJING_TZ)
    if card.expires_at and card.expires_at < now:
        card.status = VIPCardStatus.EXPIRED
        db.commit()
        raise HTTPException(status_code=400, detail="VIP卡已过期")
    
    if user.vip_expire_time and user.vip_expire_time > now:
        new_expire = user.vip_expire_time
    else:
        new_expire = now
    
    new_expire = new_expire + timedelta(days=card.duration_days)
    
    user.vip_expire_time = new_expire
    card.status = VIPCardStatus.USED
    card.used_by_user_id = user.id
    card.used_at = now
    
    redemption_log = VIPRedemptionLog(
        user_id=user.id,
        card_id=card.id,
        ip_address=ip_address
    )
    db.add(redemption_log)
    
    db.commit()
    
    return {
        "message": "VIP开通成功",
        "vip_expire_time": format_datetime(new_expire),
        "card_type": card.card_type.value
    }


@router.post("/change-password")
def change_password(
    data: ChangePassword,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if not verify_password(data.old_password, user.password_hash):
        raise HTTPException(status_code=400, detail="旧密码错误")
    
    if data.old_password == data.new_password:
        raise HTTPException(status_code=400, detail="新密码不能与旧密码相同")
    
    valid, msg = validate_password_strength(data.new_password)
    if not valid:
        raise HTTPException(status_code=400, detail=msg)
    
    user.password_hash = get_password_hash(data.new_password)
    db.commit()
    
    return {"message": "密码修改成功"}


@router.post("/change-email")
def change_email(
    data: ChangeEmail,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if not verify_code(data.new_email, data.code, "change_email"):
        raise HTTPException(status_code=400, detail="验证码错误或已过期")
    
    existing = db.query(User).filter(
        User.email == data.new_email,
        User.id != user.id
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="该邮箱已被其他用户使用")
    
    user.email = data.new_email
    user.email_verified = True
    db.commit()
    
    return {"message": "邮箱修改成功"}
