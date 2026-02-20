import requests
import json

# 测试用户前台登录
print("=== 测试用户前台登录 ===")
resp = requests.post(
    "http://localhost:8000/api/v1/auth/login",
    json={"login": "test", "password": "test123"}
)
print(f"状态码: {resp.status_code}")
data = resp.json()
print(f"access_token: {data.get('access_token', '')[:50]}...")

if resp.status_code == 200:
    token = data["access_token"]
    
    # 解码 JWT (只看 payload，不验证签名)
    import base64
    parts = token.split('.')
    if len(parts) == 3:
        payload_b64 = parts[1] + "=" * (4 - len(parts[1]) % 4)
        payload = base64.urlsafe_b64decode(payload_b64)
        print(f"JWT payload: {payload.decode()}")
    
    # 测试获取用户信息
    print("\n=== 测试获取用户信息 ===")
    resp2 = requests.get(
        "http://localhost:8000/api/v1/user/profile",
        headers={"Authorization": f"Bearer {token}"}
    )
    print(f"状态码: {resp2.status_code}")
    print(f"响应: {resp2.text}")
