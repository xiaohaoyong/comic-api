from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Optional
from datetime import datetime
from app.database import get_db
from app.models import AdminUser, AdminRole
from app.schemas import Token
from app.utils import get_current_admin, verify_password, get_beijing_now, format_datetime

router = APIRouter(prefix="/auth", tags=["管理员认证"])


@router.post("/login", response_model=Token)
def admin_login(
    login: str,
    password: str,
    db: Session = Depends(get_db)
):
    admin = db.query(AdminUser).filter(
        AdminUser.username == login
    ).first()
    
    if not admin or not verify_password(password, admin.password_hash):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    
    if not admin.is_active:
        raise HTTPException(status_code=403, detail="账号已被禁用")
    
    from app.utils.auth import create_access_token, create_refresh_token
    admin.last_login = get_beijing_now()
    db.commit()
    
    return Token(
        access_token=create_access_token(admin.id, is_admin=True),
        refresh_token=create_refresh_token(admin.id, is_admin=True)
    )


@router.post("/refresh", response_model=Token)
def refresh_token(
    refresh_token: str,
    db: Session = Depends(get_db)
):
    from app.utils.auth import decode_token, create_access_token, create_refresh_token
    
    payload = decode_token(refresh_token)
    if not payload or payload.get("type") != "admin_refresh":
        raise HTTPException(status_code=401, detail="无效的刷新Token")
    
    admin_id = int(payload.get("sub"))
    admin = db.query(AdminUser).filter(AdminUser.id == admin_id).first()
    
    if not admin or not admin.is_active:
        raise HTTPException(status_code=401, detail="管理员不存在或已被禁用")
    
    return Token(
        access_token=create_access_token(admin.id, is_admin=True),
        refresh_token=create_refresh_token(admin.id, is_admin=True)
    )


@router.post("/logout")
def admin_logout(admin: AdminUser = Depends(get_current_admin)):
    return {"message": "登出成功"}


@router.get("/me")
def get_admin_info(admin: AdminUser = Depends(get_current_admin), db: Session = Depends(get_db)):
    from app.models import AdminRole
    role_name = None
    if admin.role_id:
        role = db.query(AdminRole).filter(AdminRole.id == admin.role_id).first()
        role_name = role.name if role else None
    
    return {
        "id": admin.id,
        "username": admin.username,
        "role": role_name,
        "role_id": admin.role_id,
        "last_login": format_datetime(admin.last_login),
        "created_at": format_datetime(admin.created_at)
    }
