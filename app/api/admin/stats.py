from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime, timedelta
from app.database import get_db
from app.models import AdminUser, User, Comic, Chapter, VIPCard, VIPCardStatus
from app.utils import get_current_admin

router = APIRouter(prefix="/stats", tags=["数据统计"])


@router.get("/overview")
def get_overview(
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    total_users = db.query(User).count()
    active_vip_users = db.query(User).filter(
        User.vip_expire_time > datetime.utcnow()
    ).count()
    
    total_comics = db.query(Comic).count()
    total_chapters = db.query(Chapter).count()
    total_views = db.query(func.sum(Comic.total_views)).scalar() or 0
    
    total_cards = db.query(VIPCard).count()
    used_cards = db.query(VIPCard).filter(VIPCard.status == VIPCardStatus.USED).count()
    
    return {
        "users": {
            "total": total_users,
            "active_vip": active_vip_users
        },
        "comics": {
            "total": total_comics,
            "total_chapters": total_chapters,
            "total_views": total_views
        },
        "vip_cards": {
            "total": total_cards,
            "used": used_cards
        }
    }


@router.get("/users")
def user_stats(
    days: int = 7,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    start_date = datetime.utcnow() - timedelta(days=days)
    
    daily_new_users = []
    for i in range(days):
        day_start = start_date + timedelta(days=i)
        day_end = day_start + timedelta(days=1)
        count = db.query(User).filter(
            User.created_at >= day_start,
            User.created_at < day_end
        ).count()
        daily_new_users.append({
            "date": day_start.strftime("%Y-%m-%d"),
            "count": count
        })
    
    return {
        "daily_new_users": daily_new_users
    }


@router.get("/comics")
def comic_stats(
    days: int = 7,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    top_viewed = db.query(Comic).order_by(Comic.total_views.desc()).limit(10).all()
    
    return {
        "top_viewed": [{
            "id": c.id,
            "title": c.title,
            "total_views": c.total_views
        } for c in top_viewed]
    }
