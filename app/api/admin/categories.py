from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import Optional
from pydantic import BaseModel
from app.database import get_db
from app.models import AdminUser, Category
from app.utils import get_current_admin, format_datetime
from app.utils.permissions import has_permission

router = APIRouter(prefix="/categories", tags=["分类管理"])


class CategoryCreate(BaseModel):
    name: str
    slug: str
    sort_order: int = 0


class CategoryUpdate(BaseModel):
    name: Optional[str] = None
    slug: Optional[str] = None
    sort_order: Optional[int] = None
    is_active: Optional[bool] = None


@router.get("")
def list_categories(
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    categories = db.query(Category).order_by(Category.sort_order).all()
    
    return [{
        "id": c.id,
        "name": c.name,
        "slug": c.slug,
        "sort_order": c.sort_order,
        "is_active": c.is_active,
        "comic_count": len(c.comics) if hasattr(c, 'comics') else 0,
        "created_at": format_datetime(c.created_at)
    } for c in categories]


@router.post("")
def create_category(
    data: CategoryCreate,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    if not has_permission(admin, "category:manage", db):
        raise HTTPException(status_code=403, detail="无权限管理分类")
    
    existing = db.query(Category).filter(Category.slug == data.slug).first()
    if existing:
        raise HTTPException(status_code=400, detail="分类标识已存在")
    
    category = Category(
        name=data.name,
        slug=data.slug,
        sort_order=data.sort_order
    )
    db.add(category)
    db.commit()
    db.refresh(category)
    
    return {
        "id": category.id,
        "name": category.name,
        "slug": category.slug,
        "sort_order": category.sort_order
    }


@router.put("/{category_id}")
def update_category(
    category_id: int,
    data: CategoryUpdate,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    if not has_permission(admin, "category:manage", db):
        raise HTTPException(status_code=403, detail="无权限管理分类")
    
    category = db.query(Category).filter(Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail="分类不存在")
    
    if data.slug and data.slug != category.slug:
        existing = db.query(Category).filter(Category.slug == data.slug).first()
        if existing:
            raise HTTPException(status_code=400, detail="分类标识已存在")
    
    if data.name is not None:
        category.name = data.name
    if data.slug is not None:
        category.slug = data.slug
    if data.sort_order is not None:
        category.sort_order = data.sort_order
    if data.is_active is not None:
        category.is_active = data.is_active
    
    db.commit()
    
    return {"message": "更新成功"}


@router.delete("/{category_id}")
def delete_category(
    category_id: int,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    if not has_permission(admin, "category:manage", db):
        raise HTTPException(status_code=403, detail="无权限管理分类")
    
    category = db.query(Category).filter(Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail="分类不存在")
    
    if len(category.comics) > 0:
        raise HTTPException(status_code=400, detail="该分类下存在漫画，无法删除")
    
    db.delete(category)
    db.commit()
    
    return {"message": "删除成功"}
