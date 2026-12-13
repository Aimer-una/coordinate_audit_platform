import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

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


# 届的格式：4 位数字的年份（如 2026）。手动录入和 Excel 导入共用这一条规则
GRADE_YEAR_PATTERN = r"^\d{4}$"
GRADE_YEAR_MESSAGE = "届只能填 4 位数字的年份，如 2026"
# 学生的届和班级必填（手动录入和 Excel 导入共用这一条提示）
STUDENT_FIELDS_MESSAGE = "学生必须填写届和班级"


class AcademyResponse(BaseModel):
    """可选学院列表"""

    academies: list[str]


class RosterCreateRequest(BaseModel):
    """管理员添加名单成员的请求体"""

    user_no: str = Field(max_length=50, description="学号/工号")
    user_type: Literal["student", "teacher"]
    real_name: str = Field(max_length=30)
    academy: str | None = Field(description="学院，注册时带到账号里")
    grade_year: str | None = Field(default=None, description="届，如 2026；学生必填，教师不填")
    class_name: str | None = Field(default=None, max_length=50, description="班级；学生必填，教师不填")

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

    @field_validator("grade_year", "class_name")
    @classmethod
    def check_optional_text(cls, v: str | None) -> str | None:
        # 选填项：只有空格的当作没填（存成 null，列表里显示成 -）
        return v.strip() or None if v is not None else None

    @field_validator("grade_year")
    @classmethod
    def check_grade_year(cls, v: str | None) -> str | None:
        # 填了就必须是 4 位数字，避免「2026 届」「26届」这些写法混进名单
        if v is not None and not re.fullmatch(GRADE_YEAR_PATTERN, v):
            raise ValueError(GRADE_YEAR_MESSAGE)
        return v

    @model_validator(mode="after")
    def check_student_fields(self):
        # 学生的届和班级必填：注册时账号上的届/班级直接取名单里的值，这里缺了账号上就是空的
        if self.user_type == "student" and not (self.grade_year and self.class_name):
            raise ValueError(STUDENT_FIELDS_MESSAGE)
        return self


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
    grade_year: str | None
    class_name: str | None
    # 激活/注册状态：none 未生成 / active 有效 / expired 已过期 / activated 已注册激活
    code_status: Literal["none", "active", "expired", "activated"]
    activate_expire_time: datetime | None
    create_time: datetime


class RosterPageResponse(BaseModel):
    """分页查询响应"""

    total: int
    items: list[RosterItem]


class ImportRowError(BaseModel):
    """导入时某一行的问题"""

    row: int # Excel 里的行号（表头是第 1 行，数据从第 2 行开始）
    reason: str


class RosterImportResult(BaseModel):
    """Excel 导入的结果。填错的行不导入，imported / skipped 只统计填对的行"""

    total: int # Excel 里一共读到了多少人（不含表头和空行）
    imported: int
    skipped: int # 已经在名单里、被跳过的人数
    errors: list[ImportRowError]


class ActivateCodeResponse(BaseModel):
    """生成激活码的响应：明文只在这一次响应里出现"""

    code: str
    expire_time: datetime
