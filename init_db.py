import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import create_engine, text
from app.config import get_settings

settings = get_settings()

admin_url = settings.DATABASE_URL.rsplit('/', 1)[0]
admin_engine = create_engine(admin_url)

with admin_engine.connect() as conn:
    conn.execute(text("CREATE DATABASE IF NOT EXISTS comic CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"))
    conn.commit()

print("数据库 comic 创建成功")

from app.database import engine, Base
from app.models import *

Base.metadata.create_all(bind=engine)

print("数据表创建成功")

from app.utils import get_password_hash
from sqlalchemy.orm import Session
from app.database import SessionLocal
from app.models import AdminUser, AdminRole

db: Session = SessionLocal()

existing = db.query(AdminUser).filter(AdminUser.username == "admin").first()
if not existing:
    admin = AdminUser(
        username="admin",
        password_hash=get_password_hash("admin123"),
        role=AdminRole.SUPER_ADMIN,
        is_active=True
    )
    db.add(admin)
    db.commit()
    print("默认管理员账号创建成功: admin / admin123")
else:
    print("管理员账号已存在")

db.close()
print("\n初始化完成!")
