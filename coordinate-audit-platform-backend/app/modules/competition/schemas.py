from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CompetitionCreateRequest(BaseModel):
    """管理员创建比赛项目的请求体"""

    comp_name: str = Field(min_length=1, max_length=100)
    comp_type: str | None = Field(default=None, max_length=50, description="竞赛类型")
    comp_desc: str | None = Field(default=None, max_length=2000, description="竞赛简介、申报要求")
    start_time: datetime | None = Field(default=None, description="申报开始时间")
    end_time: datetime | None = Field(default=None, description="申报截止时间")
    review_start: datetime | None = Field(default=None, description="评审开始时间")
    review_end: datetime | None = Field(default=None, description="评审截止时间")
    max_members: int = Field(ge=1, le=50, description="每队最多队友数（不含队长）")
    max_teachers: int = Field(ge=1, le=10, description="每队最多指导老师数")
    # 创建时只允许设为草稿或开放申报，评审中等后续状态由后续流程流转
    status: Literal["draft", "open"] = "draft"

    @model_validator(mode="after")
    def check_times(self) -> "CompetitionCreateRequest":
        check_time_order(self.start_time, self.end_time, self.review_start, self.review_end)
        check_publish(self.status, self.start_time, self.end_time)
        return self


def check_time_order(start_time, end_time, review_start, review_end) -> None:
    """四个时间的先后关系校验，创建和修改共用（修改时用合并后的完整数据来校验）"""
    if start_time and end_time and end_time < start_time:
        raise ValueError("申报截止时间不能早于开始时间")
    if review_start and review_end and review_end < review_start:
        raise ValueError("评审截止时间不能早于评审开始时间")
    # 评审必须在申报期结束后才开始：不能一边还在收申报一边评审
    if end_time and review_start and review_start < end_time:
        raise ValueError("评审开始时间不能早于申报截止时间")
    # 评审必须在整个申报期结束后才结束，否则申报期还没关就出评审结果了
    if end_time and review_end and review_end < end_time:
        raise ValueError("评审结束时间不能早于申报截止时间")


def check_publish(status, start_time, end_time) -> None:
    """发布时申报开始、截止时间必须都有，否则发出去的比赛一直是「报名中」且没有截止"""
    if status == "open" and (start_time is None or end_time is None):
        raise ValueError("发布前请填写申报开始时间和申报截止时间")


class CompetitionUpdateRequest(BaseModel):
    """管理员修改比赛项目的请求体：只传要改的字段，没传的保持原样"""

    comp_name: str | None = Field(default=None, min_length=1, max_length=100)
    comp_type: str | None = Field(default=None, max_length=50)
    comp_desc: str | None = Field(default=None, max_length=2000)
    start_time: datetime | None = None
    end_time: datetime | None = None
    review_start: datetime | None = None
    review_end: datetime | None = None
    max_members: int | None = Field(default=None, ge=1, le=50)
    max_teachers: int | None = Field(default=None, ge=1, le=10)
    # 草稿可以改成已发布；已发布的不能再改回草稿（service 里限制）
    status: Literal["draft", "open"] | None = None


class CompetitionItem(BaseModel):
    """比赛项目信息"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    comp_name: str
    comp_type: str | None
    comp_desc: str | None
    start_time: datetime | None
    end_time: datetime | None
    review_start: datetime | None
    review_end: datetime | None
    max_members: int
    max_teachers: int
    status: str
    # 当前阶段（后端按时间现算）：未发布/未开始/报名中/待评审/评审中/已结束/已关闭
    phase: str
    create_time: datetime


class CompetitionListResponse(BaseModel):
    """比赛项目列表"""

    total: int
    items: list[CompetitionItem]
    # 学生/老师列表专用：各阶段各有多少场（报名中 / 评审中 / 待评审 / 未开始）。其它情况是空的
    phase_counts: dict[str, int] = Field(default_factory=dict)
