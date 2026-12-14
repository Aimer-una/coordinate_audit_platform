import logging
import uuid
from datetime import datetime
from pathlib import PurePosixPath
from urllib.parse import quote

from fastapi import Response, UploadFile
from sqlalchemy import case, select, update
from starlette.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import storage
from app.core.config import settings
from app.core.exceptions import BadRequestError, ForbiddenError, NotFoundError
from app.modules.apply_file_version import repository as version_repository
from app.modules.apply_file_version.models import ApplyFileVersion
from app.modules.apply_file_version.service import ALLOWED_EXTS
from app.modules.apply_team import repository
from app.modules.apply_team.models import ApplyTeam
from app.modules.message import repository as message_repository
from app.modules.message.schemas import TeamInviteItem
from app.modules.review_score import service as score_service
from app.modules.apply_team.schemas import (
    ApplicationShenbaoItem,
    ApplicationTeamItem,
    ApplicationView,
    ApplicationZuozhengItem,
    TeacherTeamItem,
    MemberDetailItem,
    TeacherTeamShenbaoItem,
    TeacherVersionFileItem,
    TeacherVersionHistoryItem,
    MyTeamItem,
    MyTeamPageResponse,
    MyTeamMemberItem,
    TeamCreateRequest,
    TeamCreateResponse,
    TeamMemberItem,
    TeamDetail,
    TeamEventItem,
)
from app.modules.attachment import repository as attachment_repository
from app.modules.attachment.models import Attachment
from app.modules.competition import repository as competition_repository
from app.modules.competition_judge import repository as judge_repository
from app.modules.sys_user import repository as user_repository
from app.modules.sys_user.models import SysUser
from app.modules.team_member import repository as team_member_repository
from app.modules.team_member.models import TeamMember

logger = logging.getLogger(__name__)


async def check_team_fits_competition(
    db: AsyncSession,
    comp_id: int,
    student_ids: list[int],
    teacher_ids: list[int],
    exclude_team_id: int | None = None,
) -> None:
    """校验一支队伍能否关联到某比赛，不满足就抛 400/404。
    创建队伍、绑定/更换比赛、同意入队邀请共用。

    student_ids 是队长 + 队友；指导老师不算占名额（一个老师可以带同一比赛的多支队伍）。
    exclude_team_id：同意入队邀请时传队伍 id —— 这支队伍本来就关联着该比赛，
    它自己的成员不算「已报名过该比赛」，否则谁都无法同意邀请。
    """
    competition = await competition_repository.get_by_id(db, comp_id)
    if competition is None or competition.is_deleted == 1:
        raise NotFoundError("比赛项目不存在")
    if competition.phase != "报名中":
        raise BadRequestError("该比赛当前不在申报期，无法关联")
    if len(student_ids) - 1 > competition.max_members:
        raise BadRequestError(f"该比赛每队最多 {competition.max_members} 名队友")
    if len(teacher_ids) > competition.max_teachers:
        raise BadRequestError(f"该比赛最多 {competition.max_teachers} 名指导老师")
    await check_teachers_not_judges(db, comp_id, teacher_ids)
    # 同一比赛每人只能报一支队伍（队长和队友都算）
    applied_ids = await repository.get_student_user_ids_by_comp(db, comp_id)
    if exclude_team_id is not None:
        own_rows = await repository.list_members_by_team(db, exclude_team_id)
        applied_ids -= {m.user_id for m in own_rows}
    conflict_ids = set(student_ids) & applied_ids
    if conflict_ids:
        conflicted = await user_repository.get_by_ids(db, list(conflict_ids))
        names = "、".join(f"{u.real_name}（{u.username}）" for u in conflicted)
        raise BadRequestError(f"{names} 已报名过该比赛，同一比赛每人只能有一支队伍")


async def check_teachers_not_judges(db: AsyncSession, comp_id: int, teacher_ids: list[int]) -> None:
    """该比赛的评委不能再担任该比赛的队伍的指导老师。

    创建队伍、绑定/更换比赛、同意邀请走 check_team_fits_competition，队长发邀请单独调这个函数。
    """
    if not teacher_ids:
        return
    hit = set(teacher_ids) & await judge_repository.judge_user_ids(db, comp_id)
    if hit:
        conflicted = await user_repository.get_by_ids(db, list(hit))
        names = "、".join(f"{u.real_name}（{u.username}）" for u in conflicted)
        raise BadRequestError(f"{names} 是该比赛的评委，不能再担任该比赛的指导老师")


