from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import FAQ

router = APIRouter(prefix="/faq", tags=["帮助中心"])


@router.get("")
def list_faq(db: Session = Depends(get_db)):
    faqs = db.query(FAQ).filter(
        FAQ.is_active == True
    ).order_by(FAQ.sort_order, FAQ.created_at).all()
    
    return [{
        "id": f.id,
        "question": f.question,
        "answer": f.answer,
        "category": f.category
    } for f in faqs]
