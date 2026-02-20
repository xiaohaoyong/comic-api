from pydantic import BaseModel, EmailStr, Field, validator
from typing import Optional, List
from datetime import datetime
from enum import Enum


class UserRole(str, Enum):
    USER = "user"
    VIP = "vip"


class VIPCardType(str, Enum):
    YEARLY = "yearly"
    QUARTERLY = "quarterly"
    MONTHLY = "monthly"
    TRIAL = "trial"


class ComicStatus(str, Enum):
    ONGOING = "ongoing"
    COMPLETED = "completed"


class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class TokenPayload(BaseModel):
    sub: int
    exp: datetime
    type: str


class UserRegister(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=100)

    @validator('username')
    def username_alphanumeric(cls, v):
        if not v.replace('_', '').isalnum():
            raise ValueError('用户名只能包含字母、数字和下划线')
        return v


class UserLogin(BaseModel):
    login: str = Field(..., description="用户名或邮箱")
    password: str


class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    email_verified: bool
    points: int
    is_vip: bool
    vip_expire_time: Optional[datetime]
    avatar_url: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


class UserUpdate(BaseModel):
    username: Optional[str] = Field(None, min_length=3, max_length=50)
    avatar_url: Optional[str]


class PointsRecordResponse(BaseModel):
    id: int
    change_amount: int
    balance_after: int
    type: str
    description: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


class VIPActivate(BaseModel):
    card_number: str = Field(..., min_length=16, max_length=20)


class EmailVerify(BaseModel):
    email: EmailStr
    code: str = Field(..., min_length=6, max_length=6)


class PasswordReset(BaseModel):
    email: EmailStr
    code: str = Field(..., min_length=6, max_length=6)
    new_password: str = Field(..., min_length=6, max_length=100)


class SendEmailCode(BaseModel):
    email: EmailStr
    type: str = Field(..., pattern="^(verify|reset|change_email)$")


class ChangePassword(BaseModel):
    old_password: str = Field(..., min_length=6, max_length=100)
    new_password: str = Field(..., min_length=8, max_length=32)


class ChangeEmail(BaseModel):
    new_email: EmailStr
    code: str = Field(..., min_length=6, max_length=6)


class ComicResponse(BaseModel):
    id: int
    title: str
    slug: str
    cover_url: Optional[str]
    description: Optional[str]
    author: Optional[str]
    category: Optional[str]
    category_id: Optional[int] = None
    tags: Optional[List[str]]
    status: ComicStatus
    free_chapters_count: int
    total_views: int
    rating: float
    rating_count: int = 0
    is_featured: bool
    chapter_count: int = 0
    is_favorite: bool = False
    created_at: datetime

    class Config:
        from_attributes = True


class ComicListResponse(BaseModel):
    items: List[ComicResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class ChapterResponse(BaseModel):
    id: int
    chapter_number: int
    title: str
    points_required: int
    is_vip_only: bool
    is_free: bool
    can_read: bool
    is_unlocked: bool = False
    created_at: datetime

    class Config:
        from_attributes = True


class ChapterDetailResponse(BaseModel):
    id: int
    comic_id: int
    chapter_number: int
    title: str
    points_required: int
    is_vip_only: bool
    image_urls: List[str]
    prev_chapter_id: Optional[int]
    next_chapter_id: Optional[int]

    class Config:
        from_attributes = True


class ChapterAccessResponse(BaseModel):
    can_read: bool
    reason: Optional[str] = None
    points_needed: Optional[int] = None
    user_points: Optional[int] = None
    vip_can_read: Optional[bool] = None


class ReadingProgress(BaseModel):
    chapter_id: int
    progress_percent: int = Field(..., ge=0, le=100)


class FavoriteResponse(BaseModel):
    id: int
    comic_id: int
    created_at: datetime

    class Config:
        from_attributes = True


class PaginatedResponse(BaseModel):
    items: List
    total: int
    page: int
    page_size: int
    total_pages: int
