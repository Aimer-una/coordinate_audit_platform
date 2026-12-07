from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, ForbiddenError, NotFoundError
from app.modules.apply_team import repository as team_repository
from app.modules.apply_team import service as team_service
from app.modules.competition import repository as competition_repository
from app.modules.message import repository
from app.modules.message.models import SysMessage
from app.modules.message.schemas import (
    MessageItem,
    MessageListResponse,
    TeamInviteItem,
)
from app.modules.sys_user import repository as user_repository
from app.modules.sys_user.models import SysUser
from app.modules.team_member import repository as team_member_repository
from app.modules.team_member.models import TeamMember

MSG_TEAM_INVITE = "team_invite"
STATUS_PENDING = "pending"
STATUS_ACCEPTED = "accepted"
STATUS_REJECTED = "rejected"
STATUS_CANCELLED = "cancelled"
STATUS_EXPIRED = "expired"


def _now() -> datetime:
    """和项目其它时间保持一致：不带时区的本机时间（数据库里都是 datetime）"""
    return datetime.now()


async def invite_members(
    db: AsyncSession,
    user: SysUser,
    team_id: int,
    member_ids: list[int],
    teacher_ids: list[int],
    accounts_checked: bool = False,
) -> list[TeamInviteItem]:
    """队长邀请队友/指导老师：给每个人发一条待确认的消息，对方同意后才加入队伍。

    accounts_checked=True 表示调用方（创建队伍）已经校验过账号，这里不再重复查。
    """
    if not member_ids and not teacher_ids:
        raise BadRequestError("请至少选择一位要邀请的队友或指导老师")
    team = await team_service._get_team_or_404(db, team_id)
    if user.role != "admin" and await team_member_repository.get_role(db, team_id, user.id) != "leader":
        raise ForbiddenError("只有队长可以邀请成员")
    if team.apply_status != "draft":
        raise BadRequestError("队伍已提交过申报，不能再邀请成员")

    # 去重（保序），并处理队长邀请自己的情况
    member_ids = list(dict.fromkeys(member_ids))
    teacher_ids = list(dict.fromkeys(teacher_ids))
    if user.id in member_ids or user.id in teacher_ids:
        raise BadRequestError("队长已经在队伍中，不需要邀请自己")

    # 已经在队伍里的人不用再邀请；已有待确认邀请的也不重复发
    member_rows = await team_repository.list_members_by_team(db, team_id)
    in_team = {m.user_id for m in member_rows}
    pending_ids = {
        m.receiver_user_id
        for m in await repository.list_by_team(db, team_id)
        if m.status == STATUS_PENDING
    }
    for label, hit in (
        ("已在队伍中", (set(member_ids) | set(teacher_ids)) & in_team),
        ("已收到入队邀请、正在等待确认", (set(member_ids) | set(teacher_ids)) & pending_ids),
    ):
        if hit:
            names = await _names(db, hit)
            raise BadRequestError(f"{names} {label}，不能重复邀请")

    if not accounts_checked:
        await team_service.validate_member_accounts(db, member_ids, teacher_ids)

    # 人数上限：已加入的 + 待确认的邀请 + 这次新邀请的，不能超过比赛设置
    if team.comp_id:
        comp = await competition_repository.get_by_id(db, team.comp_id)
        if comp is not None:
            # 该比赛的评委不能被邀请为指导老师（不在这里拦的话，对方点同意时才报错）
            await team_service.check_teachers_not_judges(db, team.comp_id, teacher_ids)
            limits = (
                ("member", len(member_ids), comp.max_members, "队友"),
                ("teacher", len(teacher_ids), comp.max_teachers, "指导老师"),
            )
            pending_rows = [m for m in await repository.list_by_team(db, team_id) if m.status == STATUS_PENDING]
            for role, new_count, max_count, label in limits:
                joined = sum(1 for m in member_rows if m.member_role == role)
                pending = sum(1 for m in pending_rows if m.invite_role == role)
                if joined + pending + new_count > max_count:
                    raise BadRequestError(
                        f"该比赛每队最多 {max_count} 名{label}"
                        "（已加入和待确认的邀请都算），请减少邀请人数"
                    )

    users = await user_repository.get_by_ids(db, [*member_ids, *teacher_ids])
    now = _now()
    messages = [
        SysMessage(
            receiver_user_id=uid,
            sender_user_id=user.id,
            msg_type=MSG_TEAM_INVITE,
            team_id=team_id,
            invite_role=role,
            status=STATUS_PENDING,
            create_time=now,
        )
        for uid, role in [(mid, "member") for mid in member_ids] + [(tid, "teacher") for tid in teacher_ids]
    ]
    await repository.add_all(db, messages)
    names = {u.id: u.real_name for u in users}
    return [
        TeamInviteItem(
            message_id=m.id,
            user_id=m.receiver_user_id,
            real_name=names.get(m.receiver_user_id, "未知用户"),
            invite_role=m.invite_role,
            status=m.status,
            reject_reason=None,
            create_time=m.create_time,
        )
        for m in messages
    ]


