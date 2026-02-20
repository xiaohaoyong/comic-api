from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List
from app.database import get_db
from app.models import User, Favorite, Comic, ReadingHistory, AuditStatus
from app.schemas import ComicResponse, PaginatedResponse
from app.utils import get_current_user

router = APIRouter(prefix="/user", tags=["用户数据"])


@router.get("/favorites", response_model=PaginatedResponse)
def get_favorites(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    query = db.query(Favorite).filter(Favorite.user_id == user.id)
    total = query.count()
    
    favorites = query.order_by(Favorite.created_at.desc()) \
        .offset((page - 1) * page_size) \
        .limit(page_size) \
        .all()
    
    comic_ids = [f.comic_id for f in favorites]
    comics = db.query(Comic).filter(Comic.id.in_(comic_ids)).all()
    comic_map = {c.id: c for c in comics}
    
    items = []
    for f in favorites:
        comic = comic_map.get(f.comic_id)
        if comic:
            items.append(ComicResponse(
                id=comic.id,
                title=comic.title,
                slug=comic.slug,
                cover_url=comic.cover_url,
                description=comic.description,
                author=comic.author,
                category=comic.category_rel.name if comic.category_rel else None,
                category_id=comic.category_id,
                tags=comic.tags,
                status=comic.status,
                free_chapters_count=comic.free_chapters_count,
                total_views=comic.total_views,
                rating=comic.rating,
                is_featured=comic.is_featured,
                chapter_count=len(comic.chapters),
                is_favorite=True,
                created_at=comic.created_at
            ))
    
    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=(total + page_size - 1) // page_size
    )


@router.get("/history", response_model=PaginatedResponse)
def get_history(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    query = db.query(ReadingHistory).filter(ReadingHistory.user_id == user.id)
    total = query.count()
    
    histories = query.order_by(ReadingHistory.last_read_at.desc()) \
        .offset((page - 1) * page_size) \
        .limit(page_size) \
        .all()
    
    comic_ids = [h.comic_id for h in histories]
    comics = db.query(Comic).filter(Comic.id.in_(comic_ids)).all()
    comic_map = {c.id: c for c in comics}
    
    items = []
    for h in histories:
        comic = comic_map.get(h.comic_id)
        if comic:
            items.append({
                "comic": ComicResponse(
                    id=comic.id,
                    title=comic.title,
                    slug=comic.slug,
                    cover_url=comic.cover_url,
                    description=comic.description,
                    author=comic.author,
                    category=comic.category_rel.name if comic.category_rel else None,
                    category_id=comic.category_id,
                    tags=comic.tags,
                    status=comic.status,
                    free_chapters_count=comic.free_chapters_count,
                    total_views=comic.total_views,
                    rating=comic.rating,
                    is_featured=comic.is_featured,
                    chapter_count=len(comic.chapters),
                    is_favorite=True,
                    created_at=comic.created_at
                ),
                "last_chapter_id": h.chapter_id,
                "progress_percent": h.progress_percent,
                "last_read_at": h.last_read_at
            })
    
    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=(total + page_size - 1) // page_size
    )


@router.delete("/history")
def clear_history(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    db.query(ReadingHistory).filter(ReadingHistory.user_id == user.id).delete()
    db.commit()
    
    return {"message": "阅读历史已清空"}
