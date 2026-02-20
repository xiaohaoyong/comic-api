from datetime import datetime, timedelta
from typing import Optional, Tuple
from jose import jwt, JWTError
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from app.config import get_settings
from app.database import get_db
from app.models import User, AdminUser, LoginFailedAttempt

settings = get_settings()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=12)
security = HTTPBearer(auto_error=False)

EMAIL_CODE_EXPIRE_MINUTES = 10
LOGIN_MAX_ATTEMPTS = 5
LOGIN_LOCK_DURATION_MINUTES = 30


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


def validate_password_strength(password: str) -> Tuple[bool, str]:
    if len(password) < 8 or len(password) > 32:
        return False, "密码长度必须在8-32位之间"
    has_letter = any(c.isalpha() for c in password)
    has_digit = any(c.isdigit() for c in password)
    if not (has_letter and has_digit):
        return False, "密码必须包含字母和数字"
    return True, ""


def create_access_token(user_id: int, is_admin: bool = False) -> str:
    expire = datetime.utcnow() + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode = {
        "sub": str(user_id),
        "exp": expire,
        "iat": datetime.utcnow(),
        "type": "admin" if is_admin else "user"
    }
    return jwt.encode(to_encode, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(user_id: int, is_admin: bool = False) -> str:
    expire = datetime.utcnow() + timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)
    to_encode = {
        "sub": str(user_id),
        "exp": expire,
        "iat": datetime.utcnow(),
        "type": "admin_refresh" if is_admin else "user_refresh"
    }
    return jwt.encode(to_encode, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> Optional[dict]:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        return payload
    except JWTError:
        return None


def check_login_attempts(identifier: str, db: Session) -> Tuple[bool, Optional[datetime]]:
    attempt = db.query(LoginFailedAttempt).filter(
        LoginFailedAttempt.identifier == identifier
    ).first()
    
    if not attempt:
        return True, None
    
    if attempt.locked_until and attempt.locked_until > datetime.utcnow():
        return False, attempt.locked_until
    
    return True, None


def record_login_failure(identifier: str, ip_address: str, db: Session) -> Tuple[int, bool]:
    attempt = db.query(LoginFailedAttempt).filter(
        LoginFailedAttempt.identifier == identifier
    ).first()
    
    now = datetime.utcnow()
    
    if not attempt:
        attempt = LoginFailedAttempt(
            identifier=identifier,
            ip_address=ip_address,
            attempt_count=1,
            last_attempt_at=now
        )
        db.add(attempt)
        db.commit()
        return 1, False
    
    if attempt.locked_until and attempt.locked_until > now:
        return attempt.attempt_count, True
    
    attempt.attempt_count += 1
    attempt.ip_address = ip_address
    attempt.last_attempt_at = now
    
    if attempt.attempt_count >= LOGIN_MAX_ATTEMPTS:
        attempt.locked_until = now + timedelta(minutes=LOGIN_LOCK_DURATION_MINUTES)
        db.commit()
        return attempt.attempt_count, True
    
    db.commit()
    return attempt.attempt_count, False


def reset_login_attempts(identifier: str, db: Session):
    db.query(LoginFailedAttempt).filter(
        LoginFailedAttempt.identifier == identifier
    ).delete()
    db.commit()


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db)
) -> User:
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未登录",
            headers={"WWW-Authenticate": "Bearer"}
        )
    
    payload = decode_token(credentials.credentials)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="无效的Token",
            headers={"WWW-Authenticate": "Bearer"}
        )
    
    if payload.get("type") not in ("user", "user_refresh"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="无效的Token类型",
            headers={"WWW-Authenticate": "Bearer"}
        )
    
    user_id = int(payload.get("sub"))
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户不存在",
            headers={"WWW-Authenticate": "Bearer"}
        )
    
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="账号已被禁用"
        )
    
    return user


def get_current_user_optional(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db)
) -> Optional[User]:
    if not credentials:
        return None
    
    try:
        payload = decode_token(credentials.credentials)
        if not payload or payload.get("type") not in ("user", "user_refresh"):
            return None
        
        user_id = int(payload.get("sub"))
        user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
        return user
    except:
        return None


def get_current_admin(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db)
) -> AdminUser:
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未登录",
            headers={"WWW-Authenticate": "Bearer"}
        )
    
    payload = decode_token(credentials.credentials)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="无效的Token",
            headers={"WWW-Authenticate": "Bearer"}
        )
    
    if payload.get("type") not in ("admin", "admin_refresh"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="无效的管理员Token",
            headers={"WWW-Authenticate": "Bearer"}
        )
    
    admin_id = int(payload.get("sub"))
    admin = db.query(AdminUser).filter(AdminUser.id == admin_id).first()
    if not admin:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="管理员不存在",
            headers={"WWW-Authenticate": "Bearer"}
        )
    
    if not admin.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="账号已被禁用"
        )
    
    return admin


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"
