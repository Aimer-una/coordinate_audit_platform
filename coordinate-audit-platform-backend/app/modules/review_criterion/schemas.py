from pydantic import BaseModel, ConfigDict, Field


class CriterionInput(BaseModel):
    """保存指标时传上来的一项。id 为空表示新增，有 id 表示修改已有的那一项"""

    id: int | None = None
    criterion_name: str = Field(min_length=1, max_length=50, description="指标名称")
    criterion_desc: str | None = Field(default=None, max_length=200, description="指标说明")
    score_max: float = Field(gt=0, le=1000, description="该项满分")


class CriterionItem(BaseModel):
    """一项评分指标"""

    model_config = ConfigDict(from_attributes=True)

    id: int | None
    criterion_name: str
    criterion_desc: str | None
    score_max: float
    sort: int


class CompetitionCriteriaResponse(BaseModel):
    """某场比赛的评分指标"""

    comp_id: int
    items: list[CriterionItem]
    # 各项满分之和，也就是这场比赛的总分上限（不要求等于 100）
    total_max: float
    can_edit: bool = False
    lock_reason: str = ""


class CompetitionCriteriaSetRequest(BaseModel):
    """设置某场比赛的评分指标：传完整列表，顺序就是评委打分页的显示顺序"""

    items: list[CriterionInput]
