from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, ForbiddenError, NotFoundError
from app.modules.apply_team import repository as team_repository
from app.modules.apply_team.models import ApplyTeam
from app.modules.attachment import repository as attachment_repository
from app.modules.competition import repository as competition_repository
from app.modules.competition_judge import repository as judge_repository
from app.modules.review_criterion import repository as criterion_repository
from app.modules.review_score import repository
from app.modules.review_score.models import ReviewScore
from app.modules.review_score.schemas import (
    CompetitionReviewResponse,
    CriterionScoreItem,
    ReviewFileItem,
    ReviewTeamItem,
    ScoreInput,
)
from app.modules.sys_user import repository as user_repository
from app.modules.sys_user.models import SysUser


def _score_reason(competition, is_judge: bool) -> str:
    """返回空字符串表示现在可以打分。

    只在评审时间窗口内：填了评审开始时间就还没到不能打，填了评审截止时间就过了不能打；
    两个都没填的比赛随时可评。
    """
    if competition.status != "open":
        return "该比赛未发布或已关闭，不能评审"
    if not is_judge:
        return "你不是这场比赛的评委，只能查看"
    now = datetime.now()
    if competition.review_start is not None and now < competition.review_start:
        return "评审还没开始，开始后才能打分"
    if competition.review_end is not None and now > competition.review_end:
        return "评审已截止，分数不能再修改"
    return ""


async def _reviewed_teams(db: AsyncSession, comp_id: int) -> list[ApplyTeam]:
    """进入评审的队伍：这场比赛里通过了指导老师审核的队伍"""
    result = await db.execute(
        select(ApplyTeam)
        .where(
            ApplyTeam.comp_id == comp_id,
            ApplyTeam.apply_status == "teacher_pass",
            ApplyTeam.is_deleted == 0,
        )
        .order_by(ApplyTeam.id.asc())
    )
    return list(result.scalars().all())


async def _team_item(
    db: AsyncSession,
    team: ApplyTeam,
    criteria: list,
    my_scores: dict[tuple[int, int], ReviewScore],
) -> ReviewTeamItem:
    """组装一支队伍在评审页上的数据：成员、申报材料、每项指标的分数"""
    member_rows = await team_repository.list_members_by_team(db, team.id)
    user_ids = list({m.user_id for m in member_rows} | {team.leader_user_id})
    users = {u.id: u.real_name for u in await user_repository.get_by_ids(db, user_ids)}
    members = [
        {"user_id": m.user_id, "real_name": users.get(m.user_id, "未知用户"), "member_role": m.member_role}
        for m in member_rows
    ]

    def file(att) -> ReviewFileItem:
        return ReviewFileItem(attachment_id=att.id, file_name=att.file_name, file_type=att.file_type)

    shenbao = await attachment_repository.get_current_shenbao(db, team.id)
    zuozheng = [file(a) for a in await attachment_repository.list_current_zuozheng(db, team.id)]

    items = [
        CriterionScoreItem(
            criterion_id=c.id,
            criterion_name=c.criterion_name,
            criterion_desc=c.criterion_desc,
            score_max=float(c.score_max),
            sort=sort,
        )
        for sort, c in enumerate(criteria)
    ]
    scored = 0
    total = Decimal("0")
    for item in items:
        row = my_scores.get((team.id, item.criterion_id))
        if row is not None:
            item.score = float(row.score)
            item.comment = row.comment
            scored += 1
            total += row.score
    return ReviewTeamItem(
        team_id=team.id,
        team_name=team.team_name,
        members=members,
        shenbao=file(shenbao) if shenbao is not None else None,
        zuozheng=zuozheng,
        criteria=items,
        # 一项都没打是未评；打了一部分是「评分中」，两种都不算已评
        is_scored=bool(criteria) and scored == len(criteria),
        total=round(float(total), 2) if scored else None,
    )


