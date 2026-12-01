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
        if self.start_time and self.end_time and self.end_time < self.start_time:
            raise ValueError("申报截止时间不能早于开始时间")
        if self.review_start and self.review_end and self.review_end < self.review_start:
            raise ValueError("评审截止时间不能早于评审开始时间")
        # 评审必须在申报期结束后才开始：不能一边还在收申报一边评审
        if self.end_time and self.review_start and self.review_start < self.end_time:
            raise ValueError("评审开始时间不能早于申报截止时间")
        # 评审必须在整个申报期结束后才结束，否则申报期还没关就出评审结果了
        if self.end_time and self.review_end and self.review_end < self.end_time:
            raise ValueError("评审结束时间不能早于申报截止时间")
        return self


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
