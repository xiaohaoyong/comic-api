from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import Optional, List
from pydantic import BaseModel
from app.database import get_db
from app.models import AdminUser, AdminRole, AdminPermission, AdminRolePermission
from app.utils import get_current_admin, format_datetime
from app.utils.permissions import has_permission

router = APIRouter(prefix="/rbac", tags=["RBAC管理"])


class RoleCreate(BaseModel):
    name: str
    code: str
    description: Optional[str] = None


class RoleUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None


class AssignPermissions(BaseModel):
    permission_ids: List[int]


class AssignRole(BaseModel):
    role_id: int


@router.get("/roles")
def list_roles(
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    roles = db.query(AdminRole).all()
    result = []
    for role in roles:
        perms = db.query(AdminPermission).join(AdminRolePermission).filter(
            AdminRolePermission.role_id == role.id
        ).all()
        result.append({
            "id": role.id,
            "name": role.name,
            "code": role.code,
            "description": role.description,
            "permissions": [{"id": p.id, "name": p.name, "code": p.code} for p in perms],
            "admin_count": db.query(AdminUser).filter(AdminUser.role_id == role.id).count(),
            "created_at": format_datetime(role.created_at)
        })
    return result


@router.post("/roles")
def create_role(
    data: RoleCreate,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    if not has_permission(admin, "role:manage", db):
        raise HTTPException(status_code=403, detail="无权限管理角色")
    
    existing = db.query(AdminRole).filter(AdminRole.code == data.code).first()
    if existing:
        raise HTTPException(status_code=400, detail="角色代码已存在")
    
    role = AdminRole(
        name=data.name,
        code=data.code,
        description=data.description
    )
    db.add(role)
    db.commit()
    db.refresh(role)
    
    return {"id": role.id, "name": role.name, "code": role.code}


@router.put("/roles/{role_id}")
def update_role(
    role_id: int,
    data: RoleUpdate,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    if not has_permission(admin, "role:manage", db):
        raise HTTPException(status_code=403, detail="无权限管理角色")
    
    role = db.query(AdminRole).filter(AdminRole.id == role_id).first()
    if not role:
        raise HTTPException(status_code=404, detail="角色不存在")
    
    if data.name is not None:
        role.name = data.name
    if data.description is not None:
        role.description = data.description
    
    db.commit()
    return {"message": "更新成功"}


@router.delete("/roles/{role_id}")
def delete_role(
    role_id: int,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    if not has_permission(admin, "role:manage", db):
        raise HTTPException(status_code=403, detail="无权限管理角色")
    
    role = db.query(AdminRole).filter(AdminRole.id == role_id).first()
    if not role:
        raise HTTPException(status_code=404, detail="角色不存在")
    
    if role.code == "super_admin":
        raise HTTPException(status_code=400, detail="不能删除超级管理员角色")
    
    admin_count = db.query(AdminUser).filter(AdminUser.role_id == role_id).count()
    if admin_count > 0:
        raise HTTPException(status_code=400, detail=f"该角色下有{admin_count}个管理员，无法删除")
    
    db.query(AdminRolePermission).filter(AdminRolePermission.role_id == role_id).delete()
    db.delete(role)
    db.commit()
    
    return {"message": "删除成功"}


@router.put("/roles/{role_id}/permissions")
def assign_permissions(
    role_id: int,
    data: AssignPermissions,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    if not has_permission(admin, "permission:manage", db):
        raise HTTPException(status_code=403, detail="无权限管理权限")
    
    role = db.query(AdminRole).filter(AdminRole.id == role_id).first()
    if not role:
        raise HTTPException(status_code=404, detail="角色不存在")
    
    db.query(AdminRolePermission).filter(AdminRolePermission.role_id == role_id).delete()
    
    for perm_id in data.permission_ids:
        perm = db.query(AdminPermission).filter(AdminPermission.id == perm_id).first()
        if perm:
            rp = AdminRolePermission(role_id=role_id, permission_id=perm_id)
            db.add(rp)
    
    db.commit()
    return {"message": "权限分配成功"}


@router.get("/permissions")
def list_permissions(
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    permissions = db.query(AdminPermission).all()
    return [{
        "id": p.id,
        "name": p.name,
        "code": p.code,
        "description": p.description
    } for p in permissions]


@router.get("/admins")
def list_admins(
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    admins = db.query(AdminUser).all()
    result = []
    for a in admins:
        role = db.query(AdminRole).filter(AdminRole.id == a.role_id).first() if a.role_id else None
        result.append({
            "id": a.id,
            "username": a.username,
            "role_id": a.role_id,
            "role_name": role.name if role else None,
            "is_active": a.is_active,
            "last_login": format_datetime(a.last_login),
            "created_at": format_datetime(a.created_at)
        })
    return result


@router.put("/admins/{admin_id}/role")
def assign_admin_role(
    admin_id: int,
    data: AssignRole,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    if not has_permission(admin, "role:manage", db):
        raise HTTPException(status_code=403, detail="无权限分配角色")
    
    target = db.query(AdminUser).filter(AdminUser.id == admin_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="管理员不存在")
    
    if data.role_id:
        role = db.query(AdminRole).filter(AdminRole.id == data.role_id).first()
        if not role:
            raise HTTPException(status_code=400, detail="角色不存在")
    
    target.role_id = data.role_id if data.role_id else None
    db.commit()
    
    return {"message": "角色分配成功"}
