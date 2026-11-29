import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, ForbiddenError, NotFoundError
from app.modules.apply_team import repository
from app.modules.apply_team.models import ApplyTeam
from app.modules.apply_team.schemas import (
    MyTeamItem,
    MyTeamMemberItem,
    TeamCreateRequest,
    TeamCreateResponse,
    TeamMemberItem,
)
from app.modules.competition import repository as competition_repository
from app.modules.sys_user import repository as user_repository
from app.modules.sys_user.models import SysUser
from app.modules.team_member import repository as team_member_repository

logger = logging.getLogger(__name__)


async def create_team(db: AsyncSession, user: SysUser, req: TeamCreateRequest) -> TeamCreateResponse:
    """学生创建队伍：角色校验 -> 比赛校验 -> 成员校验 -> 原子写入。

    队长自己也写一条 team_member（member_role='leader'）；指导老师同样写入
    team_member（member_role='teacher'），第一位导师同时记到 apply_team.teacher_user_id。
    """
    if user.role != "student":
        raise ForbiddenError("只有学生可以创建队伍")

    # 去重（保序），并处理自己出现在队友/老师列表里的情况
    member_ids = list(dict.fromkeys(req.member_ids))
    teacher_ids = list(dict.fromkeys(req.teacher_ids))
    if user.id in member_ids:
        raise BadRequestError("队长不需要把自己添加为队友")
    if user.id in teacher_ids:
        raise BadRequestError("队长不能同时担任指导老师")

    # 比赛项目校验（选填，填了就必须处于“报名中”阶段——含存在性/发布状态/申报期/人数上限的等价判断）
    competition = None
    if req.comp_id is not None:
        competition = await competition_repository.get_by_id(db, req.comp_id)
        if competition is None or competition.is_deleted == 1:
            raise NotFoundError("比赛项目不存在")
        if competition.phase != "报名中":
            raise BadRequestError("该比赛当前不在申报期，无法创建队伍")
        if len(member_ids) > competition.max_members:
            raise BadRequestError(f"该比赛每队最多 {competition.max_members} 名队友")
        if len(teacher_ids) > competition.max_teachers:
            raise BadRequestError(f"该比赛最多 {competition.max_teachers} 名指导老师")
        # 同一比赛每人只能报一支队伍（队长和队友都算；指导老师不限，可带同赛多队）
        applied_ids = await repository.get_student_user_ids_by_comp(db, req.comp_id)
        conflict_ids = {user.id, *member_ids} & applied_ids
        if conflict_ids:
            conflicted = await user_repository.get_by_ids(db, list(conflict_ids))
            names = "、".join(f"{u.real_name}（{u.username}）" for u in conflicted)
            raise BadRequestError(f"{names} 已报名过该比赛，同一比赛每人只能有一支队伍")

    # 队友校验：必须都是正常状态的学生账号
    members = await user_repository.get_by_ids(db, member_ids)
    if len(members) != len(member_ids):
        raise BadRequestError("存在无效的队友账号（可能未注册或已被删除）")
    for m in members:
        if m.role != "student" or m.status != 1:
            raise BadRequestError(f"{m.real_name}（{m.username}）不是可组队的学生账号")

    # 指导老师校验：必须都是正常状态的教师账号
    teachers = await user_repository.get_by_ids(db, teacher_ids)
    if len(teachers) != len(teacher_ids):
        raise BadRequestError("存在无效的指导老师账号（可能未注册或已被删除）")
    for t in teachers:
        if t.role != "teacher" or t.status != 1:
            raise BadRequestError(f"{t.real_name}（{t.username}）不是可担任指导老师的教师账号")

    team = ApplyTeam(
        team_name=req.team_name.strip(),
        comp_id=req.comp_id,
        leader_user_id=user.id,
        teacher_user_id=teacher_ids[0],
        apply_status="draft",
    )
    member_specs = (
        [(user.id, "leader")]
        + [(mid, "member") for mid in member_ids]
        + [(tid, "teacher") for tid in teacher_ids]
    )
    team = await repository.add_team_with_members(db, team, member_specs)

    name_map = {m.id: m.real_name for m in [*members, *teachers, user]}
    return TeamCreateResponse(
        id=team.id,
        team_name=team.team_name,
        comp_id=team.comp_id,
        apply_status=team.apply_status,
        members=[
            TeamMemberItem(user_id=uid, real_name=name_map[uid], member_role=role)
            for uid, role in member_specs
        ],
    )


async def list_my_teams(db: AsyncSession, user: SysUser) -> list[MyTeamItem]:
    """当前登录用户所属的全部队伍：队长/队员/指导老师三种身份都会返回"""
    pairs = await repository.list_by_user(db, user.id)
    if not pairs:
        return []

    # 一次查齐所有涉及的用户名
    members_by_team: dict[int, list] = {}
    all_user_ids = {user.id}
    comp_ids: list[int] = []
    for team, _role in pairs:
        members_by_team[team.id] = await repository.list_members_by_team(db, team.id)
        all_user_ids.update(m.user_id for m in members_by_team[team.id])
        if team.comp_id:
            comp_ids.append(team.comp_id)
    users = {u.id: u.real_name for u in await user_repository.get_by_ids(db, list(all_user_ids))}

    items: list[MyTeamItem] = []
    for team, my_role in pairs:
        members = members_by_team[team.id]
        comp = (await competition_repository.get_by_id(db, team.comp_id)) if team.comp_id else None
        items.append(
            MyTeamItem(
                id=team.id,
                team_name=team.team_name,
                apply_status=team.apply_status,
                my_role=my_role,
                comp_id=team.comp_id,
                comp_name=comp.comp_name if comp is not None else None,
                comp_phase=comp.phase if comp is not None else None,
                members=[
                    MyTeamMemberItem(
                        user_id=m.user_id,
                        real_name=users.get(m.user_id, "未知用户"),
                        member_role=m.member_role,
                    )
                    for m in members
                ],
            )
        )
    return items
