from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from sqlalchemy.orm import Session
from typing import Optional, List
from datetime import datetime
import json
import uuid
from app.database import get_db
from app.models import AdminUser, Comic, Chapter, AuditStatus, ComicStatus, AuditLog, Category
from app.schemas import PaginatedResponse
from app.utils import get_current_admin, format_datetime
from app.utils.permissions import has_permission

router = APIRouter(prefix="/comics", tags=["漫画管理"])


@router.get("")
def list_comics(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    keyword: Optional[str] = None,
    category_id: Optional[int] = None,
    audit_status: Optional[AuditStatus] = None,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    query = db.query(Comic)
    
    if keyword:
        query = query.filter(Comic.title.contains(keyword))
    
    if category_id:
        query = query.filter(Comic.category_id == category_id)
    
    if audit_status:
        query = query.filter(Comic.audit_status == audit_status)
    
    total = query.count()
    comics = query.order_by(Comic.created_at.desc()) \
        .offset((page - 1) * page_size) \
        .limit(page_size) \
        .all()
    
    return PaginatedResponse(
        items=[{
            "id": c.id,
            "title": c.title,
            "slug": c.slug,
            "cover_url": c.cover_url,
            "author": c.author,
            "category": c.category_rel.name if c.category_rel else None,
            "category_id": c.category_id,
            "status": c.status.value,
            "audit_status": c.audit_status.value,
            "free_chapters_count": c.free_chapters_count,
            "total_views": c.total_views,
            "chapter_count": len(c.chapters),
            "is_featured": c.is_featured,
            "created_at": format_datetime(c.created_at)
        } for c in comics],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=(total + page_size - 1) // page_size
    )


@router.get("/{comic_id}")
def get_comic(
    comic_id: int,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    comic = db.query(Comic).filter(Comic.id == comic_id).first()
    if not comic:
        raise HTTPException(status_code=404, detail="漫画不存在")
    
    chapters = db.query(Chapter).filter(Chapter.comic_id == comic_id).order_by(Chapter.chapter_number).all()
    
    return {
        "id": comic.id,
        "title": comic.title,
        "slug": comic.slug,
        "author": comic.author,
        "category_id": comic.category_id,
        "description": comic.description,
        "cover_url": comic.cover_url,
        "banner_url": comic.banner_url,
        "tags": comic.tags,
        "status": comic.status.value if comic.status else None,
        "audit_status": comic.audit_status.value if comic.audit_status else None,
        "free_chapters_count": comic.free_chapters_count,
        "is_featured": comic.is_featured,
        "total_views": comic.total_views,
        "rating": float(comic.rating) if comic.rating else 0,
        "rating_count": comic.rating_count,
        "created_at": format_datetime(comic.created_at),
        "updated_at": format_datetime(comic.updated_at),
        "chapters": [{
            "id": ch.id,
            "chapter_number": ch.chapter_number,
            "title": ch.title,
            "is_vip_only": ch.is_vip_only,
            "view_count": ch.view_count,
            "image_urls": ch.image_urls
        } for ch in chapters]
    }


@router.post("")
def create_comic(
    title: str,
    author: Optional[str] = None,
    category_id: Optional[int] = None,
    description: Optional[str] = None,
    cover_url: Optional[str] = None,
    banner_url: Optional[str] = None,
    tags: Optional[str] = None,
    free_chapters_count: int = 3,
    is_featured: bool = False,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    if not has_permission(admin, "comic:create", db):
        raise HTTPException(status_code=403, detail="权限不足")
    
    if category_id:
        category = db.query(Category).filter(Category.id == category_id).first()
        if not category:
            raise HTTPException(status_code=400, detail="分类不存在")
    
    slug = title.lower().replace(" ", "-") + "-" + str(uuid.uuid4())[:8]
    
    comic = Comic(
        title=title,
        slug=slug,
        author=author,
        category_id=category_id,
        description=description,
        cover_url=cover_url,
        banner_url=banner_url,
        tags=json.loads(tags) if tags else None,
        free_chapters_count=free_chapters_count,
        is_featured=is_featured,
        audit_status=AuditStatus.PENDING
    )
    db.add(comic)
    db.commit()
    db.refresh(comic)
    
    return {"id": comic.id, "message": "创建成功"}


@router.put("/{comic_id}")
def update_comic(
    comic_id: int,
    title: Optional[str] = None,
    author: Optional[str] = None,
    category_id: Optional[int] = None,
    description: Optional[str] = None,
    cover_url: Optional[str] = None,
    banner_url: Optional[str] = None,
    tags: Optional[str] = None,
    free_chapters_count: Optional[int] = None,
    is_featured: Optional[bool] = None,
    status: Optional[ComicStatus] = None,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    if not has_permission(admin, "comic:edit", db):
        raise HTTPException(status_code=403, detail="权限不足")
    
    comic = db.query(Comic).filter(Comic.id == comic_id).first()
    if not comic:
        raise HTTPException(status_code=404, detail="漫画不存在")
    
    if title:
        comic.title = title
    if author:
        comic.author = author
    if category_id is not None:
        category = db.query(Category).filter(Category.id == category_id).first()
        if not category and category_id != 0:
            raise HTTPException(status_code=400, detail="分类不存在")
        comic.category_id = category_id if category_id != 0 else None
    if description:
        comic.description = description
    if cover_url:
        comic.cover_url = cover_url
    if banner_url:
        comic.banner_url = banner_url
    if tags:
        comic.tags = json.loads(tags)
    if free_chapters_count is not None:
        comic.free_chapters_count = free_chapters_count
    if is_featured is not None:
        comic.is_featured = is_featured
    if status:
        comic.status = status
    
    db.commit()
    
    return {"message": "更新成功"}


@router.delete("/{comic_id}")
def delete_comic(
    comic_id: int,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    if not has_permission(admin, "comic:delete", db):
        raise HTTPException(status_code=403, detail="权限不足")
    
    comic = db.query(Comic).filter(Comic.id == comic_id).first()
    if not comic:
        raise HTTPException(status_code=404, detail="漫画不存在")
    
    db.delete(comic)
    db.commit()
    
    return {"message": "删除成功"}


@router.post("/{comic_id}/audit")
def audit_comic(
    comic_id: int,
    action: str,
    reason: Optional[str] = None,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    if not has_permission(admin, "comic:audit", db):
        raise HTTPException(status_code=403, detail="权限不足")
    
    comic = db.query(Comic).filter(Comic.id == comic_id).first()
    if not comic:
        raise HTTPException(status_code=404, detail="漫画不存在")
    
    if action == "approve":
        comic.audit_status = AuditStatus.APPROVED
    elif action == "reject":
        comic.audit_status = AuditStatus.REJECTED
    else:
        raise HTTPException(status_code=400, detail="无效的操作")
    
    log = AuditLog(
        admin_id=admin.id,
        comic_id=comic_id,
        action=action,
        reason=reason
    )
    db.add(log)
    db.commit()
    
    return {"message": "审核完成"}


@router.post("/{comic_id}/chapters")
def create_chapter(
    comic_id: int,
    title: str,
    chapter_number: int,
    image_urls: str,
    is_vip_only: bool = False,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    if not has_permission(admin, "chapter:create", db):
        raise HTTPException(status_code=403, detail="权限不足")
    
    comic = db.query(Comic).filter(Comic.id == comic_id).first()
    if not comic:
        raise HTTPException(status_code=404, detail="漫画不存在")
    
    existing = db.query(Chapter).filter(
        Chapter.comic_id == comic_id,
        Chapter.chapter_number == chapter_number
    ).first()
    
    if existing:
        raise HTTPException(status_code=400, detail="章节号已存在")
    
    chapter = Chapter(
        comic_id=comic_id,
        title=title,
        chapter_number=chapter_number,
        image_urls=json.loads(image_urls),
        points_required=0,
        is_vip_only=is_vip_only
    )
    db.add(chapter)
    db.commit()
    db.refresh(chapter)
    
    return {"id": chapter.id, "message": "创建成功"}


@router.put("/chapters/{chapter_id}")
def update_chapter(
    chapter_id: int,
    title: Optional[str] = None,
    image_urls: Optional[str] = None,
    is_vip_only: Optional[bool] = None,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    if not has_permission(admin, "chapter:edit", db):
        raise HTTPException(status_code=403, detail="权限不足")
    
    chapter = db.query(Chapter).filter(Chapter.id == chapter_id).first()
    if not chapter:
        raise HTTPException(status_code=404, detail="章节不存在")
    
    if title:
        chapter.title = title
    if image_urls:
        chapter.image_urls = json.loads(image_urls)
    if is_vip_only is not None:
        chapter.is_vip_only = is_vip_only
    
    db.commit()
    
    return {"message": "更新成功"}


@router.delete("/chapters/{chapter_id}")
def delete_chapter(
    chapter_id: int,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    if not has_permission(admin, "chapter:delete", db):
        raise HTTPException(status_code=403, detail="权限不足")
    
    chapter = db.query(Chapter).filter(Chapter.id == chapter_id).first()
    if not chapter:
        raise HTTPException(status_code=404, detail="章节不存在")
    
    db.delete(chapter)
    db.commit()
    
    return {"message": "删除成功"}
