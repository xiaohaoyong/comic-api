from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Optional
from app.database import get_db
from app.models import AdminUser, VIPCard, VIPCardType, VIPCardStatus, User, VIPRedemptionLog
from app.schemas import PaginatedResponse
from app.utils import get_current_admin, format_datetime
from app.utils.permissions import has_permission

router = APIRouter(prefix="/vip-cards", tags=["VIP卡管理"])


def generate_vip_card_number() -> str:
    import random
    import string
    chars = string.ascii_uppercase + string.digits
    return ''.join(random.choices(chars, k=16))


@router.post("/generate")
def generate_cards(
    card_type: VIPCardType,
    count: int = Query(1, ge=1, le=1000),
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    if not has_permission(admin, "vip:generate", db):
        raise HTTPException(status_code=403, detail="无权限生成VIP卡")
    
    duration_map = {
        VIPCardType.YEARLY: 365,
        VIPCardType.QUARTERLY: 90,
        VIPCardType.MONTHLY: 30,
        VIPCardType.TRIAL: 3
    }
    
    duration_days = duration_map[card_type]
    cards = []
    
    for _ in range(count):
        card = VIPCard(
            card_number=generate_vip_card_number(),
            card_type=card_type,
            duration_days=duration_days,
            status=VIPCardStatus.UNUSED
        )
        db.add(card)
        cards.append(card)
    
    db.commit()
    
    return {
        "message": f"成功生成{count}张VIP卡",
        "cards": [{"card_number": c.card_number, "card_type": c.card_type.value} for c in cards]
    }


@router.get("")
def list_cards(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    card_type: Optional[VIPCardType] = None,
    status: Optional[VIPCardStatus] = None,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    query = db.query(VIPCard)
    
    if card_type:
        query = query.filter(VIPCard.card_type == card_type)
    
    if status:
        query = query.filter(VIPCard.status == status)
    
    total = query.count()
    cards = query.order_by(VIPCard.created_at.desc()) \
        .offset((page - 1) * page_size) \
        .limit(page_size) \
        .all()
    
    return PaginatedResponse(
        items=[{
            "id": c.id,
            "card_number": c.card_number,
            "card_type": c.card_type.value,
            "duration_days": c.duration_days,
            "status": c.status.value,
            "used_by_user_id": c.used_by_user_id,
            "used_at": format_datetime(c.used_at),
            "created_at": format_datetime(c.created_at)
        } for c in cards],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=(total + page_size - 1) // page_size
    )


@router.put("/{card_id}/disable")
def disable_card(
    card_id: int,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    if not has_permission(admin, "vip:disable", db):
        raise HTTPException(status_code=403, detail="无权限禁用VIP卡")
    
    card = db.query(VIPCard).filter(VIPCard.id == card_id).first()
    if not card:
        raise HTTPException(status_code=404, detail="VIP卡不存在")
    
    if card.status == VIPCardStatus.USED:
        raise HTTPException(status_code=400, detail="已使用的VIP卡无法禁用")
    
    card.status = VIPCardStatus.EXPIRED
    db.commit()
    
    return {"message": "禁用成功"}


@router.get("/stats")
def card_stats(
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    total = db.query(VIPCard).count()
    unused = db.query(VIPCard).filter(VIPCard.status == VIPCardStatus.UNUSED).count()
    used = db.query(VIPCard).filter(VIPCard.status == VIPCardStatus.USED).count()
    expired = db.query(VIPCard).filter(VIPCard.status == VIPCardStatus.EXPIRED).count()
    
    by_type = {}
    for ct in VIPCardType:
        by_type[ct.value] = db.query(VIPCard).filter(VIPCard.card_type == ct).count()
    
    return {
        "total": total,
        "unused": unused,
        "used": used,
        "expired": expired,
        "by_type": by_type
    }


@router.get("/redemption-logs")
def list_redemption_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    card_type: Optional[VIPCardType] = None,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    query = db.query(VIPRedemptionLog).join(VIPCard).join(User)
    
    if card_type:
        query = query.filter(VIPCard.card_type == card_type)
    
    total = query.count()
    logs = query.order_by(VIPRedemptionLog.created_at.desc()) \
        .offset((page - 1) * page_size) \
        .limit(page_size) \
        .all()
    
    result = []
    for log in logs:
        card = db.query(VIPCard).filter(VIPCard.id == log.card_id).first()
        user = db.query(User).filter(User.id == log.user_id).first()
        result.append({
            "id": log.id,
            "card_number": card.card_number if card else None,
            "card_type": card.card_type.value if card else None,
            "duration_days": card.duration_days if card else None,
            "user_id": log.user_id,
            "username": user.username if user else None,
            "ip_address": log.ip_address,
            "created_at": format_datetime(log.created_at),
            "card_created_at": format_datetime(card.created_at) if card else None
        })
    
    return PaginatedResponse(
        items=result,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=(total + page_size - 1) // page_size
    )
