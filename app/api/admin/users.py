from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Optional
from datetime import datetime
from app.database import get_db
from app.models import AdminUser, AdminRole, User
from app.schemas import PaginatedResponse
from app.utils import get_current_admin, get_password_hash, get_beijing_now, format_datetime

router = APIRouter(prefix="/users", tags=["用户管理"])


@router.get("")
def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    keyword: Optional[str] = None,
    is_vip: Optional[bool] = None,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    query = db.query(User)
    
    if keyword:
        query = query.filter(
            User.username.contains(keyword) | User.email.contains(keyword)
        )
    
    if is_vip is not None:
        now = get_beijing_now()
        if is_vip:
            query = query.filter(User.vip_expire_time > now)
        else:
            query = query.filter(
                (User.vip_expire_time == None) | (User.vip_expire_time <= now)
            )
    
    total = query.count()
    users = query.order_by(User.created_at.desc()) \
        .offset((page - 1) * page_size) \
        .limit(page_size) \
        .all()
    
    return {
        "items": [{
            "id": u.id,
            "username": u.username,
            "email": u.email,
            "email_verified": u.email_verified,
            "points": u.points,
            "is_vip": u.is_vip,
            "vip_expire_time": format_datetime(u.vip_expire_time),
            "is_active": u.is_active,
            "created_at": format_datetime(u.created_at)
        } for u in users],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size
    }


@router.get("/{user_id}")
def get_user(
    user_id: int,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "email_verified": user.email_verified,
        "points": user.points,
        "is_vip": user.is_vip,
        "vip_expire_time": format_datetime(user.vip_expire_time),
        "avatar_url": user.avatar_url,
        "is_active": user.is_active,
        "created_at": format_datetime(user.created_at)
    }


@router.put("/{user_id}")
def update_user(
    user_id: int,
    is_active: Optional[bool] = None,
    points: Optional[int] = None,
    is_vip: Optional[bool] = None,
    vip_days: Optional[int] = None,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    from app.utils.permissions import has_permission
    if not has_permission(admin, "user:disable", db):
        raise HTTPException(status_code=403, detail="权限不足")
    
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    
    if is_active is not None:
        user.is_active = is_active
    
    if points is not None:
        user.points = points
    
    if is_vip is not None:
        if is_vip:
            if vip_days and vip_days > 0:
                now = get_beijing_now()
                from datetime import timedelta
                if user.vip_expire_time and user.vip_expire_time > now:
                    user.vip_expire_time = user.vip_expire_time + timedelta(days=vip_days)
                else:
                    user.vip_expire_time = now + timedelta(days=vip_days)
        else:
            user.vip_expire_time = None
    
    db.commit()
    
    return {"message": "更新成功"}


@router.delete("/{user_id}")
def delete_user(
    user_id: int,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    from app.utils.permissions import has_permission
    if not has_permission(admin, "user:disable", db):
        raise HTTPException(status_code=403, detail="权限不足")
    
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    
    db.delete(user)
    db.commit()
    
    return {"message": "删除成功"}
