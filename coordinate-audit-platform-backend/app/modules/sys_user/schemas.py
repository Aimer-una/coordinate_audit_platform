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
    academy: str | None = None
    grade_year: str | None = None
    class_name: str | None = None
    # 搜索老师并传了 comp_id 时才有意义：这位老师是不是该比赛的评委（学生选指导老师时要置灰）
    is_judge: bool = False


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
    # 选填：届/班级仅学生填写（老师没有这两个信息）；不填则取名单里登记的值
    grade_year: str | None = Field(default=None, max_length=10, description="届，如 2026，选填")
    class_name: str | None = Field(default=None, max_length=50, description="班级，选填")
    # 必填：忘记密码时用于接收验证码；类型保留 None 让校验器能给出中文提示
    email: str | None = Field(description="邮箱，忘记密码时接收验证码用")

    @field_validator("user_no", "real_name")
    @classmethod
    def strip_text(cls, v: str) -> str:
        return v.strip()

    @field_validator("grade_year", "class_name")
    @classmethod
    def strip_optional(cls, v: str | None) -> str | None:
        # 空串/纯空格统一归一成 None，库里的语义保持一致
        if v is None or not v.strip():
            return None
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
            raise ValueError("邮箱不能为空")
        v = v.strip()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v):
            raise ValueError("邮箱格式不正确")
        return v


class ForgotPasswordSendRequest(BaseModel):
    """申请密码重置验证码：学号 + 登记邮箱，匹配才发码"""

    username: str = Field(max_length=50, description="学号/工号")
    email: str = Field(max_length=50, description="注册时登记的邮箱")


class ForgotPasswordResetRequest(BaseModel):
    """凭验证码重置密码"""

    username: str = Field(max_length=50, description="学号/工号")
    code: str = Field(min_length=1, max_length=6, description="邮箱收到的验证码")
    new_password: str = Field(min_length=6, max_length=100)
