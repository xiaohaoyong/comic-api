from functools import wraps
from typing import List, Optional
from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import AdminUser, AdminRole, AdminPermission, AdminRolePermission


def has_permission(admin: AdminUser, permission_code: str, db: Session) -> bool:
    if not admin.role_id:
        return False
    
    role = db.query(AdminRole).filter(AdminRole.id == admin.role_id).first()
    if not role:
        return False
    
    if role.code == "super_admin":
        return True
    
    permission = db.query(AdminPermission).filter(
        AdminPermission.code == permission_code
    ).first()
    
    if not permission:
        return False
    
    return permission in role.permissions


def has_any_permission(admin: AdminUser, permission_codes: List[str], db: Session) -> bool:
    for code in permission_codes:
        if has_permission(admin, code, db):
            return True
    return False


def require_permission(permission_code: str):
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, admin=None, db=None, **kwargs):
            if admin is None or db is None:
                for arg in args:
                    if isinstance(arg, AdminUser):
                        admin = arg
                    elif isinstance(arg, Session):
                        db = arg
            
            if not has_permission(admin, permission_code, db):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="无权限执行此操作"
                )
            return await func(*args, admin=admin, db=db, **kwargs)
        return wrapper
    return decorator


class PermissionChecker:
    def __init__(self, permission_code: str):
        self.permission_code = permission_code
    
    def __call__(
        self,
        admin: AdminUser = Depends(lambda: None),
        db: Session = Depends(get_db)
    ):
        if not has_permission(admin, self.permission_code, db):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="无权限执行此操作"
            )
        return admin


DEFAULT_PERMISSIONS = [
    {"name": "创建漫画", "code": "comic:create"},
    {"name": "编辑漫画", "code": "comic:edit"},
    {"name": "删除漫画", "code": "comic:delete"},
    {"name": "审核漫画", "code": "comic:audit"},
    {"name": "创建章节", "code": "chapter:create"},
    {"name": "编辑章节", "code": "chapter:edit"},
    {"name": "删除章节", "code": "chapter:delete"},
    {"name": "管理分类", "code": "category:manage"},
    {"name": "生成VIP卡", "code": "vip:generate"},
    {"name": "禁用VIP卡", "code": "vip:disable"},
    {"name": "查看用户", "code": "user:view"},
    {"name": "禁用用户", "code": "user:disable"},
    {"name": "管理角色", "code": "role:manage"},
    {"name": "管理权限", "code": "permission:manage"},
    {"name": "管理FAQ", "code": "faq:manage"},
    {"name": "查看日志", "code": "log:view"},
    {"name": "管理系统配置", "code": "config:manage"},
]

DEFAULT_ROLES = {
    "super_admin": {
        "name": "超级管理员",
        "description": "拥有全部权限",
        "permissions": [p["code"] for p in DEFAULT_PERMISSIONS]
    },
    "content_manager": {
        "name": "内容管理员",
        "description": "负责漫画和章节管理",
        "permissions": ["comic:create", "comic:edit", "comic:delete", "comic:audit",
                       "chapter:create", "chapter:edit", "chapter:delete", "category:manage"]
    },
    "operator": {
        "name": "运营管理员",
        "description": "负责VIP卡、用户和系统配置",
        "permissions": ["vip:generate", "vip:disable", "user:view", "user:disable", "config:manage"]
    },
    "support": {
        "name": "客服支持",
        "description": "负责用户查询和FAQ管理",
        "permissions": ["user:view", "faq:manage", "log:view"]
    }
}


def init_rbac_data(db: Session):
    for perm_data in DEFAULT_PERMISSIONS:
        existing = db.query(AdminPermission).filter(
            AdminPermission.code == perm_data["code"]
        ).first()
        if not existing:
            permission = AdminPermission(**perm_data)
            db.add(permission)
    db.commit()
    
    for role_code, role_data in DEFAULT_ROLES.items():
        existing = db.query(AdminRole).filter(AdminRole.code == role_code).first()
        if not existing:
            role = AdminRole(
                name=role_data["name"],
                code=role_code,
                description=role_data["description"]
            )
            db.add(role)
            db.commit()
            db.refresh(role)
            
            for perm_code in role_data["permissions"]:
                permission = db.query(AdminPermission).filter(
                    AdminPermission.code == perm_code
                ).first()
                if permission:
                    rp = AdminRolePermission(
                        role_id=role.id,
                        permission_id=permission.id
                    )
                    db.add(rp)
            db.commit()
