from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Optional
from pydantic import BaseModel
from app.database import get_db
from app.models import AdminUser, FAQ
from app.schemas import PaginatedResponse
from app.utils import get_current_admin, format_datetime
from app.utils.permissions import has_permission

router = APIRouter(prefix="/faq", tags=["FAQ管理"])


class FAQCreate(BaseModel):
    question: str
    answer: str
    category: Optional[str] = None
    sort_order: int = 0


class FAQUpdate(BaseModel):
    question: Optional[str] = None
    answer: Optional[str] = None
    category: Optional[str] = None
    sort_order: Optional[int] = None
    is_active: Optional[bool] = None


@router.get("")
def list_faq(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    category: Optional[str] = None,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    query = db.query(FAQ)
    
    if category:
        query = query.filter(FAQ.category == category)
    
    total = query.count()
    items = query.order_by(FAQ.sort_order, FAQ.created_at.desc()) \
        .offset((page - 1) * page_size) \
        .limit(page_size) \
        .all()
    
    return PaginatedResponse(
        items=[{
            "id": f.id,
            "question": f.question,
            "answer": f.answer,
            "category": f.category,
            "sort_order": f.sort_order,
            "is_active": f.is_active,
            "created_at": format_datetime(f.created_at)
        } for f in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=(total + page_size - 1) // page_size
    )


@router.post("")
def create_faq(
    data: FAQCreate,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    if not has_permission(admin, "faq:manage", db):
        raise HTTPException(status_code=403, detail="无权限管理FAQ")
    
    faq = FAQ(
        question=data.question,
        answer=data.answer,
        category=data.category,
        sort_order=data.sort_order
    )
    db.add(faq)
    db.commit()
    db.refresh(faq)
    
    return {
        "id": faq.id,
        "question": faq.question,
        "answer": faq.answer
    }


@router.put("/{faq_id}")
def update_faq(
    faq_id: int,
    data: FAQUpdate,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    if not has_permission(admin, "faq:manage", db):
        raise HTTPException(status_code=403, detail="无权限管理FAQ")
    
    faq = db.query(FAQ).filter(FAQ.id == faq_id).first()
    if not faq:
        raise HTTPException(status_code=404, detail="FAQ不存在")
    
    if data.question is not None:
        faq.question = data.question
    if data.answer is not None:
        faq.answer = data.answer
    if data.category is not None:
        faq.category = data.category
    if data.sort_order is not None:
        faq.sort_order = data.sort_order
    if data.is_active is not None:
        faq.is_active = data.is_active
    
    db.commit()
    
    return {"message": "更新成功"}


@router.delete("/{faq_id}")
def delete_faq(
    faq_id: int,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    if not has_permission(admin, "faq:manage", db):
        raise HTTPException(status_code=403, detail="无权限管理FAQ")
    
    faq = db.query(FAQ).filter(FAQ.id == faq_id).first()
    if not faq:
        raise HTTPException(status_code=404, detail="FAQ不存在")
    
    db.delete(faq)
    db.commit()
    
    return {"message": "删除成功"}
