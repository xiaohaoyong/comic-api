import aiosmtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import random
import string
from typing import Optional
from ..config import get_settings

settings = get_settings()

_verification_codes = {}


def generate_code(length: int = 6) -> str:
    return ''.join(random.choices(string.digits, k=length))


async def send_email(
    to_email: str,
    subject: str,
    body: str,
    html_body: Optional[str] = None
) -> bool:
    message = MIMEMultipart("alternative")
    message["From"] = settings.EMAIL_FROM
    message["To"] = to_email
    message["Subject"] = subject
    
    message.attach(MIMEText(body, "plain", "utf-8"))
    if html_body:
        message.attach(MIMEText(html_body, "html", "utf-8"))
    
    try:
        await aiosmtplib.send(
            message,
            hostname=settings.SMTP_HOST,
            port=settings.SMTP_PORT,
            username=settings.SMTP_USER,
            password=settings.SMTP_PASSWORD,
            start_tls=True
        )
        return True
    except Exception as e:
        print(f"发送邮件失败: {e}")
        return False


async def send_verification_code(email: str, code_type: str = "verify") -> str:
    code = generate_code()
    _verification_codes[f"{email}:{code_type}"] = code
    
    if code_type == "verify":
        subject = "邮箱验证码 - 漫画平台"
        body = f"您的验证码是: {code}，有效期10分钟。"
        html_body = f"""
        <div style="padding: 20px; background: #f5f5f5; border-radius: 10px;">
            <h2>邮箱验证</h2>
            <p>您的验证码是: <strong style="font-size: 24px; color: #007bff;">{code}</strong></p>
            <p>有效期10分钟，请勿泄露给他人。</p>
        </div>
        """
    else:
        subject = "密码重置验证码 - 漫画平台"
        body = f"您正在重置密码，验证码是: {code}，有效期10分钟。"
        html_body = f"""
        <div style="padding: 20px; background: #f5f5f5; border-radius: 10px;">
            <h2>密码重置</h2>
            <p>您的验证码是: <strong style="font-size: 24px; color: #dc3545;">{code}</strong></p>
            <p>有效期10分钟，如非本人操作请忽略此邮件。</p>
        </div>
        """
    
    await send_email(email, subject, body, html_body)
    return code


def verify_code(email: str, code: str, code_type: str = "verify") -> bool:
    stored_code = _verification_codes.get(f"{email}:{code_type}")
    if stored_code and stored_code == code:
        del _verification_codes[f"{email}:{code_type}"]
        return True
    return False
