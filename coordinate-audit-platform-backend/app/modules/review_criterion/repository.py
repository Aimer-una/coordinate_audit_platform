from decimal import Decimal
from typing import Sequence

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.review_criterion.models import ReviewCriterion

# 新建比赛时自动带的默认指标：只有一个指标时，效果就等于直接打总分
DEFAULT_NAME = "综合评分"
DEFAULT_MAX = Decimal("100")


async def list_by_comp(db: AsyncSession, comp_id: int) -> list[ReviewCriterion]:
    """某场比赛的全部评分指标，按排序号排列"""
    result = await db.execute(
        select(ReviewCriterion)
        .where(ReviewCriterion.comp_id == comp_id, ReviewCriterion.is_deleted == 0)
        .order_by(ReviewCriterion.sort.asc(), ReviewCriterion.id.asc())
    )
    return list(result.scalars().all())


async def replace(
    db: AsyncSession,
    comp_id: int,
    keep: Sequence[tuple[int, str, str | None, Decimal, int]],
    add: Sequence[tuple[str, str | None, Decimal, int]],
) -> list[ReviewCriterion]:
    """把指标列表改成传入的样子，一个事务提交。

    keep: 保留的指标 [(id, 名称, 说明, 满分, 排序号)]，逐个更新；
    add: 新增的指标 [(名称, 说明, 满分, 排序号)]；
    没出现在 keep 里的旧指标逻辑删除（它的 id 可能被历史数据引用，不做物理删除）。
    """
    keep_ids = [row[0] for row in keep]
    # 先把要删的 id 查出来再更新：MySQL 不允许 UPDATE 一张表时在子查询里查同一张表（错误 1093）
    stale = select(ReviewCriterion.id).where(
        ReviewCriterion.comp_id == comp_id, ReviewCriterion.is_deleted == 0
    )
    if keep_ids:
        stale = stale.where(ReviewCriterion.id.not_in(keep_ids))
    stale_ids = [cid for (cid,) in (await db.execute(stale)).all()]
    if stale_ids:
        await db.execute(update(ReviewCriterion).where(ReviewCriterion.id.in_(stale_ids)).values(is_deleted=1))
    for criterion_id, name, desc, score_max, sort in keep:
        await db.execute(
            update(ReviewCriterion)
            .where(ReviewCriterion.id == criterion_id, ReviewCriterion.comp_id == comp_id)
            .values(criterion_name=name, criterion_desc=desc, score_max=score_max, sort=sort, is_deleted=0)
        )
    for name, desc, score_max, sort in add:
        db.add(
            ReviewCriterion(
                comp_id=comp_id, criterion_name=name, criterion_desc=desc, score_max=score_max, sort=sort, is_deleted=0
            )
        )
    await db.commit()
    return await list_by_comp(db, comp_id)