async def cancel_invitation(db: AsyncSession, user: SysUser, team_id: int, message_id: int) -> list[TeamInviteItem]:
    """队长撤回一条还没处理的邀请；返回这支队伍的全部邀请记录"""
    await team_service._get_team_or_404(db, team_id)
    if user.role != "admin" and await team_member_repository.get_role(db, team_id, user.id) != "leader":
        raise ForbiddenError("只有队长可以撤回邀请")
    message = await repository.get_by_id(db, message_id)
    if (
        message is None
        or message.team_id != team_id
        or message.msg_type != MSG_TEAM_INVITE
    ):
        raise NotFoundError("邀请不存在")
    if message.status != STATUS_PENDING:
        raise BadRequestError("该邀请已处理，不能撤回")
    message.status = STATUS_CANCELLED
    message.handle_time = _now()
    await db.commit()
    return await team_service._invite_items(db, team_id)


async def _names(db: AsyncSession, user_ids) -> str:
    """把用户 id 集合拼成「张三（2023001）、李四（2023002）」"""
    users = await user_repository.get_by_ids(db, list(user_ids))
    return "、".join(f"{u.real_name}（{u.username}）" for u in users)


async def _to_item(message: SysMessage, teams: dict, senders: dict, comps: dict) -> MessageItem:
    team = teams.get(message.team_id)
    sender = senders.get(message.sender_user_id)
    comp = comps.get(team.comp_id) if team is not None else None
    return MessageItem(
        id=message.id,
        msg_type=message.msg_type,
        status=message.status,
        is_read=message.is_read or 0,
        create_time=message.create_time,
        handle_time=message.handle_time,
        sender_user_id=message.sender_user_id,
        sender_name=sender.real_name if sender is not None else None,
        team_id=message.team_id,
        team_name=team.team_name if team is not None else None,
        comp_id=team.comp_id if team is not None else None,
        comp_name=comp.comp_name if comp is not None else None,
        invite_role=message.invite_role,
        reject_reason=message.reject_reason,
        content=message.content,
    )


async def list_my_messages(db: AsyncSession, user: SysUser, page: int = 1, page_size: int = 10) -> MessageListResponse:
    """我的消息：待处理的排最前，其余新的在前；按页返回，附带总数、未读数和待处理的邀请数。

    待确认的邀请如果已经没办法同意（队伍提交过申报 / 比赛不在报名期），顺手标成已失效。
    未读数和待处理数是全部消息的统计，不是当前这一页的。
    """
    messages = await repository.list_by_receiver(db, user.id, (page - 1) * page_size, page_size)
    team_ids = {m.team_id for m in messages if m.team_id is not None}
    teams = {}
    for team_id in team_ids:
        team = await team_repository.get_by_id(db, team_id)
        if team is not None and team.is_deleted != 1:
            teams[team_id] = team
    sender_ids = {m.sender_user_id for m in messages if m.sender_user_id is not None}
    senders = {u.id: u for u in await user_repository.get_by_ids(db, list(sender_ids))}
    comps = {}
    for comp_id in {t.comp_id for t in teams.values() if t.comp_id}:
        comp = await competition_repository.get_by_id(db, comp_id)
        if comp is not None:
            comps[comp_id] = comp

    expired = False
    for message in messages:
        if message.status != STATUS_PENDING or message.msg_type != MSG_TEAM_INVITE:
            continue
        team = teams.get(message.team_id)
        comp = comps.get(team.comp_id) if team is not None and team.comp_id else None
        if team is None or team.apply_status != "draft" or (team.comp_id and _comp_closed(comp)):
            message.status = STATUS_EXPIRED
            expired = True
    if expired:
        await db.commit()

    return MessageListResponse(
        items=[await _to_item(m, teams, senders, comps) for m in messages],
        total=await repository.count_by_receiver(db, user.id),
        unread_count=await repository.count_by_receiver(db, user.id, is_read=0),
        pending_count=await repository.count_by_receiver(db, user.id, status=STATUS_PENDING),
    )


def _comp_closed(comp) -> bool:
    """比赛是否已经不能再加入队伍（不存在 / 被删 / 关闭 / 不在报名期）"""
    return comp is None or comp.is_deleted == 1 or comp.status in ("draft", "closed") or comp.phase != "报名中"


