import re

from pydantic import BaseModel, ConfigDict, Field, field_validator


class LoginRequest(BaseModel):
    """登录请求体"""

    username: str
    password: str


class UserInfo(BaseModel):
    """用户基本信息（不包含密码等敏感字段）"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    real_name: str
    role: str


class LoginResponse(BaseModel):
    """登录响应：JWT + 用户信息"""

    access_token: str
    token_type: str = "bearer"
    user: UserInfo


class RegisterRequest(BaseModel):
    """学生/教师自助注册：必须在校内名单中，且持有管理员发放的激活码"""

    user_no: str = Field(max_length=50, description="学号/工号，需在校内名单中")
    real_name: str = Field(max_length=30)
    activate_code: str = Field(min_length=1, max_length=20, description="管理员发放的激活码")
    password: str = Field(min_length=6, max_length=100)
    phone: str | None = Field(default=None, max_length=20)
    email: str | None = Field(default=None, max_length=50)

    @field_validator("user_no", "real_name")
    @classmethod
    def strip_text(cls, v: str) -> str:
        return v.strip()

    @field_validator("activate_code")
    @classmethod
    def normalize_code(cls, v: str) -> str:
        # 激活码统一大写，避免大小写输入不一致
        return v.strip().upper()

    @field_validator("phone")
    @classmethod
    def check_phone(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        v = v.strip()
        if not re.fullmatch(r"1\d{10}", v):
            raise ValueError("手机号格式不正确（11 位数字）")
        return v

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        v = v.strip()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v):
            raise ValueError("邮箱格式不正确")
        return v
