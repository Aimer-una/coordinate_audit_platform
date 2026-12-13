from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from io import BytesIO
from urllib.parse import quote

from sqlalchemy import select
from fastapi import Response
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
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
    CompetitionRankingResponse,
    JudgeTotalItem,
    RankingTeamItem,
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


# 评审结束的两个阶段：过了评审截止时间是「已结束」，管理员手动关闭是「已关闭」
FINISHED_PHASES = ("已结束", "已关闭")


def _rank_teams(items: list[RankingTeamItem]) -> None:
    """给每支队伍填名次（直接改 items 里的对象）。

    按最终分数从高到低排；分数相同名次相同，下一个名次顺延（1、2、2、4）。
    没有最终分数的排在最后，不给名次。
    """
    scored = sorted(
        (item for item in items if item.final_score is not None),
        key=lambda item: item.final_score,
        reverse=True,
    )
    for index, item in enumerate(scored):
        # 和上一名同分就沿用上一名的名次，否则名次 = 当前位置 + 1
        item.rank = scored[index - 1].rank if index and item.final_score == scored[index - 1].final_score else index + 1
    items.sort(key=lambda item: (item.rank is None, item.rank or 0))


def _judge_totals(rows) -> tuple[dict, dict]:
    """把每条打分记录加成「某评委给某支队伍的总分」：
    totals[(队伍, 评委)] 是分数和，counts 是打了几个指标
    """
    totals: dict[tuple[int, int], Decimal] = {}
    counts: dict[tuple[int, int], int] = {}
    for row in rows:
        key = (row.team_id, row.judge_user_id)
        totals[key] = totals.get(key, Decimal("0")) + Decimal(str(row.score))
        counts[key] = counts.get(key, 0) + 1
    return totals, counts