async def count_unread(db: AsyncSession, user: SysUser) -> int:
    """未读消息数（布局上的红点用）"""
    result = await db.execute(
        select(SysMessage.id).where(SysMessage.receiver_user_id == user.id, SysMessage.is_read == 0)
    )
    return len(result.all())


async def mark_all_read(db: AsyncSession, user: SysUser) -> None:
    await repository.mark_all_read(db, user.id)


async def _pending_invite(db: AsyncSession, user: SysUser, message_id: int) -> SysMessage:
    """取出属于当前用户、还没处理的邀请，否则抛 404/400"""
    message = await repository.get_by_id(db, message_id)
    if (
        message is None
        or message.receiver_user_id != user.id
        or message.msg_type != MSG_TEAM_INVITE
    ):
        raise NotFoundError("邀请不存在")
    if message.status != STATUS_PENDING:
        raise BadRequestError("该邀请已处理或已失效")
    return message


async def accept_invitation(db: AsyncSession, user: SysUser, message_id: int) -> MessageItem:
    """同意入队邀请：校验通过后把这个人写进 team_member。

    「同一比赛每人只能一队」在这里再查一次：发邀请时对方可能还没参加任何队伍，
    等到点同意时也许已经加入了同一比赛的另一支队伍。
    """
    message = await _pending_invite(db, user, message_id)
    team = await team_service._get_team_or_404(db, message.team_id)
    want_teacher = message.invite_role == "teacher"
    # 邀请发出后账号角色可能变过（或被别的方式伪造），再确认一次身份对得上
    if user.role != ("teacher" if want_teacher else "student"):
        raise ForbiddenError("你的账号身份和这条邀请不符，无法加入")
    if await team_member_repository.get_role(db, team.id, user.id) is not None:
        raise BadRequestError("你已经在该队伍中")

    # 队伍提交过申报、或比赛不在报名期：邀请作废
    if team.apply_status != "draft":
        await _expire(db, message)
        raise BadRequestError("该队伍已提交申报，无法再加入")
    if team.comp_id:
        comp = await competition_repository.get_by_id(db, team.comp_id)
        if _comp_closed(comp):
            await _expire(db, message)
            raise BadRequestError("该比赛已不在报名期，邀请已失效")

    member_rows = await team_repository.list_members_by_team(db, team.id)
    student_ids = [team.leader_user_id] + [m.user_id for m in member_rows if m.member_role == "member"]
    teacher_ids = [m.user_id for m in member_rows if m.member_role == "teacher"]
    if want_teacher:
        teacher_ids = [*teacher_ids, user.id]
    else:
        student_ids = [*student_ids, user.id]
    if team.comp_id:
        await team_service.check_team_fits_competition(
            db, team.comp_id, student_ids, teacher_ids, exclude_team_id=team.id
        )

    db.add(TeamMember(team_id=team.id, user_id=user.id, member_role=message.invite_role))
    # 第一位同意邀请的指导老师记为队伍的指导老师
    if want_teacher and team.teacher_user_id is None:
        team.teacher_user_id = user.id
    message.status = STATUS_ACCEPTED
    message.is_read = 1
    message.handle_time = _now()
    await db.commit()
    return await _to_item(
        message, {team.id: team}, {user.id: user}, await _load_comps(db, [team])
    )


async def reject_invitation(db: AsyncSession, user: SysUser, message_id: int, reject_reason: str | None) -> MessageItem:
    """拒绝入队邀请：理由选填，队长在队伍详情页能看到"""
    message = await _pending_invite(db, user, message_id)
    message.status = STATUS_REJECTED
    message.reject_reason = (reject_reason or "").strip() or None
    message.is_read = 1
    message.handle_time = _now()
    await db.commit()
    team = await team_repository.get_by_id(db, message.team_id)
    sender = (await user_repository.get_by_ids(db, [message.sender_user_id]))[0] if message.sender_user_id else None
    senders = {sender.id: sender} if sender is not None else {}
    return await _to_item(message, {team.id: team} if team else {}, senders, await _load_comps(db, [team] if team else []))


async def _expire(db: AsyncSession, message: SysMessage) -> None:
    message.status = STATUS_EXPIRED
    message.handle_time = _now()
    await db.commit()


async def _load_comps(db: AsyncSession, teams: list) -> dict:
    comps = {}
    for team in teams:
        if team is not None and team.comp_id and team.comp_id not in comps:
            comp = await competition_repository.get_by_id(db, team.comp_id)
            if comp is not None:
                comps[team.comp_id] = comp
    return comps
