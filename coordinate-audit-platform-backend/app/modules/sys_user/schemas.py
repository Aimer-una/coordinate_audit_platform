from pydantic import BaseModel, ConfigDict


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
