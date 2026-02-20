from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Optional, List
from datetime import datetime
from app.database import get_db
from app.models import (
    Comic, Chapter, User, Favorite, ReadingHistory,
    UserUnlockedChapter, ComicStatus, AuditStatus, Category, Rating, SystemConfig
)
from app.schemas import (
    ComicResponse, ComicListResponse, ChapterResponse,
    ChapterDetailResponse, ChapterAccessResponse, ReadingProgress,
    FavoriteResponse, PaginatedResponse
)
from app.utils import get_current_user, get_current_user_optional, format_datetime

router = APIRouter(prefix="/comics", tags=["漫画"])


def get_points_per_chapter(db: Session) -> int:
    config = db.query(SystemConfig).filter(SystemConfig.key == "points_read_chapter").first()
    if config:
        try:
            return int(config.value)
        except ValueError:
            return 5
    return 5


def comic_to_response(comic: Comic, user: Optional[User] = None) -> dict:
    is_favorite = False
    if user:
        is_favorite = any(f.comic_id == comic.id for f in user.favorites)
    
    return {
        "id": comic.id,
        "title": comic.title,
        "slug": comic.slug,
        "cover_url": comic.cover_url,
        "description": comic.description,
        "author": comic.author,
        "category": comic.category_rel.name if comic.category_rel else None,
        "category_id": comic.category_id,
        "tags": comic.tags,
        "status": comic.status.value if comic.status else None,
        "free_chapters_count": comic.free_chapters_count,
        "total_views": comic.total_views,
        "rating": comic.rating,
        "rating_count": comic.rating_count,
        "is_featured": comic.is_featured,
        "chapter_count": len(comic.chapters),
        "is_favorite": is_favorite,
        "created_at": format_datetime(comic.created_at)
    }


@router.get("/categories")
def get_categories(db: Session = Depends(get_db)):
    categories = db.query(Category).filter(
        Category.is_active == True
    ).order_by(Category.sort_order).all()
    
    return [{
        "id": c.id,
        "name": c.name,
        "slug": c.slug,
        "comic_count": len(c.comics) if hasattr(c, 'comics') else 0
    } for c in categories]


@router.get("", response_model=ComicListResponse)
def list_comics(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    category_id: Optional[int] = None,
    category_slug: Optional[str] = None,
    status: Optional[ComicStatus] = None,
    keyword: Optional[str] = None,
    sort: str = Query("latest", pattern="^(latest|popular|rating)$"),
    user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db)
):
    query = db.query(Comic).filter(
        Comic.audit_status == AuditStatus.APPROVED
    )
    
    if category_id:
        query = query.filter(Comic.category_id == category_id)
    elif category_slug:
        category = db.query(Category).filter(Category.slug == category_slug).first()
        if category:
            query = query.filter(Comic.category_id == category.id)
    
    if status:
        query = query.filter(Comic.status == status)
    
    if keyword:
        query = query.filter(
            Comic.title.contains(keyword) | Comic.author.contains(keyword)
        )
    
    if sort == "popular":
        query = query.order_by(Comic.total_views.desc())
    elif sort == "rating":
        query = query.order_by(Comic.rating.desc())
    else:
        query = query.order_by(Comic.updated_at.desc())
    
    total = query.count()
    comics = query.offset((page - 1) * page_size).limit(page_size).all()
    
    return ComicListResponse(
        items=[comic_to_response(c, user) for c in comics],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=(total + page_size - 1) // page_size
    )


@router.get("/featured", response_model=List[ComicResponse])
def get_featured(
    limit: int = Query(10, ge=1, le=20),
    user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db)
):
    comics = db.query(Comic).filter(
        Comic.audit_status == AuditStatus.APPROVED,
        Comic.is_featured == True
    ).order_by(Comic.updated_at.desc()).limit(limit).all()
    
    return [comic_to_response(c, user) for c in comics]


@router.get("/{comic_id}", response_model=ComicResponse)
def get_comic(
    comic_id: int,
    user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db)
):
    comic = db.query(Comic).filter(
        Comic.id == comic_id,
        Comic.audit_status == AuditStatus.APPROVED
    ).first()
    
    if not comic:
        raise HTTPException(status_code=404, detail="漫画不存在")
    
    return comic_to_response(comic, user)