async def create_team(db: AsyncSession, user: SysUser, req: TeamCreateRequest) -> TeamCreateResponse:
    """学生创建队伍：角色校验 -> 比赛校验 -> 账号校验 -> 写入队伍 -> 给队友/老师发邀请。

    队伍里一开始只有队长一个人（team_member 里只有 leader 这一条）；选好的队友和
    指导老师会收到邀请，对方点同意后才写入 team_member 并加入队伍。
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
    if req.comp_id is not None:
        await check_team_fits_competition(db, req.comp_id, [user.id, *member_ids], teacher_ids)

    await validate_member_accounts(db, member_ids, teacher_ids)

    # 队伍里一开始只有队长一个人；选好的队友和指导老师收到邀请，同意后才加入
    team = ApplyTeam(
        team_name=req.team_name.strip(),
        comp_id=req.comp_id,
        leader_user_id=user.id,
        # 第一位同意邀请的指导老师会记到这里
        teacher_user_id=None,
        apply_status="draft",
    )
    team = await repository.add_team_with_members(db, team, [(user.id, "leader")])

    # 延迟导入：message.service 会用到本文件的校验函数，放在模块顶部会循环导入
    from app.modules.message import service as message_service

    await message_service.invite_members(db, user, team.id, member_ids, teacher_ids, accounts_checked=True)
    return TeamCreateResponse(
        id=team.id,
        team_name=team.team_name,
        comp_id=team.comp_id,
        apply_status=team.apply_status,
        members=[TeamMemberItem(user_id=user.id, real_name=user.real_name, member_role="leader")],
    )


async def validate_member_accounts(db: AsyncSession, member_ids: list[int], teacher_ids: list[int]) -> None:
    """队友必须都是正常状态的学生账号，指导老师必须都是正常状态的教师账号；不满足就抛 400。

    创建队伍和队长发邀请时共用。
    """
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


# 比赛到了这两个阶段就算评审结束（和排行榜的规则一致）
FINISHED_PHASES = ("已结束", "已关闭")


async def list_my_teams(
    db: AsyncSession,
    user: SysUser,
    page: int | None = None,
    page_size: int = 10,
    status: str | None = None,
) -> list[MyTeamItem] | MyTeamPageResponse:
    """当前登录用户所属的队伍：队长/队员/指导老师三种身份都会返回。

    传 page 时只返回第 page 页的 page_size 支，外加总数；不传则返回全部（旧用法，保持不变）。
    传 status 就只看这个申报状态的队伍，不传为全部。
    """
    offset = (page - 1) * page_size if page is not None else None
    pairs = await repository.list_by_user(db, user.id, offset, page_size, status)
    total = await repository.count_by_user(db, user.id, status) if page is not None else len(pairs)
    if not pairs:
        # 分页时要保持 {total, items} 的结构（total 是 0），不能返回空列表，否则前端读不到 items
        return MyTeamPageResponse(total=0, items=[]) if page is not None else []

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

    # 已评审结束的比赛：把各队最终分数查出来，卡片上直接显示（算法和排行榜一致）
    final_scores: dict[int, dict[int, float]] = {}
    for comp_id in set(comp_ids):
        comp = await competition_repository.get_by_id(db, comp_id)
        if comp is not None and comp.phase in FINISHED_PHASES:
            final_scores[comp_id] = await score_service.final_scores_by_team(db, comp_id)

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
                reject_reason=team.reject_reason,
                # 没通过申报的队伍不会被评审，也就没有分数
                final_score=(
                    final_scores.get(team.comp_id, {}).get(team.id) if team.apply_status == "teacher_pass" else None
                ),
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
    return MyTeamPageResponse(total=total, items=items) if page is not None else items


async def _invite_items(db: AsyncSession, team_id: int) -> list[TeamInviteItem]:
    """队伍的邀请记录：每个人当前的状态。

    pending 待确认 / accepted 已同意 / rejected 已拒绝 / left 已退出 / kicked 已移出；
    撤回和失效的不再展示。
    """
    invites = [
        m
        for m in await message_repository.list_by_team(db, team_id)
        if m.status in ("pending", "accepted", "rejected", "left", "kicked")
    ]
    user_ids = [m.receiver_user_id for m in invites]
    users = {u.id: u.real_name for u in await user_repository.get_by_ids(db, user_ids)}
    return [
        TeamInviteItem(
            message_id=m.id,
            user_id=m.receiver_user_id,
            real_name=users.get(m.receiver_user_id, "未知用户"),
            invite_role=m.invite_role,
            status=m.status,
            reject_reason=m.reject_reason,
            create_time=m.create_time,
        )
        for m in invites
    ]


async def _team_events(db: AsyncSession, team_id: int) -> list[TeamEventItem]:
    """队伍动态：把退出 / 被移出 / 队长转让的通知拼成队伍视角的句子。

    通知表里的 content 是写给收消息的人看的（主语是「你」），放到队伍页面会读不通，
    所以这里按「谁对谁做了什么」重新拼一句，名字取不到时用「未知用户」。
    """
    rows = await message_repository.list_events_by_team(db, team_id)
    user_ids = {uid for m in rows for uid in (m.sender_user_id, m.receiver_user_id) if uid is not None}
    users = {u.id: u.real_name for u in await user_repository.get_by_ids(db, list(user_ids))}

    def name(uid):
        return users.get(uid, "未知用户")

    items = []
    for m in rows:
        if m.msg_type == "team_kicked":
            text = f"{name(m.receiver_user_id)} 被 {name(m.sender_user_id)} 移出队伍"
        elif m.invite_role == "leader":
            # 队长转让：发消息的是原队长，收消息的是接任的新队长
            text = f"{name(m.sender_user_id)} 把队长转让给 {name(m.receiver_user_id)}，并退出了队伍"
        else:
            text = f"{name(m.sender_user_id)} 退出了队伍"
        items.append(TeamEventItem(event_type=m.msg_type, text=text, create_time=m.create_time))
    return items


def _team_detail(
    team: ApplyTeam,
    my_role: str,
    comp,
    members,
    users,
    invitations: list[TeamInviteItem],
    events: list[TeamEventItem],
) -> TeamDetail:
    """队伍详情；can_change_comp 表示当前用户能不能给队伍绑定/更换比赛"""
    return TeamDetail(
        id=team.id,
        team_name=team.team_name,
        apply_status=team.apply_status,
        my_role=my_role,
        comp_id=team.comp_id,
        comp_name=comp.comp_name if comp is not None else None,
        comp_phase=comp.phase if comp is not None else None,
        members=[
            MyTeamMemberItem(
                user_id=m.user_id, real_name=users.get(m.user_id, "未知用户"), member_role=m.member_role
            )
            for m in members
        ],
        create_time=team.create_time,
        # 没提交过申报（draft）才能换比赛；提交过以后材料和历史版本都挂在这个比赛下
        can_change_comp=my_role == "leader" and team.apply_status == "draft",
        invitations=invitations,
        events=events,
    )


async def get_team_detail(db: AsyncSession, user: SysUser, team_id: int) -> TeamDetail:
    """队伍详情：队伍里的成员（队长/队友/指导老师）都能看"""
    team = await _get_team_or_404(db, team_id)
    role = await team_member_repository.get_role(db, team_id, user.id)
    if role is None and user.role != "admin":
        raise ForbiddenError("你不在该队伍中")
    member_rows = await repository.list_members_by_team(db, team_id)
    users = {u.id: u.real_name for u in await user_repository.get_by_ids(db, [m.user_id for m in member_rows])}
    comp = (await competition_repository.get_by_id(db, team.comp_id)) if team.comp_id else None
    return _team_detail(
        team, role, comp, member_rows, users, await _invite_items(db, team_id), await _team_events(db, team_id)
    )


async def set_team_competition(
    db: AsyncSession, user: SysUser, team_id: int, comp_id: int
) -> TeamDetail:
    """队长给队伍绑定/更换比赛：只能队长操作，且队伍还没提交过申报（draft）"""
    team = await _get_team_or_404(db, team_id)
    if user.role != "admin" and await team_member_repository.get_role(db, team_id, user.id) != "leader":
        raise ForbiddenError("只有队长可以给队伍选择比赛")
    if team.apply_status != "draft":
        raise BadRequestError("队伍已提交过申报，不能再更换比赛")
    if team.comp_id == comp_id:
        raise BadRequestError("队伍已经关联了该比赛")
    member_rows = await repository.list_members_by_team(db, team_id)
    student_ids = [team.leader_user_id] + [
        m.user_id for m in member_rows if m.member_role == "member"
    ]
    teacher_ids = [m.user_id for m in member_rows if m.member_role == "teacher"]
    await check_team_fits_competition(db, comp_id, student_ids, teacher_ids)
    # 还没答复邀请的老师也要查：不然等对方点同意时才发现他是这个比赛的评委
    pending_teachers = [
        m.receiver_user_id
        for m in await message_repository.list_by_team(db, team_id)
        if m.msg_type == "team_invite" and m.invite_role == "teacher" and m.status == "pending"
    ]
    await check_teachers_not_judges(db, comp_id, pending_teachers)

    old_comp_id = team.comp_id
    team.comp_id = comp_id
    await db.commit()
    logger.info("队伍 %d（%s）关联比赛：%s -> %d", team.id, team.team_name, old_comp_id, comp_id)
    comp = await competition_repository.get_by_id(db, comp_id)
    users = {u.id: u.real_name for u in await user_repository.get_by_ids(db, [m.user_id for m in member_rows])}
    return _team_detail(
        team, "leader", comp, member_rows, users, await _invite_items(db, team_id), await _team_events(db, team_id)
    )


async def _another_teacher_id(db: AsyncSession, team_id: int) -> int | None:
    """队伍里还留在队里的任意一位指导老师（优先 id 最小的），没有则 None"""
    rows = await repository.list_members_by_team(db, team_id)
    teachers = [m.user_id for m in rows if m.member_role == "teacher"]
    return teachers[0] if teachers else None


async def _ensure_members_editable(db: AsyncSession, user: SysUser, team_id: int) -> tuple[ApplyTeam, str]:
    """移出成员 / 退出队伍的公共校验：队伍存在 → 调用者在队伍中 → 队伍还没提交过申报。

    返回 (队伍, 调用者在队伍里的身份)。
    """
    team = await _get_team_or_404(db, team_id)
    role = await team_member_repository.get_role(db, team_id, user.id)
    if role is None and user.role != "admin":
        raise ForbiddenError("你不在这个队伍中")
    if team.apply_status != "draft":
        # 老师审的是「这几个人组成的队伍」的材料，提交后成员就固定了
        raise BadRequestError("队伍已提交过申报，成员不能再变动")
    return team, role


async def remove_member(db: AsyncSession, user: SysUser, team_id: int, member_user_id: int) -> TeamDetail:
    """队长把某位成员移出队伍：只能队长操作，且队伍还没提交过申报。被移出的人会收到一条通知"""
    team, _ = await _ensure_members_editable(db, user, team_id)
    if user.role != "admin" and await team_member_repository.get_role(db, team_id, user.id) != "leader":
        raise ForbiddenError("只有队长可以移出成员")
    target_role = await team_member_repository.get_role(db, team_id, member_user_id)
    if target_role is None:
        raise NotFoundError("该用户不在这支队伍中")
    if target_role == "leader":
        raise BadRequestError("队长不能移出自己，请使用「退出队伍」")

    await team_member_repository.soft_delete(db, team_id, member_user_id)
    await message_repository.mark_member_gone(db, team_id, member_user_id, "kicked")
    # 被移出的正好是队伍登记的指导老师时，换成队伍里剩下的另一位老师
    if team.teacher_user_id == member_user_id:
        team.teacher_user_id = await _another_teacher_id(db, team_id)
    db.add(
        message_repository.new_notification(
            receiver_user_id=member_user_id,
            sender_user_id=user.id,
            msg_type="team_kicked",
            team_id=team_id,
            invite_role=target_role,
            content="你已被队长移出队伍",
        )
    )
    await db.commit()
    logger.info("队伍 %d（%s）的成员 %d 被队长移出", team.id, team.team_name, member_user_id)
    return await get_team_detail(db, user, team_id)


async def leave_team(db: AsyncSession, user: SysUser, team_id: int, new_leader_user_id: int | None) -> None:
    """退出队伍：队伍里任何人都能退。队长退出前必须选一名队友接任，否则队伍就没有人了。

    - 队员 / 指导老师退出：队长收到「xx 退出了队伍」
    - 队长退出：接任的队友收到「xx 把队长转让给你，并退出了队伍」
    """
    team, my_role = await _ensure_members_editable(db, user, team_id)
    my_role = my_role or "leader"
    new_leader_role = None
    if my_role == "leader":
        # 接任者必须是队伍里现任的队友（队长只能是学生，所以指导老师不能接任）
        new_leader_role = (
            await team_member_repository.get_role(db, team_id, new_leader_user_id)
            if new_leader_user_id is not None
            else None
        )
        if new_leader_role != "member":
            raise BadRequestError("队长退出前必须选择一名队友接任队长")
        await team_member_repository.update_role(db, team_id, new_leader_user_id, "leader")
        team.leader_user_id = new_leader_user_id
        db.add(
            message_repository.new_notification(
                receiver_user_id=new_leader_user_id,
                sender_user_id=user.id,
                msg_type="team_left",
                team_id=team_id,
                invite_role="leader",
                content=f"{user.real_name} 把队长转让给你，并退出了队伍",
            )
        )
    else:
        db.add(
            message_repository.new_notification(
                receiver_user_id=team.leader_user_id,
                sender_user_id=user.id,
                msg_type="team_left",
                team_id=team_id,
                invite_role=my_role,
                content=f"{user.real_name} 退出了队伍",
            )
        )

    await team_member_repository.soft_delete(db, team_id, user.id)
    await message_repository.mark_member_gone(db, team_id, user.id, "left")
    if team.teacher_user_id == user.id:
        team.teacher_user_id = await _another_teacher_id(db, team_id)
    await db.commit()
    logger.info("用户 %d 退出了队伍 %d（%s），身份 %s", user.id, team.id, team.team_name, my_role)


async def dissolve_team(db: AsyncSession, user: SysUser, team_id: int) -> None:
    """队长解散队伍：只允许在「队伍里只剩队长一个人、且没提交过申报」时使用。

    这种队伍没有任何连带的东西：成员只有队长，只需要把还没处理的邀请作废。
    """
    team, _ = await _ensure_members_editable(db, user, team_id)
    if user.role != "admin" and await team_member_repository.get_role(db, team_id, user.id) != "leader":
        raise ForbiddenError("只有队长可以解散队伍")
    member_rows = await repository.list_members_by_team(db, team_id)
    if len(member_rows) > 1:
        raise BadRequestError("队伍里还有其他成员，不能解散；可以先移出成员或转让队长后退出")

    team.is_deleted = 1
    for row in member_rows:
        row.is_deleted = 1
    # 还没处理的邀请一并作废，对方那边显示为「已撤回」
    now = datetime.now()
    for invitation in await message_repository.list_by_team(db, team_id):
        if invitation.status == "pending":
            invitation.status = "cancelled"
            invitation.handle_time = now
    await db.commit()
    logger.info("队伍 %d（%s）已解散", team.id, team.team_name)


async def _get_team_or_404(db: AsyncSession, team_id: int) -> ApplyTeam:
    team = await repository.get_by_id(db, team_id)
    if team is None or team.is_deleted == 1:
        raise NotFoundError("队伍不存在")
    return team


async def get_application(db: AsyncSession, user: SysUser, comp_id: int) -> ApplicationView:
    """比赛申报页聚合视图：比赛信息 + 我在该比赛的队伍（若有）+ 当前申报书。

    学生不可见未发布/手动关闭/已结束的比赛（与比赛列表的过滤口径一致）。
    """
    comp = await competition_repository.get_by_id(db, comp_id)
    if user.role != "admin":
        if (
            comp is None
            or comp.is_deleted == 1
            or comp.status in ("draft", "closed")
            or comp.phase == "已结束"
        ):
            raise NotFoundError("比赛不存在或已结束")
    elif comp is None or comp.is_deleted == 1:
        raise NotFoundError("比赛项目不存在")

    pair = await repository.get_my_team_for_comp(db, user.id, comp_id)
    team, my_role = pair if pair else (None, None)

    members: list[MyTeamMemberItem] = []
    team_item = None
    shenbao_item = None
    zuozheng_items: list[ApplicationZuozhengItem] = []
    if team is not None:
        member_rows = await repository.list_members_by_team(db, team.id)
        user_ids = list({m.user_id for m in member_rows} | {user.id})
        users = {u.id: u.real_name for u in await user_repository.get_by_ids(db, user_ids)}
        members = [
            MyTeamMemberItem(
                user_id=m.user_id, real_name=users.get(m.user_id, "未知用户"), member_role=m.member_role
            )
            for m in member_rows
        ]
        team_item = ApplicationTeamItem(
            id=team.id,
            team_name=team.team_name,
            apply_status=team.apply_status,
            my_role=my_role,
            my_user_id=user.id,
            reject_reason=team.reject_reason,
            members=members,
        )
        shenbao = await attachment_repository.get_current_shenbao(db, team.id)
        if shenbao is not None:
            version = await version_repository.get_by_id(db, shenbao.version_id)
            shenbao_item = ApplicationShenbaoItem(
                attachment_id=shenbao.id,
                file_name=shenbao.file_name,
                file_size=shenbao.file_size,
                version_no=version.version_no if version else "",
                create_time=shenbao.create_time,
            )
        zuozheng_rows = await attachment_repository.list_current_zuozheng(db, team.id)
        zuozheng_items = [
            ApplicationZuozhengItem(
                attachment_id=a.id,
                file_name=a.file_name,
                file_size=a.file_size,
                file_type=a.file_type,
                create_time=a.create_time,
            )
            for a in zuozheng_rows
        ]
    return ApplicationView(
        comp_id=comp_id,
        comp_name=comp.comp_name,
        comp_phase=comp.phase,
        team=team_item,
        shenbao=shenbao_item,
        zuozheng=zuozheng_items,
    )


async def _validate_upload_file(file: UploadFile) -> tuple[str, str, bytes]:
    """公共文件校验：类型白名单 + 大小上限，返回 (file_type, content_type, data)"""
    ext = PurePosixPath(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXTS:
        raise BadRequestError("不支持的文件类型，仅支持 pdf / doc / docx / jpg / png")
    file_type, content_type = ALLOWED_EXTS[ext]
    max_bytes = settings.file.max_size_mb * 1024 * 1024
    if file.size is not None and file.size > max_bytes:
        raise BadRequestError(f"文件大小超过 {settings.file.max_size_mb}MB 上限")
    data = await file.read()
    if len(data) > max_bytes:
        raise BadRequestError(f"文件大小超过 {settings.file.max_size_mb}MB 上限")
    return file_type, content_type, data


async def _ensure_submittable(db: AsyncSession, user: SysUser, team_id: int) -> ApplyTeam:
    """提交申报的公共校验：队伍存在 → 仅队长（管理员放行）→ 已关联比赛且报名中 → 状态允许提交"""
    team = await repository.get_by_id(db, team_id)
    if team is None or team.is_deleted == 1:
        raise NotFoundError("队伍不存在")
    if user.role != "admin":
        role = await team_member_repository.get_role(db, team_id, user.id)
        if role is None:
            raise ForbiddenError("你不在这个队伍中")
        if role != "leader":
            raise ForbiddenError("只有队长可以提交申报")
    if team.comp_id is None:
        raise BadRequestError("该队伍还没有关联比赛项目，不能提交申报")
    comp = await competition_repository.get_by_id(db, team.comp_id)
    if (
        comp is None
        or comp.is_deleted == 1
        or comp.status in ("draft", "closed")
        or comp.phase != "报名中"
    ):
        raise BadRequestError("该比赛已过申报期，不能提交申报")
    if team.apply_status not in ("draft", "teacher_reject"):
        raise BadRequestError("当前状态不允许提交申报")
    # 建队时队伍里只有队长，队友和老师要等邀请被同意；人没齐不能提交
    member_rows = await repository.list_members_by_team(db, team_id)
    if not any(m.member_role == "member" for m in member_rows):
        raise BadRequestError("队伍还没有已同意加入的队友，不能提交申报")
    if not any(m.member_role == "teacher" for m in member_rows):
        raise BadRequestError("队伍还没有已同意加入的指导老师，不能提交申报")
    return team


async def _open_new_version(db: AsyncSession, user: SysUser, team: ApplyTeam, remark: str) -> ApplyFileVersion:
    """封存队伍当前 active 版本，并新建一个 active 版本返回（不 commit，由调用方决定）"""
    count = await version_repository.count_by_team(db, team.id)
    await db.execute(
        update(ApplyFileVersion)
        .where(ApplyFileVersion.team_id == team.id, ApplyFileVersion.status == attachment_repository.STATUS_ACTIVE)
        .values(is_latest=0, status=attachment_repository.STATUS_ARCHIVED)
    )
    version = ApplyFileVersion(
        team_id=team.id,
        version_no=f"v{count + 1}",
        upload_user_id=user.id,
        remark=remark,
        is_latest=1,
        status=attachment_repository.STATUS_ACTIVE,
    )
    db.add(version)
    await db.flush()
    return version


async def _store_attachment(
    db: AsyncSession,
    version: ApplyFileVersion,
    file: UploadFile,
    tag: str,
) -> Attachment:
    """校验并落盘一个上传文件，返回已加入 session 的 Attachment（不 commit）"""
    file_type, content_type, data = await _validate_upload_file(file)
    ext = PurePosixPath(file.filename or "").suffix.lower()
    key = f"attachments/{version.id}/{uuid.uuid4().hex}{ext}"
    await run_in_threadpool(storage.put_object, key, data, content_type)
    attachment = Attachment(
        version_id=version.id,
        file_name=file.filename,
        file_path=key,
        file_type=file_type,
        file_size=len(data),
        tag=tag,
    )
    db.add(attachment)
    return attachment


def _copy_record(db: AsyncSession, version: ApplyFileVersion, att: Attachment) -> None:
    """在新版本里为已有附件建一条记录，指向同一个存储对象（不重复占空间，不 commit）"""
    db.add(
        Attachment(
            version_id=version.id,
            file_name=att.file_name,
            file_path=att.file_path,
            file_type=att.file_type,
            file_size=att.file_size,
            tag=att.tag,
        )
    )


async def submit_application(
    db: AsyncSession,
    user: SysUser,
    team_id: int,
    shenbao_file: UploadFile | None,
    evidence_files: list[UploadFile] | None,
    keep_ids: list[int] | None,
) -> ApplicationView:
    """队长提交申报——学生端所有编辑（移除申报书 / 移除佐证 / 新增佐证）只存在浏览器里，
    直到点提交才调这一个接口，由它一次性生成新版本。老师只看得到提交的结果，
    看不到学生改到一半的中间状态。

    新版本的内容：
    - 申报书：传了新文件用新的；没传则沿用当前版本的申报书；两者都没有则 400
    - 佐证材料：当前版本里 keep_ids 指定的那些（没传 keep_ids = 全部保留）+ 本次新上传的
    旧版本整体封存，原封不动留作历史（老师看到的被驳回的那一版是完整的）。
    """
    team = await _ensure_submittable(db, user, team_id)

    # 必须在封存旧版本之前把当前内容读出来（封存后按 active 就查不到了）
    current_shenbao = await attachment_repository.get_current_shenbao(db, team.id)
    current_zuozheng = await attachment_repository.list_current_zuozheng(db, team.id)
    if shenbao_file is None and current_shenbao is None:
        raise BadRequestError("申报书是必传的，请先选择申报书文件")
    # keep_ids 为空列表表示一份都不留；只有 None 才表示全部保留
    keep = set(keep_ids) if keep_ids is not None else {a.id for a in current_zuozheng}
    kept = [a for a in current_zuozheng if a.id in keep]

    version = await _open_new_version(db, user, team, "提交申报书")
    for att in kept:
        _copy_record(db, version, att)
    if shenbao_file is not None:
        await _store_attachment(db, version, shenbao_file, "申报书")
    else:
        _copy_record(db, version, current_shenbao)
    for f in evidence_files or []:
        await _store_attachment(db, version, f, "佐证材料")
    team.apply_status = "submitted"
    team.reject_reason = None
    await db.commit()
    logger.info(
        "队伍 %d 提交申报（版本 %s）：申报书%s，佐证材料 保留 %d/%d 份 + 新增 %d 份，状态 → submitted",
        team.id,
        version.version_no,
        "已更新" if shenbao_file is not None else "沿用原文件",
        len(kept),
        len(current_zuozheng),
        len(evidence_files or []),
    )
    return await get_application(db, user, team.comp_id)


async def _ensure_can_read_application(db: AsyncSession, user: SysUser, team: ApplyTeam) -> None:
    """谁能看这支队伍的申报材料：队伍成员、管理员、这场比赛的评委（评委打分要看材料）"""
    if user.role == "admin":
        return
    if await team_member_repository.get_role(db, team.id, user.id) is not None:
        return
    if team.comp_id and user.id in await judge_repository.judge_user_ids(db, team.comp_id):
        return
    raise ForbiddenError("你没有权限查看这支队伍的申报材料")


async def _file_response(att: Attachment) -> Response:
    """从对象存储取出附件，按原文件名返回"""
    data = await run_in_threadpool(storage.get_object_bytes, att.file_path)
    content_type = next(
        (ct for label, ct in ALLOWED_EXTS.values() if label == att.file_type),
        "application/octet-stream",
    )
    headers = {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(att.file_name)}"}
    return Response(content=data, media_type=content_type, headers=headers)


async def download_shenbao(db: AsyncSession, user: SysUser, team_id: int) -> Response:
    """下载队伍当前的申报书"""
    team = await repository.get_by_id(db, team_id)
    if team is None or team.is_deleted == 1:
        raise NotFoundError("队伍不存在")
    await _ensure_can_read_application(db, user, team)
    att = await attachment_repository.get_current_shenbao(db, team.id)
    if att is None:
        raise NotFoundError("申报书不存在")
    return await _file_response(att)


async def download_zuozheng(db: AsyncSession, user: SysUser, team_id: int, attachment_id: int) -> Response:
    """下载队伍的一份申报材料。

    不限于当前版本：被替换的申报书、被移除的佐证材料也保留在历史版本里，审核时要能追溯。
    只要求这份附件属于这支队伍的某个版本。
    """
    team = await repository.get_by_id(db, team_id)
    if team is None or team.is_deleted == 1:
        raise NotFoundError("队伍不存在")
    await _ensure_can_read_application(db, user, team)
    att = await attachment_repository.get_by_id(db, attachment_id)
    if att is None:
        raise NotFoundError("附件不存在")
    version = await version_repository.get_by_id(db, att.version_id)
    if version is None or version.team_id != team.id:
        raise NotFoundError("附件不存在")
    return await _file_response(att)


async def _teacher_team_item(db: AsyncSession, team: ApplyTeam) -> TeacherTeamItem:
    """组装老师视角的队伍信息（含成员、关联比赛、当前申报书、驳回理由）"""
    comp = (await competition_repository.get_by_id(db, team.comp_id)) if team.comp_id else None
    member_rows = await repository.list_members_by_team(db, team.id)
    user_ids = list({m.user_id for m in member_rows} | {team.leader_user_id})
    users = {u.id: u.real_name for u in await user_repository.get_by_ids(db, user_ids)}
    members = [
        MyTeamMemberItem(
            user_id=m.user_id, real_name=users.get(m.user_id, "未知用户"), member_role=m.member_role
        )
        for m in member_rows
    ]
    shenbao = await attachment_repository.get_current_shenbao(db, team.id)
    shenbao_item = None
    if shenbao is not None:
        version = await version_repository.get_by_id(db, shenbao.version_id)
        shenbao_item = TeacherTeamShenbaoItem(
            attachment_id=shenbao.id,
            file_name=shenbao.file_name,
            file_size=shenbao.file_size,
            version_no=version.version_no if version else "",
        )
    zuozheng_rows = await attachment_repository.list_current_zuozheng(db, team.id)
    zuozheng_items = [
        ApplicationZuozhengItem(
            attachment_id=a.id,
            file_name=a.file_name,
            file_size=a.file_size,
            file_type=a.file_type,
            create_time=a.create_time,
        )
        for a in zuozheng_rows
    ]
    # 版本历史：申报是多版本的，驳回后重新提交，之前版本的申报书/佐证材料仍要能追溯
    version_items: list[TeacherVersionHistoryItem] = []
    for v in await version_repository.list_by_team(db, team.id):
        atts = await attachment_repository.list_by_version(db, v.id)
        version_items.append(
            TeacherVersionHistoryItem(
                version_id=v.id,
                version_no=v.version_no,
                remark=v.remark,
                create_time=v.create_time,
                is_latest=v.is_latest,
                status=v.status or attachment_repository.STATUS_ARCHIVED,
                files=[
                    TeacherVersionFileItem(
                        attachment_id=a.id,
                        file_name=a.file_name,
                        file_size=a.file_size,
                        file_type=a.file_type or "",
                        tag=a.tag,
                    )
                    for a in atts
                ],
            )
        )
    return TeacherTeamItem(
        id=team.id,
        team_name=team.team_name,
        apply_status=team.apply_status,
        reject_reason=team.reject_reason,
        comp_id=team.comp_id or 0,
        comp_name=comp.comp_name if comp is not None else "未关联比赛",
        comp_phase=comp.phase if comp is not None else "未知",
        members=members,
        shenbao=shenbao_item,
        zuozheng=zuozheng_items,
        versions=version_items,
        create_time=team.create_time,
    )


async def list_teacher_teams(db: AsyncSession, user: SysUser, status: str | None) -> list[TeacherTeamItem]:
    """指导老师视角：我指导的全部队伍（可按申报状态过滤，submitted 即待审核）。

    排序：需要老师处理的在前 —— 待审核 → 已驳回（学生改完会重新提交）→ 草稿中 → 已通过；
    同一状态内按最后更新时间新的在前。
    """
    if user.role not in ("teacher", "admin"):
        raise ForbiddenError("只有指导老师可以访问")
    result = await db.execute(
        select(ApplyTeam)
        .join(TeamMember, TeamMember.team_id == ApplyTeam.id)
        .where(
            TeamMember.user_id == user.id,
            TeamMember.member_role == "teacher",
            TeamMember.is_deleted == 0,
            ApplyTeam.is_deleted == 0,
        )
        .order_by(
            # CASE WHEN：状态是哪个值就得到对应的数字，按数字升序；不在列表里的状态排最后（5）
            case(
                (ApplyTeam.apply_status == "submitted", 1),
                (ApplyTeam.apply_status == "teacher_reject", 2),
                (ApplyTeam.apply_status == "draft", 3),
                (ApplyTeam.apply_status == "teacher_pass", 4),
                else_=5,
            ).asc(),
            ApplyTeam.update_time.desc(),
            ApplyTeam.id.desc(),
        )
    )
    teams = list(result.scalars().all())
    if status:
        teams = [t for t in teams if t.apply_status == status]
    return [await _teacher_team_item(db, t) for t in teams]


async def get_review_detail(db: AsyncSession, user: SysUser, team_id: int) -> TeacherTeamItem:
    """老师查看某支指导队伍的审核详情（成员/申报书/驳回理由）"""
    from app.modules.team_member import repository as team_member_repository

    team = await repository.get_by_id(db, team_id)
    if team is None or team.is_deleted == 1:
        raise NotFoundError("队伍不存在")
    if user.role != "admin":
        role = await team_member_repository.get_role(db, team_id, user.id)
        if role is None:
            raise ForbiddenError("你不在这个队伍中")
        if role != "teacher":
            raise ForbiddenError("只有该队伍的指导老师可以查看审核详情")
    return await _teacher_team_item(db, team)


async def get_member_detail(db: AsyncSession, user: SysUser, team_id: int, member_user_id: int) -> MemberDetailItem:
    """查看队伍里某位成员（学生/老师）的个人信息（届/班级等）：队伍里的成员都能看"""
    team = await repository.get_by_id(db, team_id)
    if team is None or team.is_deleted == 1:
        raise NotFoundError("队伍不存在")
    if user.role != "admin" and await team_member_repository.get_role(db, team_id, user.id) is None:
        raise ForbiddenError("只有该队伍的成员可以查看成员信息")
    # 只能看本队伍成员，防止拿接口扫全站用户
    member_rows = await repository.list_members_by_team(db, team_id)
    member = next((m for m in member_rows if m.user_id == member_user_id), None)
    if member is None:
        raise NotFoundError("该成员不在这支队伍中")
    target_users = await user_repository.get_by_ids(db, [member_user_id])
    target = target_users[0] if target_users else None
    if target is None:
        raise NotFoundError("用户不存在")
    return MemberDetailItem(
        user_id=target.id,
        username=target.username,
        real_name=target.real_name,
        member_role=member.member_role,
        academy=target.academy,
        grade_year=target.grade_year,
        class_name=target.class_name,
        phone=target.phone,
        email=target.email,
    )


async def approve_application(db: AsyncSession, user: SysUser, team_id: int) -> TeacherTeamItem:
    """指导老师通过申报：队伍状态 submitted → teacher_pass"""
    from app.modules.team_member import repository as team_member_repository

    team = await repository.get_by_id(db, team_id)
    if team is None or team.is_deleted == 1:
        raise NotFoundError("队伍不存在")
    if user.role != "admin":
        role = await team_member_repository.get_role(db, team_id, user.id)
        if role is None or role != "teacher":
            raise ForbiddenError("只有该队伍的指导老师可以审核")
    if team.apply_status != "submitted":
        raise BadRequestError("该队伍当前不在待审核状态（已提交申报后才能审核）")
    team.apply_status = "teacher_pass"
    await db.commit()
    logger.info("队伍 %d（%s）申报通过指导老师审核", team.id, team.team_name)
    return await _teacher_team_item(db, team)


async def reject_application(
    db: AsyncSession, user: SysUser, team_id: int, reject_reason: str
) -> TeacherTeamItem:
    """指导老师驳回申报：队伍状态 submitted → teacher_reject，记录驳回理由"""
    from app.modules.team_member import repository as team_member_repository

    team = await repository.get_by_id(db, team_id)
    if team is None or team.is_deleted == 1:
        raise NotFoundError("队伍不存在")
    if user.role != "admin":
        role = await team_member_repository.get_role(db, team_id, user.id)
        if role is None or role != "teacher":
            raise ForbiddenError("只有该队伍的指导老师可以审核")
    if team.apply_status != "submitted":
        raise BadRequestError("该队伍当前不在待审核状态（已提交申报后才能审核）")
    reason = reject_reason.strip()
    if not reason:
        raise BadRequestError("驳回理由不能为空")
    team.apply_status = "teacher_reject"
    team.reject_reason = reason
    await db.commit()
    logger.info("队伍 %d（%s）申报被驳回：%s", team.id, team.team_name, reject_reason[:50])
    return await _teacher_team_item(db, team)
