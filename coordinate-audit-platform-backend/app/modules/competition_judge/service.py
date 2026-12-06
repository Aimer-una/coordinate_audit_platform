from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, NotFoundError
from app.modules.competition import repository as competition_repository
from app.modules.competition_judge import repository
from app.modules.competition_judge.schemas import (
    CompetitionJudgesResponse,
    JudgeItem,
    JudgingCompetitionItem,
)
from app.modules.sys_user.models import SysUser


async def review_locked(db: AsyncSession, comp_id: int) -> bool:
    """评审设置（评委名单、评分指标）是否已锁定：这场比赛有评委打过分就锁定"""
    return await repository.has_score(db, comp_id)


def edit_reason(role: str, locked: bool, what: str) -> str:
    """返回空字符串表示可以修改；what 是「评委名单」或「评分指标」"""
    if role != "admin":
        return f"只有管理员可以设置{what}"
    if locked:
        return f"评审已开始（已有评委打分），{what}不能再修改"
    return ""


async def list_judges(db: AsyncSession, comp_id: int, viewer: SysUser) -> CompetitionJudgesResponse:
    """某场比赛的评委名单；学生选指导老师时也用它判断哪些老师要标灰"""
    await _get_comp_or_404(db, comp_id)
    rows = await repository.list_by_comp(db, comp_id)
    users = await repository.users_by_ids(db, [r.judge_user_id for r in rows])
    reason = edit_reason(viewer.role, await review_locked(db, comp_id), "评委名单")
    return CompetitionJudgesResponse(
        comp_id=comp_id,
        judges=[
            JudgeItem(
                user_id=r.judge_user_id,
                username=users[r.judge_user_id].username,
                real_name=users[r.judge_user_id].real_name,
                academy=users[r.judge_user_id].academy,
            )
            for r in rows
            if r.judge_user_id in users
        ],
        can_edit=not reason,
        lock_reason=reason,
    )


async def list_judging(db: AsyncSession, user: SysUser) -> list[JudgingCompetitionItem]:
    """老师端「我的评审」：我被指定为评委的比赛"""
    items = []
    for competition, judge_count, team_count in await repository.list_judging(db, user.id):
        items.append(
            JudgingCompetitionItem(
                comp_id=competition.id,
                comp_name=competition.comp_name,
                start_time=competition.start_time,
                end_time=competition.end_time,
                review_start=competition.review_start,
                review_end=competition.review_end,
                phase=competition.phase,
                judge_count=judge_count,
                team_count=team_count,
            )
        )
    return items


async def set_judges(db: AsyncSession, comp_id: int, judge_ids: list[int], admin: SysUser) -> CompetitionJudgesResponse:
    """管理员设置某场比赛的评委名单（传完整名单）。

    校验顺序：比赛存在 -> 评审还没开始 -> 都是正常状态的教师账号 ->
    没有人在这场比赛里带着队伍。最后一项是为了保证「评委不带该比赛的队伍」。
    """
    await _get_comp_or_404(db, comp_id)
    reason = edit_reason(admin.role, await review_locked(db, comp_id), "评委名单")
    if reason:
        raise BadRequestError(reason)

    judge_ids = list(dict.fromkeys(judge_ids))
    users = await repository.users_by_ids(db, judge_ids)
    if len(users) != len(judge_ids):
        raise BadRequestError("存在无效的老师账号（可能已被删除）")
    for uid in judge_ids:
        user = users[uid]
        if user.role != "teacher" or user.status != 1:
            raise BadRequestError(f"{user.real_name}（{user.username}）不是可担任评委的教师账号")

    conflicted = await repository.teacher_ids_in_comp(db, comp_id, judge_ids)
    if conflicted:
        names = "、".join(f"{users[uid].real_name}（{users[uid].username}）" for uid in judge_ids if uid in conflicted)
        raise BadRequestError(f"{names} 已是该比赛队伍的指导老师（或有待确认的邀请），不能再担任该比赛的评委")

    current = await repository.judge_user_ids(db, comp_id)
    await repository.replace(
        db, comp_id, judge_ids, [uid for uid in judge_ids if uid not in current], admin.id
    )
    return await list_judges(db, comp_id, admin)


async def _get_comp_or_404(db: AsyncSession, comp_id: int) -> None:
    competition = await competition_repository.get_by_id(db, comp_id)
    if competition is None or competition.is_deleted == 1:
        raise NotFoundError("比赛项目不存在")
