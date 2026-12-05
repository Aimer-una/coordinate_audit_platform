import logging
import uuid
from pathlib import PurePosixPath
from urllib.parse import quote

from fastapi import Response, UploadFile
from sqlalchemy import select, update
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
    MyTeamMemberItem,
    TeamCreateRequest,
    TeamCreateResponse,
    TeamMemberItem,
)
from app.modules.attachment import repository as attachment_repository
from app.modules.attachment.models import Attachment
from app.modules.competition import repository as competition_repository
from app.modules.sys_user import repository as user_repository
from app.modules.sys_user.models import SysUser
from app.modules.team_member import repository as team_member_repository
from app.modules.team_member.models import TeamMember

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


async def _ensure_leader_in_apply_phase(db: AsyncSession, user: SysUser, team_id: int) -> ApplyTeam:
    """上传/删除材料的公共校验：队伍存在 → 仅队长（管理员放行）→ 已关联比赛且处于报名中"""
    team = await repository.get_by_id(db, team_id)
    if team is None or team.is_deleted == 1:
        raise NotFoundError("队伍不存在")
    if user.role != "admin":
        role = await team_member_repository.get_role(db, team_id, user.id)
        if role is None:
            raise ForbiddenError("你不在这个队伍中")
        if role != "leader":
            raise ForbiddenError("只有队长可以修改申报材料")
    if team.comp_id is None:
        raise BadRequestError("该队伍还没有关联比赛项目，不能上传申报材料")
    comp = await competition_repository.get_by_id(db, team.comp_id)
    if (
        comp is None
        or comp.is_deleted == 1
        or comp.status in ("draft", "closed")
        or comp.phase != "报名中"
    ):
        raise BadRequestError("该比赛已过申报期，不能上传或修改申报材料")
    return team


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


async def submit_application(
    db: AsyncSession,
    user: SysUser,
    team_id: int,
    shenbao_file: UploadFile,
    evidence_files: list[UploadFile] | None,
) -> ApplicationView:
    """队长一次性提交申报：申报书（必传）+ 佐证材料（可选，可多个）。

    一个事务完成：新版本 + 申报书附件 + 佐证附件 + 状态 draft/teacher_reject → submitted，
    避免申报书传完还要再单独点一次佐证上传按钮。
    """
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
    if comp is None or comp.is_deleted == 1 or comp.status in ("draft", "closed") or comp.phase == "已结束":
        raise BadRequestError("该比赛已过申报期，不能提交申报")
    if comp.phase != "报名中":
        raise BadRequestError("该比赛已过申报期，不能提交申报")
    if team.apply_status == "submitted":
        raise BadRequestError("申报已提交，请先删除现有申报书再重新提交")
    if team.apply_status not in ("draft", "teacher_reject"):
        raise BadRequestError("当前状态不允许修改申报材料")

    # 申报书与佐证材料走同一套类型/大小校验
    shenbao_type, shenbao_ct, shenbao_data = await _validate_upload_file(shenbao_file)
    evidence_specs: list[tuple[str, str, bytes, UploadFile]] = []
    for f in evidence_files or []:
        evidence_specs.append((*await _validate_upload_file(f), f))

    # 每次提交申报 = 一个新的 active 版本；旧的 active 版本封存（文件保留，老师可追溯）
    count = await version_repository.count_by_team(db, team.id)
    await db.execute(
        update(ApplyFileVersion)
        .where(ApplyFileVersion.team_id == team.id, ApplyFileVersion.is_latest == 1)
        .values(is_latest=0, status=attachment_repository.STATUS_ARCHIVED)
    )
    version = ApplyFileVersion(
        team_id=team.id,
        version_no=f"v{count + 1}",
        upload_user_id=user.id,
        remark="提交申报书",
        is_latest=1,
        status=attachment_repository.STATUS_ACTIVE,
    )
    db.add(version)
    await db.flush()
    ext = PurePosixPath(shenbao_file.filename or "").suffix.lower()
    shenbao_key = f"attachments/{version.id}/{uuid.uuid4().hex}{ext}"
    await run_in_threadpool(storage.put_object, shenbao_key, shenbao_data, shenbao_ct)
    db.add(
        Attachment(
            version_id=version.id,
            file_name=shenbao_file.filename,
            file_path=shenbao_key,
            file_type=shenbao_type,
            file_size=len(shenbao_data),
            tag="申报书",
        )
    )
    for f_type, f_ct, f_data, f in evidence_specs:
        f_ext = PurePosixPath(f.filename or "").suffix.lower()
        key = f"attachments/{version.id}/{uuid.uuid4().hex}{f_ext}"
        await run_in_threadpool(storage.put_object, key, f_data, f_ct)
        db.add(
            Attachment(
                version_id=version.id,
                file_name=f.filename,
                file_path=key,
                file_type=f_type,
                file_size=len(f_data),
                tag="佐证材料",
            )
        )
    team.apply_status = "submitted"
    team.reject_reason = None
    await db.commit()
    logger.info(
        "队伍 %d 一次性提交申报（版本 v%d，申报书 1 份 + 佐证 %d 份），状态 → submitted",
        team.id,
        count + 1,
        len(evidence_specs),
    )
    return await get_application(db, user, team.comp_id)


