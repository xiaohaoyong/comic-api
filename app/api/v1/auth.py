from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session
from datetime import datetime
from app.database import get_db
from app.models import User, PointsRecord, SystemConfig
from app.schemas import (
    UserRegister, UserLogin, UserResponse, Token,
    EmailVerify, PasswordReset, SendEmailCode, UserUpdate
)
from app.utils import (
    get_password_hash, verify_password, create_access_token,
    create_refresh_token, get_current_user, send_verification_code, verify_code,
    check_login_attempts, record_login_failure, reset_login_attempts,
    get_client_ip, validate_password_strength
)

router = APIRouter(prefix="/auth", tags=["认证"])


def get_initial_points(db: Session) -> int:
    config = db.query(SystemConfig).filter(SystemConfig.key == "points_initial").first()
    if config:
        try:
            return int(config.value)
        except:
            pass
    return 100


@router.post("/register", response_model=UserResponse)
def register(data: UserRegister, db: Session = Depends(get_db)):
    valid, msg = validate_password_strength(data.password)
    if not valid:
        raise HTTPException(status_code=400, detail=msg)
    
    if not data.username[0].isalpha():
        raise HTTPException(status_code=400, detail="用户名首字符必须为字母")
    
    if not data.username.replace('_', '').isalnum():
        raise HTTPException(status_code=400, detail="用户名只能包含字母、数字和下划线")
    
    existing = db.query(User).filter(
        (User.username == data.username) | (User.email == data.email)
    ).first()
    
    if existing:
        if existing.username == data.username:
            raise HTTPException(status_code=400, detail="用户名已存在")
        raise HTTPException(status_code=400, detail="邮箱已存在")
    
    initial_points = get_initial_points(db)
    
    user = User(
        username=data.username,
        email=data.email,
        password_hash=get_password_hash(data.password),
        email_verified=False,
        points=initial_points
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    
    if initial_points > 0:
        points_record = PointsRecord(
            user_id=user.id,
            change_amount=initial_points,
            balance_after=initial_points,
            type="register",
            description="注册赠送积分"
        )
        db.add(points_record)
        db.commit()
    
    return UserResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        email_verified=user.email_verified,
        points=user.points,
        is_vip=user.is_vip,
        vip_expire_time=user.vip_expire_time,
        avatar_url=user.avatar_url,
        created_at=user.created_at
    )


@router.post("/login", response_model=Token)
def login(data: UserLogin, request: Request, db: Session = Depends(get_db)):
    ip_address = get_client_ip(request)
    
    can_login, locked_until = check_login_attempts(data.login, db)
    if not can_login:
        remaining = locked_until - datetime.utcnow()
        minutes = int(remaining.total_seconds() / 60) + 1
        raise HTTPException(
            status_code=403, 
            detail=f"账号已被锁定，请{minutes}分钟后再试"
        )
    
    user = db.query(User).filter(
        (User.username == data.login) | (User.email == data.login)
    ).first()
    
    if not user or not verify_password(data.password, user.password_hash):
        attempts, is_locked = record_login_failure(data.login, ip_address, db)
        if is_locked:
            raise HTTPException(
                status_code=403,
                detail="登录失败次数过多，账号已被锁定30分钟"
            )
        remaining = 5 - attempts
        raise HTTPException(
            status_code=401, 
            detail=f"用户名或密码错误，还剩{remaining}次尝试机会"
        )
    
    if not user.is_active:
        raise HTTPException(status_code=403, detail="账号已被禁用")
    
    reset_login_attempts(data.login, db)
    
    return Token(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id)
    )


@router.post("/logout")
def logout(user: User = Depends(get_current_user)):
    return {"message": "登出成功"}


@router.post("/refresh", response_model=Token)
def refresh_token(user: User = Depends(get_current_user)):
    return Token(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id)
    )


@router.post("/send-verify-email")
async def send_verify_email(
    data: SendEmailCode,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if data.type == "verify":
        if user.email_verified:
            raise HTTPException(status_code=400, detail="邮箱已验证")
        if user.email != data.email:
            raise HTTPException(status_code=400, detail="邮箱不匹配")
    elif data.type == "reset":
        existing = db.query(User).filter(User.email == data.email).first()
        if not existing:
            raise HTTPException(status_code=404, detail="邮箱未注册")
    elif data.type == "change_email":
        existing = db.query(User).filter(User.email == data.email).first()
        if existing:
            raise HTTPException(status_code=400, detail="该邮箱已被使用")
    
    await send_verification_code(data.email, data.type)
    return {"message": "验证码已发送"}


@router.post("/verify-email")
def verify_email(
    data: EmailVerify,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if user.email != data.email:
        raise HTTPException(status_code=400, detail="邮箱不匹配")
    
    if not verify_code(data.email, data.code, "verify"):
        raise HTTPException(status_code=400, detail="验证码错误或已过期")
    
    user.email_verified = True
    db.commit()
    
    return {"message": "邮箱验证成功"}


@router.post("/reset-password")
def reset_password(data: PasswordReset, db: Session = Depends(get_db)):
    valid, msg = validate_password_strength(data.new_password)
    if not valid:
        raise HTTPException(status_code=400, detail=msg)
    
    user = db.query(User).filter(User.email == data.email).first()
    if not user:
        raise HTTPException(status_code=404, detail="邮箱未注册")
    
    if not verify_code(data.email, data.code, "reset"):
        raise HTTPException(status_code=400, detail="验证码错误或已过期")
    
    user.password_hash = get_password_hash(data.new_password)
    db.commit()
    
    return {"message": "密码重置成功"}
