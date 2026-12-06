from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.apply_team.models import ApplyTeam
from app.modules.review_score.models import ReviewScore


async def list_judge_scores(db: AsyncSession, comp_id: int, judge_user_id: int) -> list[ReviewScore]:
    """某位评委在某场比赛打出的全部分数"""
    result = await db.execute(
        select(ReviewScore)
        .join(ApplyTeam, ApplyTeam.id == ReviewScore.team_id)
        .where(ApplyTeam.comp_id == comp_id, ReviewScore.judge_user_id == judge_user_id)
    )
    return list(result.scalars().all())