async def delete_shenbao(db: AsyncSession, user: SysUser, team_id: int) -> ApplicationView:
    """队长“删除”申报书：把当前版本整体封存（archived），文件记录全部保留。

    这不是真删——学生只是把它从当前提交里拿掉。被封存的版本和里面的申报书/佐证材料
    老师端永远可以查到，这正是多版本表的意义。

    队伍状态：submitted → draft；teacher_reject 保持不变（驳回是老师的审核结论，不能被学生抹掉）。
    """
    team = await repository.get_by_id(db, team_id)
    if team is None or team.is_deleted == 1:
        raise NotFoundError("队伍不存在")
    if user.role != "admin":
        role = await team_member_repository.get_role(db, team_id, user.id)
        if role is None:
            raise ForbiddenError("你不在这个队伍中")
        if role != "leader":
            raise ForbiddenError("只有队长可以删除申报书")

    if team.apply_status not in ("submitted", "teacher_reject"):
        raise BadRequestError("当前没有可删除的申报书")
    shenbao = await attachment_repository.get_current_shenbao(db, team.id)
    if shenbao is None:
        raise BadRequestError("当前没有可删除的申报书")
    version = await version_repository.get_by_id(db, shenbao.version_id)
    if version is not None:
        version.status = attachment_repository.STATUS_ARCHIVED
        version.is_latest = 0
    was_rejected = team.apply_status == "teacher_reject"
    if not was_rejected:
        team.apply_status = "draft"
        team.reject_reason = None
    await db.commit()
    if was_rejected:
        logger.info(
            "队伍 %d 封存被驳回的申报版本 %s（文件保留），状态保持 teacher_reject",
            team.id,
            version.version_no if version else "?",
        )
    else:
        logger.info(
            "队伍 %d 封存申报版本 %s（文件保留），状态 → draft",
            team.id,
            version.version_no if version else "?",
        )
    return await get_application(db, user, team.comp_id)


async def download_shenbao(db: AsyncSession, user: SysUser, team_id: int) -> Response:
    """下载当前申报书（队长/队友/指导老师都可下载）"""
    team = await repository.get_by_id(db, team_id)
    if team is None or team.is_deleted == 1:
        raise NotFoundError("队伍不存在")
    if user.role != "admin":
        role = await team_member_repository.get_role(db, team_id, user.id)
        if role is None:
            raise ForbiddenError("你不在这个队伍中")
    shenbao = await attachment_repository.get_current_shenbao(db, team.id)
    if shenbao is None:
        raise NotFoundError("还没有上传申报书")
    data = await run_in_threadpool(storage.get_object_bytes, shenbao.file_path)
    content_type = next(
        (ct for label, ct in ALLOWED_EXTS.values() if label == shenbao.file_type),
        "application/octet-stream",
    )
    headers = {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(shenbao.file_name)}"}
    return Response(content=data, media_type=content_type, headers=headers)


