from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey, Enum as SQLEnum, JSON, DECIMAL, Index, UniqueConstraint
from sqlalchemy.orm import relationship
from datetime import datetime
import enum
from ..database import Base


class UserRole(str, enum.Enum):
    USER = "user"
    VIP = "vip"


class VIPCardType(str, enum.Enum):
    YEARLY = "yearly"
    QUARTERLY = "quarterly"
    MONTHLY = "monthly"
    TRIAL = "trial"


class VIPCardStatus(str, enum.Enum):
    UNUSED = "unused"
    USED = "used"
    EXPIRED = "expired"


class ComicStatus(str, enum.Enum):
    ONGOING = "ongoing"
    COMPLETED = "completed"


class AuditStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    email_verified = Column(Boolean, default=False)
    password_hash = Column(String(255), nullable=False)
    points = Column(Integer, default=0)
    vip_expire_time = Column(DateTime, nullable=True)
    avatar_url = Column(String(500), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    favorites = relationship("Favorite", back_populates="user", cascade="all, delete-orphan")
    reading_history = relationship("ReadingHistory", back_populates="user", cascade="all, delete-orphan")
    unlocked_chapters = relationship("UserUnlockedChapter", back_populates="user", cascade="all, delete-orphan")
    points_records = relationship("PointsRecord", back_populates="user", cascade="all, delete-orphan")
    ratings = relationship("Rating", back_populates="user", cascade="all, delete-orphan")

    @property
    def is_vip(self) -> bool:
        if self.vip_expire_time is None:
            return False
        return self.vip_expire_time > datetime.utcnow()


class VIPCard(Base):
    __tablename__ = "vip_cards"

    id = Column(Integer, primary_key=True, index=True)
    card_number = Column(String(64), unique=True, index=True, nullable=False)
    card_type = Column(SQLEnum(VIPCardType), nullable=False)
    duration_days = Column(Integer, nullable=False)
    status = Column(SQLEnum(VIPCardStatus), default=VIPCardStatus.UNUSED)
    used_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    used_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class PointsRecord(Base):
    __tablename__ = "points_records"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    change_amount = Column(Integer, nullable=False)
    balance_after = Column(Integer, nullable=False)
    type = Column(String(50), nullable=False)
    related_id = Column(Integer, nullable=True)
    description = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    user = relationship("User", back_populates="points_records")


class Comic(Base):
    __tablename__ = "comics"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False, index=True)
    slug = Column(String(250), unique=True, index=True)
    cover_url = Column(String(500), nullable=True)
    banner_url = Column(String(500), nullable=True)
    description = Column(Text, nullable=True)
    author = Column(String(100), nullable=True)
    tags = Column(JSON, nullable=True)
    status = Column(SQLEnum(ComicStatus), default=ComicStatus.ONGOING)
    audit_status = Column(SQLEnum(AuditStatus), default=AuditStatus.PENDING)
    free_chapters_count = Column(Integer, default=3)
    total_views = Column(Integer, default=0)
    rating = Column(DECIMAL(3, 2), default=0)
    rating_count = Column(Integer, default=0)
    is_featured = Column(Boolean, default=False)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    chapters = relationship("Chapter", back_populates="comic", cascade="all, delete-orphan")
    favorites = relationship("Favorite", back_populates="comic", cascade="all, delete-orphan")
    ratings = relationship("Rating", back_populates="comic", cascade="all, delete-orphan")
    category_rel = relationship("Category", back_populates="comics")


class Chapter(Base):
    __tablename__ = "chapters"

    id = Column(Integer, primary_key=True, index=True)
    comic_id = Column(Integer, ForeignKey("comics.id"), nullable=False)
    chapter_number = Column(Integer, nullable=False)
    title = Column(String(200), nullable=False)
    points_required = Column(Integer, default=0)
    is_vip_only = Column(Boolean, default=False)
    image_urls = Column(JSON, nullable=True)
    view_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

    comic = relationship("Comic", back_populates="chapters")

    __table_args__ = (
        Index('idx_comic_chapter', 'comic_id', 'chapter_number'),
    )


class UserUnlockedChapter(Base):
    __tablename__ = "user_unlocked_chapters"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    chapter_id = Column(Integer, ForeignKey("chapters.id"), nullable=False)
    points_spent = Column(Integer, nullable=False)
    unlocked_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="unlocked_chapters")

    __table_args__ = (
        UniqueConstraint('user_id', 'chapter_id', name='uq_user_chapter'),
    )


class ReadingHistory(Base):
    __tablename__ = "user_reading_history"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    comic_id = Column(Integer, ForeignKey("comics.id"), nullable=False)
    chapter_id = Column(Integer, ForeignKey("chapters.id"), nullable=True)
    progress_percent = Column(Integer, default=0)
    last_read_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", back_populates="reading_history")
    comic = relationship("Comic")

    __table_args__ = (
        UniqueConstraint('user_id', 'comic_id', name='uq_user_comic_history'),
    )


class Favorite(Base):
    __tablename__ = "favorites"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    comic_id = Column(Integer, ForeignKey("comics.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="favorites")
    comic = relationship("Comic", back_populates="favorites")

    __table_args__ = (
        UniqueConstraint('user_id', 'comic_id', name='uq_user_comic_favorite'),
    )


class AdminRole(str, enum.Enum):
    SUPER_ADMIN = "super_admin"
    OPERATOR = "operator"
    CONTENT_ADMIN = "content_admin"
    SUPPORT = "support"


class AdminUser(Base):
    __tablename__ = "admin_users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role_id = Column(Integer, ForeignKey("admin_roles.id"), nullable=True)
    is_active = Column(Boolean, default=True)
    last_login = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    role_rel = relationship("AdminRole", back_populates="admins")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    admin_id = Column(Integer, ForeignKey("admin_users.id"), nullable=False)
    comic_id = Column(Integer, ForeignKey("comics.id"), nullable=True)
    action = Column(String(50), nullable=False)
    reason = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
