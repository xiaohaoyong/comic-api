import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.database import SessionLocal
from app.models import User
from app.utils import get_password_hash

db = SessionLocal()

existing = db.query(User).filter(User.username == "test").first()
if not existing:
    user = User(
        username="test",
        email="test@test.com",
        password_hash=get_password_hash("test123"),
        email_verified=True,
        points=100
    )
    db.add(user)
    db.commit()
    print("测试用户创建成功: test / test123")
else:
    print("测试用户已存在")

db.close()