async def upload_zuozheng(
    db: AsyncSession, user: SysUser, team_id: int, files: list[UploadFile]
) -> ApplicationView:
    """队长上传佐证材料（可多个）：挂到当前最新版本下（没有版本则先建 v1）。

    佐证材料不影响队伍申报状态，随时可在报名期内增删。
    """
    team = await _ensure_leader_in_apply_phase(db, user, team_id)
    if not files:
        raise BadRequestError("请至少选择一个佐证材料文件")

    version = await attachment_repository.get_latest_version(db, team.id)
    if version is None:
        count = await version_repository.count_by_team(db, team.id)
        version = ApplyFileVersion(
            team_id=team.id,
            version_no=f"v{count + 1}",
            upload_user_id=user.id,
            remark="首次上传材料",
            is_latest=1,
            status=attachment_repository.STATUS_ACTIVE,
        )
        db.add(version)
        await db.flush()

    added = 0
    for file in files:
        file_type, content_type, data = await _validate_upload_file(file)
        ext = PurePosixPath(file.filename or "").suffix.lower()
        key = f"attachments/{version.id}/{uuid.uuid4().hex}{ext}"
        await run_in_threadpool(storage.put_object, key, data, content_type)
        db.add(
            Attachment(
                version_id=version.id,
                file_name=file.filename,
                file_path=key,
                file_type=file_type,
                file_size=len(data),
                tag="佐证材料",
            )
        )
        added += 1
    await db.commit()
    logger.info("队伍 %d 上传 %d 份佐证材料到版本 %s", team.id, added, version.version_no)
    return await get_application(db, user, team.comp_id)


async def delete_zuozheng(db: AsyncSession, user: SysUser, team_id: int, attachment_id: int) -> ApplicationView:
    """队长“删除”一份佐证材料：把它挪进一个归档版本（archived），记录原样保留。

    不是真删——只是从当前提交里移除，老师端版本历史里仍能看到并下载。
    """
    team = await _ensure_leader_in_apply_phase(db, user, team_id)
    att = await attachment_repository.get_by_id(db, attachment_id)
    if att is None or att.tag != "佐证材料":
        raise NotFoundError("佐证材料不存在")
    version = await version_repository.get_by_id(db, att.version_id)
    # 只能移除当前版本（active）里的材料；已经封存的属于历史，学生不能再动
    if (
        version is None
        or version.team_id != team.id
        or version.status != attachment_repository.STATUS_ACTIVE
    ):
        raise NotFoundError("佐证材料不存在")
    # 新建一个归档版本专门放这份被移除的材料：remark 说明来由，version_no 延续编号
    count = await version_repository.count_by_team(db, team.id)
    removed_version = ApplyFileVersion(
        team_id=team.id,
        version_no=f"v{count + 1}",
        upload_user_id=user.id,
        remark=f"移除佐证材料（原属 {version.version_no}）",
        is_latest=0,
        status=attachment_repository.STATUS_ARCHIVED,
    )
    db.add(removed_version)
    await db.flush()
    att.version_id = removed_version.id
    await db.commit()
    logger.info(
        "队伍 %d 移除佐证材料 %d（%s）：从版本 %s 挪到归档版本 %s",
        team.id,
        att.id,
        att.file_name,
        version.version_no,
        removed_version.version_no,
    )
    return await get_application(db, user, team.comp_id)


async def download_attachment_by_id(db: AsyncSession, user: SysUser, team_id: int, attachment_id: int) -> Response:
    """下载队伍的一份附件（队长/队友/指导老师都可下载）"""
    team = await repository.get_by_id(db, team_id)
    if team is None or team.is_deleted == 1:
        raise NotFoundError("队伍不存在")
    if user.role != "admin":
        role = await team_member_repository.get_role(db, team_id, user.id)
        if role is None:
            raise ForbiddenError("你不在这个队伍中")
    att = await attachment_repository.get_by_id(db, attachment_id)
    if att is None:
        raise NotFoundError("附件不存在")
    version = await version_repository.get_by_id(db, att.version_id)
    if version is None or version.team_id != team.id:
        raise NotFoundError("附件不存在")
    data = await run_in_threadpool(storage.get_object_bytes, att.file_path)
    content_type = next(
        (ct for label, ct in ALLOWED_EXTS.values() if label == att.file_type),
        "application/octet-stream",
    )
    headers = {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(att.file_name)}"}
    return Response(content=data, media_type=content_type, headers=headers)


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
    """指导老师视角：我指导的全部队伍（可按申报状态过滤，submitted 即待审核）"""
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
        .order_by(ApplyTeam.id.desc())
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
    """老师查看队伍里某位成员（学生/老师）的个人信息（届/班级等）"""
    from app.modules.team_member import repository as team_member_repository

    team = await repository.get_by_id(db, team_id)
    if team is None or team.is_deleted == 1:
        raise NotFoundError("队伍不存在")
    if user.role != "admin":
        role = await team_member_repository.get_role(db, team_id, user.id)
        if role is None or role != "teacher":
            raise ForbiddenError("只有该队伍的指导老师可以查看成员信息")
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
