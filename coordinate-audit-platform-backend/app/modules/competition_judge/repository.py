from sqlalchemy import delete, func as SqlFunc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.apply_team.models import ApplyTeam
from app.modules.competition.models import Competition
from app.modules.competition_judge.models import CompetitionJudge
from app.modules.review_score.models import ReviewScore
from app.modules.message.models import SysMessage
from app.modules.sys_user.models import SysUser
from app.modules.team_member.models import TeamMember


async def list_by_comp(db: AsyncSession, comp_id: int) -> list[CompetitionJudge]:
    result = await db.execute(
        select(CompetitionJudge).where(CompetitionJudge.comp_id == comp_id).order_by(CompetitionJudge.id.asc())
    )
    return list(result.scalars().all())


async def judge_user_ids(db: AsyncSession, comp_id: int) -> set[int]:
    """某场比赛全部评委的用户 id（组队校验、老师搜索时标灰都用它）"""
    result = await db.execute(select(CompetitionJudge.judge_user_id).where(CompetitionJudge.comp_id == comp_id))
    return {uid for (uid,) in result.all()}


async def replace(
    db: AsyncSession, comp_id: int, keep_ids: list[int], add_ids: list[int], admin_id: int
) -> None:
    """把名单改成 keep_ids：不在名单里的删掉，新加的插入，一个事务提交"""
    if keep_ids:
        await db.execute(
            delete(CompetitionJudge).where(
                CompetitionJudge.comp_id == comp_id,
                CompetitionJudge.judge_user_id.not_in(keep_ids),
            )
        )
    else:
        await db.execute(delete(CompetitionJudge).where(CompetitionJudge.comp_id == comp_id))
    for user_id in add_ids:
        db.add(CompetitionJudge(comp_id=comp_id, judge_user_id=user_id, create_user_id=admin_id))
    await db.commit()


async def list_judging(db: AsyncSession, user_id: int) -> list[tuple]:
    """某位老师当评委的全部比赛，附带每场比赛的评委数、已提交申报的队伍数。

        两个数量各自用子查询按比赛统计：主查询的条件是「评委是我」，
        如果直接在连接结果上数评委，只会数到我自己一条。
        已提交 = apply_status 不是 draft（学生还在填的草稿不算）。
        """
    judge_count = (
        select(CompetitionJudge.comp_id, SqlFunc.count().label("n")).group_by(CompetitionJudge.comp_id).subquery()
    )
    team_count = (
        select(ApplyTeam.comp_id, SqlFunc.count().label("n"))
        .where(ApplyTeam.is_deleted == 0, ApplyTeam.apply_status != "draft")
        .group_by(ApplyTeam.comp_id)
        .subquery()
    )
    result = await db.execute(
        select(
            Competition,
            SqlFunc.coalesce(judge_count.c.n, 0),
            SqlFunc.coalesce(team_count.c.n, 0),
        )
        .join(CompetitionJudge, CompetitionJudge.comp_id == Competition.id)
        .join(judge_count, judge_count.c.comp_id == Competition.id, isouter=True)
        .join(team_count, team_count.c.comp_id == Competition.id, isouter=True)
        .where(CompetitionJudge.judge_user_id == user_id, Competition.is_deleted == 0)
        .order_by(Competition.end_time.asc())
    )
    return list(result.all())


async def teacher_ids_in_comp(db: AsyncSession, comp_id: int, user_ids: list[int]) -> set[int]:
    """这些老师里，已经和该比赛的队伍有关联的：是某支队伍的指导老师，或有还没处理的入队邀请。

        指定评委时用来拦截：队伍提交申报后成员就锁死了，冲突没法靠退队解决，
        所以「待确认的邀请」也算。
    """
    if not user_ids:
        return set()
    in_team = await db.execute(
        select(TeamMember.user_id)
        .join(ApplyTeam, ApplyTeam.id == TeamMember.team_id)
        .where(
            ApplyTeam.comp_id == comp_id,
            ApplyTeam.is_deleted == 0,
            TeamMember.is_deleted == 0,
            TeamMember.member_role == "teacher",
            TeamMember.user_id.in_(user_ids),
        )
    )
    pending = await db.execute(
        select(SysMessage.receiver_user_id)
        .join(ApplyTeam, ApplyTeam.id == SysMessage.team_id)
        .where(
            ApplyTeam.comp_id == comp_id,
            ApplyTeam.is_deleted == 0,
            SysMessage.msg_type == "team_invite",
            SysMessage.invite_role == "teacher",
            SysMessage.status == "pending",
            SysMessage.receiver_user_id.in_(user_ids),
        )
    )
    return {uid for (uid,) in in_team.all()} | {uid for (uid,) in pending.all()}


async def has_score(db: AsyncSession, comp_id: int) -> bool:
    """该比赛有没有评委打过分数。评委名单和评分指标都以它为锁定标志：
    有分数之后再改指标或换评委，分数就对不上了"""
    result = await db.execute(
        select(ReviewScore.id).join(ApplyTeam, ApplyTeam.id == ReviewScore.team_id).where(ApplyTeam.comp_id == comp_id)
    )
    return result.first() is not None


async def users_by_ids(db: AsyncSession, user_ids: list[int]) -> dict[int, SysUser]:
    if not user_ids:
        return {}
    result = await db.execute(select(SysUser).where(SysUser.id.in_(user_ids)))
    return {u.id: u for u in result.scalars().all()}
