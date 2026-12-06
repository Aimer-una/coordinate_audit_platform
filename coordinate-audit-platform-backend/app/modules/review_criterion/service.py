from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, NotFoundError
from app.modules.competition import repository as competition_repository
from app.modules.competition_judge.service import edit_reason, review_locked
from app.modules.review_criterion import repository
from app.modules.review_criterion.models import ReviewCriterion
from app.modules.review_criterion.repository import DEFAULT_MAX, DEFAULT_NAME
from app.modules.review_criterion.schemas import CompetitionCriteriaResponse, CriterionInput, CriterionItem
from app.modules.sys_user.models import SysUser


def _to_item(row: ReviewCriterion, sort: int) -> CriterionItem:
    return CriterionItem(
        id=row.id,
        criterion_name=row.criterion_name,
        criterion_desc=row.criterion_desc,
        score_max=float(row.score_max),
        sort=sort,
    )


def _response(comp_id: int, items: list[CriterionItem], reason: str) -> CompetitionCriteriaResponse:
    return CompetitionCriteriaResponse(
        comp_id=comp_id,
        items=items,
        total_max=round(sum(i.score_max for i in items), 2),
        can_edit=not reason,
        lock_reason=reason,
    )


async def list_criteria(db: AsyncSession, comp_id: int, viewer: SysUser) -> CompetitionCriteriaResponse:
    """某场比赛的评分指标。

    这场比赛还没有任何指标时，返回一条「没保存过的」默认指标（id 为空）：
    前端直接显示成可编辑的一行，管理员点保存才真正落库。
    """
    await _get_comp_or_404(db, comp_id)
    rows = await repository.list_by_comp(db, comp_id)
    reason = edit_reason(viewer.role, await review_locked(db, comp_id), "评分指标")
    if rows:
        return _response(comp_id, [_to_item(r, n) for n, r in enumerate(rows)], reason)
    draft = CriterionItem(id=None, criterion_name=DEFAULT_NAME, criterion_desc=None, score_max=float(DEFAULT_MAX), sort=0)
    return _response(comp_id, [draft], reason)


async def set_criteria(
    db: AsyncSession, comp_id: int, items: list[CriterionInput], admin: SysUser
) -> CompetitionCriteriaResponse:
    """管理员设置某场比赛的评分指标（传完整列表）。

    至少一项；带上 id 的必须是这场比赛自己的指标（防止改到别的比赛的指标）。
    """
    await _get_comp_or_404(db, comp_id)
    reason = edit_reason(admin.role, await review_locked(db, comp_id), "评分指标")
    if reason:
        raise BadRequestError(reason)
    if not items:
        raise BadRequestError("至少保留一项评分指标")

    existing = {r.id: r for r in await repository.list_by_comp(db, comp_id)}
    keep, add = [], []
    for sort, item in enumerate(items):
        name = item.criterion_name.strip()
        if not name:
            raise BadRequestError("指标名称不能为空")
        desc = (item.criterion_desc or "").strip() or None
        if item.id is None:
            add.append((name, desc, item.score_max, sort))
        else:
            if item.id not in existing:
                raise BadRequestError(f"指标「{name}」不属于这场比赛，请刷新后重试")
            keep.append((item.id, name, desc, item.score_max, sort))
    if len({row[0] for row in keep}) != len(keep):
        raise BadRequestError("有重复的指标，请刷新后重试")

    rows = await repository.replace(db, comp_id, keep, add)
    return _response(comp_id, [_to_item(r, n) for n, r in enumerate(rows)], "")


async def add_default(db: AsyncSession, comp_id: int) -> None:
    """新建比赛后自动带一条默认指标"""
    db.add(
        ReviewCriterion(
            comp_id=comp_id,
            criterion_name=DEFAULT_NAME,
            criterion_desc=None,
            score_max=DEFAULT_MAX,
            sort=0,
            is_deleted=0,
        )
    )
    await db.commit()


async def _get_comp_or_404(db: AsyncSession, comp_id: int) -> None:
    competition = await competition_repository.get_by_id(db, comp_id)
    if competition is None or competition.is_deleted == 1:
        raise NotFoundError("比赛项目不存在")
