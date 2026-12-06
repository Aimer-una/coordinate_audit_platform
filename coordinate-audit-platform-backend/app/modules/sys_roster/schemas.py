from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

# 固定的学院列表：后端校验和前端下拉（GET /api/roster/academies）共用这一个来源
ACADEMIES: tuple[str, ...] = (
    "计算机学院",
    "软件学院",
    "电子信息学院",
    "机械工程学院",
    "经济管理学院",
    "外国语学院",
    "数学与统计学院",
)


class AcademyResponse(BaseModel):
    """可选学院列表"""

    academies: list[str]


class RosterCreateRequest(BaseModel):
    """管理员添加名单成员的请求体"""

    user_no: str = Field(max_length=50, description="学号/工号")
    user_type: Literal["student", "teacher"]
    real_name: str = Field(max_length=30)
    academy: str | None = Field(description="学院，注册时带到账号里")

    @field_validator("user_no", "real_name")
    @classmethod
    def check_not_blank(cls, v: str) -> str:
        # 去掉首尾空格再判空：只输入空格的学号/姓名不算填了
        v = v.strip()
        if not v:
            raise ValueError("学号/工号和姓名不能为空或只有空格")
        return v

    @field_validator("academy")
    @classmethod
    def check_academy(cls, v: str | None) -> str | None:
        if v is None:
            raise ValueError("学院不能为空")
        if v not in ACADEMIES:
            raise ValueError(f"学院必须是以下之一：{'、'.join(ACADEMIES)}")
        return v


class RosterUpdateRequest(RosterCreateRequest):
    """管理员修改名单成员的请求体（填错学号/姓名/类型/学院时用），字段和新增一样"""


class RosterItem(BaseModel):
    """名单条目（激活码哈希永不返回，只给状态）"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_no: str
    user_type: str
    real_name: str
    academy: str | None
    # 激活/注册状态：none 未生成 / active 有效 / expired 已过期 / activated 已注册激活
    code_status: Literal["none", "active", "expired", "activated"]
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
