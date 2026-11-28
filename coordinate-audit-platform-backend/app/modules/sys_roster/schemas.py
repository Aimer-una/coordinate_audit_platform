from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class RosterCreateRequest(BaseModel):
    """管理员添加名单成员的请求体"""

    user_no: str = Field(max_length=50, description="学号/工号")
    user_type: Literal["student", "teacher"]
    real_name: str = Field(max_length=30)
    academy: str | None = Field(default=None, max_length=50)


class RosterItem(BaseModel):
    """名单条目（激活码哈希永不返回，只给状态）"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_no: str
    user_type: str
    real_name: str
    academy: str | None
    # 激活码状态：none 未生成 / active 有效 / expired 已过期
    code_status: Literal["none", "active", "expired"]
    activate_expire_time: datetime | None
    create_time: datetime


class RosterPageResponse(BaseModel):
    """分页查询响应"""

    total: int
    items: list[RosterItem]


class ActivateCodeResponse(BaseModel):
    """生成激活码的响应：明文只在这一次响应里出现"""

    code: str
    expire_time: datetime
