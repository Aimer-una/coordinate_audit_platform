import secrets
from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash

from app.core.config import settings

# 密码/激活码统一用 argon2 哈希，数据库里不存明文
_hasher = PasswordHash.recommended()

# 激活码字符集：去掉 0/O/1/I 这类肉眼容易混淆的字符
ACTIVATE_CODE_CHARS = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


def hash_secret(plain: str) -> str:
    """哈希密码/激活码"""
    return _hasher.hash(plain)


def verify_secret(plain: str, hashed: str) -> bool:
    """校验明文和哈希是否匹配"""
    return _hasher.verify(plain, hashed)


def generate_activate_code(length: int | None = None) -> str:
    """生成随机激活码（secrets 安全随机，不是时间相关的伪随机）"""
    n = length or settings.activate_code.length
    return "".join(secrets.choice(ACTIVATE_CODE_CHARS) for _ in range(n))


def generate_numeric_code(length: int = 6) -> str:
    """生成数字验证码（邮箱验证码等场景，secrets 安全随机）"""
    return "".join(secrets.choice("0123456789") for _ in range(length))


def create_access_token(user_id: int, role: str) -> str:
    """签发 JWT，载荷里带用户 id 和角色"""
    payload = {
        "sub": str(user_id),
        "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=settings.jwt.access_token_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt.secret_key, algorithm="HS256")


def decode_access_token(token: str) -> dict:
    """解码 JWT；过期/签名不对会抛 jwt.PyJWTError，由调用方转成 401"""
    return jwt.decode(token, settings.jwt.secret_key, algorithms=["HS256"])
