from sqlalchemy import Column, Integer, SmallInteger, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from datetime import datetime
from ..database import Base


class Rating(Base):
    __tablename__ = "ratings"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    comic_id = Column(Integer, ForeignKey("comics.id"), nullable=False)
    score = Column(SmallInteger, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", back_populates="ratings")
    comic = relationship("Comic", back_populates="ratings")

    __table_args__ = (
        UniqueConstraint('user_id', 'comic_id', name='uq_user_comic_rating'),
    )
