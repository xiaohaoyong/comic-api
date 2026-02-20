from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from datetime import datetime
from typing import Optional
from app.database import get_db
from app.models import (
    Chapter, Comic, User, UserUnlockedChapter, ReadingHistory,
    PointsRecord, AuditStatus, SystemConfig
)
from app.schemas import (
    ChapterDetailResponse, ChapterAccessResponse, ReadingProgress,
    PaginatedResponse
)
from app.utils import get_current_user, get_current_user_optional

router = APIRouter(prefix="/chapters", tags=["章节"])


def get_points_per_chapter(db: Session) -> int:
    config = db.query(SystemConfig).filter(SystemConfig.key == "points_read_chapter").first()
    if config:
        try:
            return int(config.value)
        except ValueError:
            return 5
    return 5


@router.get("/{chapter_id}/access", response_model=ChapterAccessResponse)
def check_access(
    chapter_id: int,
    user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db)
):
    chapter = db.query(Chapter).filter(Chapter.id == chapter_id).first()
    if not chapter:
        raise HTTPException(status_code=404, detail="章节不存在")
    
    comic = db.query(Comic).filter(Comic.id == chapter.comic_id).first()
    if not comic or comic.audit_status != AuditStatus.APPROVED:
        raise HTTPException(status_code=404, detail="漫画不存在")
    
    is_free = chapter.chapter_number <= comic.free_chapters_count
    
    if is_free:
        return ChapterAccessResponse(can_read=True)
    
    if user:
        if user.is_vip:
            return ChapterAccessResponse(can_read=True)
        
        unlocked = db.query(UserUnlockedChapter).filter(
            UserUnlockedChapter.user_id == user.id,
            UserUnlockedChapter.chapter_id == chapter_id
        ).first()
        
        if unlocked:
            return ChapterAccessResponse(can_read=True)
        
        points_needed = get_points_per_chapter(db)
        return ChapterAccessResponse(
            can_read=False,
            reason="points_required",
            points_needed=points_needed,
            user_points=user.points,
            vip_can_read=True
        )
    
    return ChapterAccessResponse(
        can_read=False,
        reason="login_required",
        vip_can_read=True
    )


@router.get("/{chapter_id}", response_model=ChapterDetailResponse)
def get_chapter(
    chapter_id: int,
    user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db)
):
    chapter = db.query(Chapter).filter(Chapter.id == chapter_id).first()
    if not chapter:
        raise HTTPException(status_code=404, detail="章节不存在")
    
    comic = db.query(Comic).filter(Comic.id == chapter.comic_id).first()
    if not comic or comic.audit_status != AuditStatus.APPROVED:
        raise HTTPException(status_code=404, detail="漫画不存在")
    
    is_free = chapter.chapter_number <= comic.free_chapters_count
    can_read = is_free
    
    if user:
        if user.is_vip:
            can_read = True
        else:
            unlocked = db.query(UserUnlockedChapter).filter(
                UserUnlockedChapter.user_id == user.id,
                UserUnlockedChapter.chapter_id == chapter_id
            ).first()
            if unlocked:
                can_read = True
    
    if not can_read:
        raise HTTPException(status_code=403, detail="无权阅读此章节")
    
    chapter.view_count += 1
    comic.total_views += 1
    db.commit()
    
    prev_chapter = db.query(Chapter).filter(
        Chapter.comic_id == chapter.comic_id,
        Chapter.chapter_number == chapter.chapter_number - 1
    ).first()
    
    next_chapter = db.query(Chapter).filter(
        Chapter.comic_id == chapter.comic_id,
        Chapter.chapter_number == chapter.chapter_number + 1
    ).first()
    
    return ChapterDetailResponse(
        id=chapter.id,
        comic_id=chapter.comic_id,
        chapter_number=chapter.chapter_number,
        title=chapter.title,
        points_required=get_points_per_chapter(db),
        is_vip_only=chapter.is_vip_only,
        image_urls=chapter.image_urls or [],
        prev_chapter_id=prev_chapter.id if prev_chapter else None,
        next_chapter_id=next_chapter.id if next_chapter else None
    )


@router.post("/{chapter_id}/unlock")
def unlock_chapter(
    chapter_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    chapter = db.query(Chapter).filter(Chapter.id == chapter_id).first()
    if not chapter:
        raise HTTPException(status_code=404, detail="章节不存在")
    
    comic = db.query(Comic).filter(Comic.id == chapter.comic_id).first()
    if not comic:
        raise HTTPException(status_code=404, detail="漫画不存在")
    
    is_free = chapter.chapter_number <= comic.free_chapters_count
    if is_free:
        raise HTTPException(status_code=400, detail="免费章节无需解锁")
    
    if user.is_vip:
        raise HTTPException(status_code=400, detail="VIP用户无需解锁")
    
    existing = db.query(UserUnlockedChapter).filter(
        UserUnlockedChapter.user_id == user.id,
        UserUnlockedChapter.chapter_id == chapter_id
    ).first()
    
    if existing:
        raise HTTPException(status_code=400, detail="已解锁此章节")
    
    points_required = get_points_per_chapter(db)
    
    if user.points < points_required:
        raise HTTPException(status_code=400, detail="积分不足")
    
    user.points -= points_required
    
    unlocked = UserUnlockedChapter(
        user_id=user.id,
        chapter_id=chapter_id,
        points_spent=points_required
    )
    db.add(unlocked)
    
    record = PointsRecord(
        user_id=user.id,
        change_amount=-points_required,
        balance_after=user.points,
        type="unlock_chapter",
        related_id=chapter_id,
        description=f"解锁章节: {comic.title} 第{chapter.chapter_number}话"
    )
    db.add(record)
    
    db.commit()
    
    return {
        "message": "解锁成功",
        "points_spent": points_required,
        "remaining_points": user.points
    }


@router.post("/{chapter_id}/progress")
def save_progress(
    chapter_id: int,
    data: ReadingProgress,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    chapter = db.query(Chapter).filter(Chapter.id == chapter_id).first()
    if not chapter:
        raise HTTPException(status_code=404, detail="章节不存在")
    
    history = db.query(ReadingHistory).filter(
        ReadingHistory.user_id == user.id,
        ReadingHistory.comic_id == chapter.comic_id
    ).first()
    
    if history:
        history.chapter_id = chapter_id
        history.progress_percent = data.progress_percent
        history.last_read_at = datetime.utcnow()
    else:
        history = ReadingHistory(
            user_id=user.id,
            comic_id=chapter.comic_id,
            chapter_id=chapter_id,
            progress_percent=data.progress_percent
        )
        db.add(history)
    
    db.commit()
    
    return {"message": "进度保存成功"}
