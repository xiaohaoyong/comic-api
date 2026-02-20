import requests
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from jose import jwt
from app.config import get_settings

settings = get_settings()

# 获取真实 token
resp = requests.post(
    "http://localhost:8000/api/v1/auth/login",
    json={"login": "test", "password": "test123"}
)
data = resp.json()
token = data["access_token"]
print(f"Token: {token[:50]}...")

# 解码
try:
    payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    print(f"解码成功: {payload}")
except Exception as e:
    print(f"解码失败: {e}")
    print(f"SECRET_KEY: {settings.JWT_SECRET_KEY}")