@router.get("/{comic_id}/chapters", response_model=List[ChapterResponse])
def get_chapters(
    comic_id: int,
    user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db)
):
    comic = db.query(Comic).filter(
        Comic.id == comic_id,
        Comic.audit_status == AuditStatus.APPROVED
    ).first()
    
    if not comic:
        raise HTTPException(status_code=404, detail="漫画不存在")
    
    chapters = db.query(Chapter).filter(
        Chapter.comic_id == comic_id
    ).order_by(Chapter.chapter_number).all()
    
    unlocked_ids = set()
    if user:
        unlocked_ids = {
            uc.chapter_id for uc in user.unlocked_chapters
        }
    
    points_per_chapter = get_points_per_chapter(db)
    result = []
    for i, ch in enumerate(chapters):
        is_free = (i + 1) <= comic.free_chapters_count
        can_read = is_free or (user and user.is_vip) or ch.id in unlocked_ids
        
        result.append({
            "id": ch.id,
            "chapter_number": ch.chapter_number,
            "title": ch.title,
            "points_required": points_per_chapter,
            "is_vip_only": ch.is_vip_only,
            "is_free": is_free,
            "can_read": can_read,
            "is_unlocked": ch.id in unlocked_ids,
            "created_at": format_datetime(ch.created_at)
        })
    
    return result


@router.post("/{comic_id}/favorite", response_model=FavoriteResponse)
def add_favorite(
    comic_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    comic = db.query(Comic).filter(Comic.id == comic_id).first()
    if not comic:
        raise HTTPException(status_code=404, detail="漫画不存在")
    
    existing = db.query(Favorite).filter(
        Favorite.user_id == user.id,
        Favorite.comic_id == comic_id
    ).first()
    
    if existing:
        raise HTTPException(status_code=400, detail="已收藏")
    
    favorite = Favorite(user_id=user.id, comic_id=comic_id)
    db.add(favorite)
    db.commit()
    db.refresh(favorite)
    
    return {
        "id": favorite.id,
        "comic_id": comic_id,
        "created_at": format_datetime(favorite.created_at)
    }


@router.delete("/{comic_id}/favorite")
def remove_favorite(
    comic_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    favorite = db.query(Favorite).filter(
        Favorite.user_id == user.id,
        Favorite.comic_id == comic_id
    ).first()
    
    if not favorite:
        raise HTTPException(status_code=404, detail="未收藏")
    
    db.delete(favorite)
    db.commit()
    
    return {"message": "取消收藏成功"}


@router.post("/{comic_id}/rating")
def rate_comic(
    comic_id: int,
    score: int = Query(..., ge=1, le=5),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    comic = db.query(Comic).filter(
        Comic.id == comic_id,
        Comic.audit_status == AuditStatus.APPROVED
    ).first()
    
    if not comic:
        raise HTTPException(status_code=404, detail="漫画不存在")
    
    existing = db.query(Rating).filter(
        Rating.user_id == user.id,
        Rating.comic_id == comic_id
    ).first()
    
    if existing:
        old_score = existing.score
        existing.score = score
        existing.updated_at = datetime.utcnow()
        
        total_score = comic.rating * comic.rating_count - old_score + score
        comic.rating = round(total_score / comic.rating_count, 1)
    else:
        rating = Rating(
            user_id=user.id,
            comic_id=comic_id,
            score=score
        )
        db.add(rating)
        
        total_score = comic.rating * comic.rating_count + score
        comic.rating_count += 1
        comic.rating = round(total_score / comic.rating_count, 1)
    
    db.commit()
    
    return {
        "message": "评分成功",
        "rating": comic.rating,
        "rating_count": comic.rating_count
    }


@router.get("/{comic_id}/my-rating")
def get_my_rating(
    comic_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    rating = db.query(Rating).filter(
        Rating.user_id == user.id,
        Rating.comic_id == comic_id
    ).first()
    
    return {
        "rated": rating is not None,
        "score": rating.score if rating else None
    }