async def get_review(db: AsyncSession, user: SysUser, comp_id: int) -> CompetitionReviewResponse:
    """评委打开某场比赛的评审页：队伍列表、评分指标、我已经打出的分数、现在能不能打分"""
    competition = await competition_repository.get_by_id(db, comp_id)
    if competition is None or competition.is_deleted == 1:
        raise NotFoundError("比赛项目不存在")
    is_judge = user.id in await judge_repository.judge_user_ids(db, comp_id)
    criteria = await criterion_repository.list_by_comp(db, comp_id)
    scores = {
        (row.team_id, row.criterion_id): row
        for row in await repository.list_judge_scores(db, comp_id, user.id)
    }
    items = [await _team_item(db, team, criteria, scores) for team in await _reviewed_teams(db, comp_id)]
    # 未评的排前面：评委打开就知道还剩哪些没评
    items.sort(key=lambda item: item.is_scored)
    reason = _score_reason(competition, is_judge)
    return CompetitionReviewResponse(
        comp_id=comp_id,
        comp_name=competition.comp_name,
        phase=competition.phase,
        review_start=str(competition.review_start) if competition.review_start else None,
        review_end=str(competition.review_end) if competition.review_end else None,
        can_score=not reason,
        lock_reason=reason,
        teams=items,
    )


async def set_scores(
    db: AsyncSession, user: SysUser, comp_id: int, team_id: int, scores: list[ScoreInput]
) -> ReviewTeamItem:
    """评委提交（或修改）一支队伍的评分。

    每项指标都要打分、分数不超过该项满分；改分是更新原来那一行。
    提交之后这场比赛的评委名单和评分指标就锁定了（以「有没有打分记录」为准）。
    """
    competition = await competition_repository.get_by_id(db, comp_id)
    if competition is None or competition.is_deleted == 1:
        raise NotFoundError("比赛项目不存在")
    if user.id not in await judge_repository.judge_user_ids(db, comp_id):
        raise ForbiddenError("只有这场比赛的评委可以打分")
    reason = _score_reason(competition, True)
    if reason:
        raise BadRequestError(reason)

    team = await team_repository.get_by_id(db, team_id)
    if (
        team is None
        or team.is_deleted == 1
        or team.comp_id != comp_id
        or team.apply_status != "teacher_pass"
    ):
        raise NotFoundError("队伍不存在或尚未通过审核")
    criteria = await criterion_repository.list_by_comp(db, comp_id)
    by_id = {c.id: c for c in criteria}

    incoming: dict[int, ScoreInput] = {}
    for item in scores:
        criterion = by_id.get(item.criterion_id)
        if criterion is None:
            raise BadRequestError("评分指标已变更，请刷新页面后重新打分")
        if item.criterion_id in incoming:
            raise BadRequestError(f"指标「{criterion.criterion_name}」重复提交")
        if Decimal(str(item.score)) > criterion.score_max:
            raise BadRequestError(f"「{criterion.criterion_name}」的分数不能超过满分 {criterion.score_max}")
        incoming[item.criterion_id] = item
    missing = [c.criterion_name for c in criteria if c.id not in incoming]
    if missing:
        raise BadRequestError(f"请为「{'」、「'.join(missing)}」打分")

    existing = {
        row.criterion_id: row
        for row in await repository.list_judge_scores(db, comp_id, user.id)
        if row.team_id == team_id
    }
    now = datetime.now()
    for criterion in criteria:
        item = incoming[criterion.id]
        comment = (item.comment or "").strip() or None
        row = existing.get(criterion.id)
        if row is None:
            db.add(
                ReviewScore(
                    team_id=team_id,
                    judge_user_id=user.id,
                    criterion_id=criterion.id,
                    score=Decimal(str(item.score)),
                    comment=comment,
                    create_time=now,
                    update_time=now,
                )
            )
        else:
            row.score = Decimal(str(item.score))
            row.comment = comment
            row.update_time = now
    await db.commit()

    fresh = {
        (row.team_id, row.criterion_id): row
        for row in await repository.list_judge_scores(db, comp_id, user.id)
    }
    return await _team_item(db, team, criteria, fresh)