def _final_score(team_id: int, totals: dict, counts: dict, criteria_count: int, judge_ids: list[int]) -> float | None:
    """一支队伍的最终分数：各评委总分的平均值，四舍五入保留两位小数。

    评委每项指标都打了才算一个有效总分，漏评的评委不参与平均；一个有效总分都没有时返回 None。
    排行榜和「我的队伍」用的都是这一个算法。
    """
    valid_totals: list[Decimal] = []
    for judge_id in judge_ids:
        key = (team_id, judge_id)
        # 指标一项都没打的不算；打了但没打全的也不算一个有效总分
        if criteria_count and counts.get(key, 0) == criteria_count:
            valid_totals.append(totals[key])
    if not valid_totals:
        return None
    average = sum(valid_totals, Decimal("0")) / len(valid_totals)
    return float(average.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


async def final_scores_by_team(db: AsyncSession, comp_id: int) -> dict[int, float]:
    """某场比赛里每支队伍的最终分数 {队伍 id: 分数}。没有有效总分的队伍不在返回里。

    「我的队伍」在比赛评审结束后显示队伍总分用；算法和排行榜一致。
    """
    criteria = await criterion_repository.list_by_comp(db, comp_id)
    rows = await repository.list_comp_scores(db, comp_id)
    totals, counts = _judge_totals(rows)
    judge_ids = sorted({judge for _, judge in totals})
    scores: dict[int, float] = {}
    for team_id in sorted({team for team, _ in totals}):
        score = _final_score(team_id, totals, counts, len(criteria), judge_ids)
        if score is not None:
            scores[team_id] = score
    return scores


async def get_ranking(db: AsyncSession, user: SysUser, comp_id: int) -> CompetitionRankingResponse:
    """某场比赛的排行榜。

    最终分数 = 各评委总分的平均值（评委每项指标都打了才算一个有效总分，
    漏评的评委不参与这支队伍的平均）。
    管理员随时能看（评审中看到的是实时汇总）；其他角色要等评审结束，
    因为评审期间公开排名就等于公开了别的评委打的分数。
    """
    competition = await competition_repository.get_by_id(db, comp_id)
    if competition is None or competition.is_deleted == 1:
        raise NotFoundError("比赛项目不存在")
    finished = competition.phase in FINISHED_PHASES
    if user.role != "admin" and not finished:
        raise ForbiddenError("评审尚未结束，排名暂未公开")

    criteria = await criterion_repository.list_by_comp(db, comp_id)
    judges = await judge_repository.list_by_comp(db, comp_id)
    rows = await repository.list_comp_scores(db, comp_id)

    # 先把每条打分记录加成「某评委给某支队伍的总分」
    totals, counts = _judge_totals(rows)

    # 评委名单：以管理员指定的为准；如果有分数但人已不在名单里（历史数据），也补进来
    judge_ids = [j.judge_user_id for j in judges]
    judge_ids += sorted({judge for _, judge in totals if judge not in judge_ids})

    teams = await _reviewed_teams(db, comp_id)
    member_rows = {team.id: await team_repository.list_members_by_team(db, team.id) for team in teams}
    user_ids = list({m.user_id for rows_ in member_rows.values() for m in rows_} | {team.leader_user_id for team in teams})
    user_ids += judge_ids
    users = {u.id: u.real_name for u in await user_repository.get_by_ids(db, user_ids)}

    items: list[RankingTeamItem] = []
    for team in teams:
        judge_scores = []
        for judge_id in judge_ids:
            key = (team.id, judge_id)
            # 指标一项都没打的不算；打了但没打全的也不算一个有效总分
            scored = bool(criteria) and counts.get(key, 0) == len(criteria)
            total = totals[key] if scored else None
            judge_scores.append(
                JudgeTotalItem(
                    judge_user_id=judge_id,
                    judge_name=users.get(judge_id, "未知用户"),
                    total=float(total) if total is not None else None,
                    scored=scored,
                )
            )
        final = _final_score(team.id, totals, counts, len(criteria), judge_ids)
        items.append(
            RankingTeamItem(
                team_id=team.id,
                team_name=team.team_name,
                members=[
                    {"user_id": m.user_id, "real_name": users.get(m.user_id, "未知用户"), "member_role": m.member_role}
                    for m in member_rows[team.id]
                ],
                final_score=final,
                judge_count=len(judge_ids),
                scored_count=sum(1 for s in judge_scores if s.scored),
                # 每个评委打了多少只有管理员能看
                judge_scores=judge_scores if user.role == "admin" else [],
            )
        )
    _rank_teams(items)

    return CompetitionRankingResponse(
        comp_id=comp_id,
        comp_name=competition.comp_name,
        phase=competition.phase,
        finished=finished,
        review_start=str(competition.review_start) if competition.review_start else None,
        review_end=str(competition.review_end) if competition.review_end else None,
        total_max=round(sum(float(c.score_max) for c in criteria), 2),
        judge_count=len(judge_ids),
        criteria=[
            CriterionScoreItem(
                criterion_id=c.id,
                criterion_name=c.criterion_name,
                criterion_desc=c.criterion_desc,
                score_max=float(c.score_max),
                sort=sort,
            )
            for sort, c in enumerate(criteria)
        ],
        teams=items,
    )


# ---------- 导出 Excel ----------

EXCEL_HEADER_FILL = PatternFill("solid", fgColor="1D4ED8")
EXCEL_THIN = Side(style="thin", color="D9DEE8")


def _members_text(team: RankingTeamItem, *roles: str) -> str:
    """队伍里指定身份的成员姓名，用顿号连起来"""
    return "、".join(m["real_name"] for m in team.members if m["member_role"] in roles)


def _ranking_workbook(data: CompetitionRankingResponse, is_admin: bool) -> Workbook:
    """把排行榜做成一个 xlsx 工作簿。

    管理员导出的版本多出每位评委的总分列（和页面上一致）；
    学生、老师导出的版本只有最终分数。
    """
    wb = Workbook()
    ws = wb.active
    ws.title = "比赛排名"

    headers = ["名次", "队伍名称", "队长", "队员", "指导老师", "最终分数", "已评"]
    if is_admin:
        headers += [
            f"{judge.judge_name}\n总分" for judge in (data.teams[0].judge_scores if data.teams else [])
        ]

    header_row = 4
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
    title = ws.cell(row=1, column=1, value=f"{data.comp_name} 比赛排名")
    title.font = Font(bold=True, size=16, color="1D4ED8")
    title.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 30

    criteria_text = "、".join(f"{c.criterion_name}（{c.score_max:g} 分）" for c in data.criteria) or "未设置"
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(headers))
    ws.cell(row=2, column=1, value=f"评分指标：{criteria_text}　｜　最终分数 = 各评委总分的平均值，同分并列")

    for column, name in enumerate(headers, start=1):
        cell = ws.cell(row=header_row, column=column, value=name)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = EXCEL_HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[header_row].height = 34

    for row, team in enumerate(data.teams, start=header_row + 1):
        values = [
            team.rank if team.rank is not None else "未评",
            team.team_name,
            _members_text(team, "leader"),
            _members_text(team, "member"),
            _members_text(team, "teacher"),
            team.final_score if team.final_score is not None else "",
            f"{team.scored_count}/{team.judge_count}",
        ]
        if is_admin:
            values += [score.total if score.scored else "未评" for score in team.judge_scores]
        for column, value in enumerate(values, start=1):
            ws.cell(row=row, column=column, value=value)

    last_row = header_row + len(data.teams)
    # 整张表加细边框；表头之外的行隔行换浅色底
    for row in ws.iter_rows(min_row=header_row, max_row=max(last_row, header_row), max_col=len(headers)):
        for cell in row:
            cell.border = Border(left=EXCEL_THIN, right=EXCEL_THIN, top=EXCEL_THIN, bottom=EXCEL_THIN)
            cell.alignment = Alignment(horizontal="center", vertical="center")
            if cell.row > header_row and cell.row % 2 == 0:
                cell.fill = PatternFill("solid", fgColor="F3F6FF")

    # 前三名名次加粗，最终分数保留两位小数
    for row in range(header_row + 1, last_row + 1):
        ws.cell(row=row, column=1).font = Font(bold=True, color="1D4ED8")
        score_cell = ws.cell(row=row, column=6)
        score_cell.number_format = "0.00"
        score_cell.font = Font(bold=True, size=12, color="1D4ED8")
    if is_admin:
        for row in range(header_row + 1, last_row + 1):
            for column in range(8, len(headers) + 1):
                cell = ws.cell(row=row, column=column)
                if cell.value != "未评":
                    cell.number_format = "0.00"

    widths = [10, 28, 14, 30, 16, 12, 10] + [16] * (len(headers) - 7)
    for column, width in enumerate(widths, start=1):
        ws.column_dimensions[ws.cell(row=header_row, column=column).column_letter].width = width
    ws.freeze_panes = ws.cell(row=header_row + 1, column=1)
    return wb


async def export_ranking(db: AsyncSession, user: SysUser, comp_id: int) -> Response:
    """把某场比赛的排行榜导出成 xlsx。谁能看排名，谁就能导出（权限和 get_ranking 完全一样）"""
    data = await get_ranking(db, user, comp_id)
    wb = _ranking_workbook(data, user.role == "admin")
    buffer = BytesIO()
    wb.save(buffer)
    filename = f"{data.comp_name}-比赛排名.xlsx"
    return Response(
        content=buffer.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )
