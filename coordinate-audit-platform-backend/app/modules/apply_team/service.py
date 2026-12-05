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


async def submit_application(
    db: AsyncSession,
    user: SysUser,
    team_id: int,
    shenbao_file: UploadFile | None,
    evidence_files: list[UploadFile] | None,
) -> ApplicationView:
    """队长提交申报（按需提交，不必每次全量重传）。

    生成一个新版本，旧版本整体封存（老师看到的“被驳回的那一版”原样保留），新版本的内容：
    - 申报书：传了新的用新的；没传则沿用当前版本里的申报书（两者都没有则 400）
    - 佐证材料：新传的 + 当前版本里现有的，一起去到新版本（不传新的就等于原样保留）
    """
    team = await _ensure_submittable(db, user, team_id)

    # 必须在封存旧版本之前把当前内容读出来（封存后按 active 就查不到了）
    current_shenbao = await attachment_repository.get_current_shenbao(db, team.id)
    kept = await attachment_repository.list_current_zuozheng(db, team.id)
    if shenbao_file is None and current_shenbao is None:
        raise BadRequestError("申报书是必传的，请先选择申报书文件")

    version = await _open_new_version(db, user, team, "提交申报书")
    # 旧版本已原封不动地封存留作历史（老师看到的“被驳回的那一版”是完整的），
    # 这里在新版本里为沿用的文件各建一条记录，指向同一个存储对象，不重复占空间
    for att in kept:
        db.add(
            Attachment(
                version_id=version.id,
                file_name=att.file_name,
                file_path=att.file_path,
                file_type=att.file_type,
                file_size=att.file_size,
                tag="佐证材料",
            )
        )
    # 申报书：新的优先，否则沿用当前的（同样复制记录）
    if shenbao_file is not None:
        await _store_attachment(db, version, shenbao_file, "申报书")
    elif current_shenbao is not None:
        db.add(
            Attachment(
                version_id=version.id,
                file_name=current_shenbao.file_name,
                file_path=current_shenbao.file_path,
                file_type=current_shenbao.file_type,
                file_size=current_shenbao.file_size,
                tag="申报书",
            )
        )
    for f in evidence_files or []:
        await _store_attachment(db, version, f, "佐证材料")
    team.apply_status = "submitted"
    team.reject_reason = None
    await db.commit()
    logger.info(
        "队伍 %d 提交申报（版本 %s）：申报书%s，佐证材料 沿用 %d 份 + 新增 %d 份，状态 → submitted",
        team.id,
        version.version_no,
        "已更新" if shenbao_file is not None else "沿用原文件",
        len(kept),
        len(evidence_files or []),
    )
    return await get_application(db, user, team.comp_id)


async def delete_shenbao(db: AsyncSession, user: SysUser, team_id: int) -> ApplicationView:
    """队长“删除”申报书：只把申报书自己移出当前版本，佐证材料留在当前版本里不动。

    这样“被驳回后只改申报书”时，学生不用重传一样的佐证材料。
    申报书记录不删：它被挪进一个 archived 留档版本，老师端永远可以查到。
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
    await _move_to_archive(db, user, team, shenbao, version)
    was_rejected = team.apply_status == "teacher_reject"
    if not was_rejected:
        team.apply_status = "draft"
        team.reject_reason = None
    await db.commit()
    logger.info(
        "队伍 %d 移除申报书（原属版本 %s，文件保留留档），佐证材料保留在当前版本",
        team.id,
        version.version_no if version else "?",
    )
    return await get_application(db, user, team.comp_id)


async def _move_to_archive(
    db: AsyncSession,
    user: SysUser,
    team: ApplyTeam,
    attachment: Attachment,
    source_version: ApplyFileVersion | None,
) -> None:
    """把一份附件从当前版本挪进一个新的 archived 留档版本（不 commit）。记录原样保留。"""
    count = await version_repository.count_by_team(db, team.id)
    removed_version = ApplyFileVersion(
        team_id=team.id,
        version_no=f"v{count + 1}",
        upload_user_id=user.id,
        remark=f"移除材料（原属 {source_version.version_no}）" if source_version else "移除材料",
        is_latest=0,
        status=attachment_repository.STATUS_ARCHIVED,
    )
    db.add(removed_version)
    await db.flush()
    attachment.version_id = removed_version.id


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


async def _fork_version_if_reviewed(
    db: AsyncSession, user: SysUser, team: ApplyTeam
) -> ApplyFileVersion | None:
    """修改佐证材料前调用：如果当前版本老师已经看过了（已提交/被驳回），先复制出一个新版本再改。

    这样“被老师驳回的那一版”原封不动留作历史，学生在新版本上增删佐证。
    草稿状态（老师还没看过）或没有 active 版本时不需要复制，返回 None 由调用方走原逻辑。
    """
    if team.apply_status not in ("submitted", "teacher_reject"):
        return None
    current = await attachment_repository.get_latest_version(db, team.id)
    if current is None:
        return None
    # 把当前版本原样封存，再复制出内容相同的新版本
    shenbao = next((a for a in await attachment_repository.list_by_version(db, current.id) if a.tag == "申报书"), None)
    zuozheng = await attachment_repository.list_current_zuozheng(db, team.id)
    version = await _open_new_version(db, user, team, "修改佐证材料")
    source_atts = ([shenbao] if shenbao else []) + list(zuozheng)
    for att in source_atts:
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
    await db.flush()
    return version


async def upload_zuozheng(
    db: AsyncSession, user: SysUser, team_id: int, files: list[UploadFile]
) -> ApplicationView:
    """队长补充佐证材料（可多个），挂到当前 active 版本下。

    - 草稿状态：直接加到当前版本（没有版本则先建一个）
    - 已提交 / 被驳回：老师已经看过当前版本，先复制出一个新版本，旧版本原样留作历史
    佐证材料不影响队伍申报状态；被驳回状态下改完后点"重新提交"即可。
    """
    team = await _ensure_leader_in_apply_phase(db, user, team_id)
    if not files:
        raise BadRequestError("请至少选择一个佐证材料文件")

    version = await _fork_version_if_reviewed(db, user, team)
    if version is None:
        version = await attachment_repository.get_latest_version(db, team.id)
    if version is None:
        version = await _open_new_version(db, user, team, "首次上传材料")

    added = 0
    for file in files:
        await _store_attachment(db, version, file, "佐证材料")
        added += 1
    await db.commit()
    logger.info("队伍 %d 上传 %d 份佐证材料到版本 %s", team.id, added, version.version_no)
    return await get_application(db, user, team.comp_id)


async def delete_zuozheng(db: AsyncSession, user: SysUser, team_id: int, attachment_id: int) -> ApplicationView:
    """队长"删除"一份佐证材料：把它挪进一个归档版本（archived），记录原样保留。

    不是真删——只是从当前提交里移除，老师端版本历史里仍能看到并下载。
    当前版本老师已经看过（已提交/被驳回）时，会先复制出新版本再移除，旧版本保持原样。
    """
    team = await _ensure_leader_in_apply_phase(db, user, team_id)
    att = await attachment_repository.get_by_id(db, attachment_id)
    if att is None or att.tag != "佐证材料":
        raise NotFoundError("佐证材料不存在")
    old_version = await version_repository.get_by_id(db, att.version_id)
    # 只能动本队伍当前版本（active）里的材料；已经封存的属于历史，学生不能再动
    if (
        old_version is None
        or old_version.team_id != team.id
        or old_version.status != attachment_repository.STATUS_ACTIVE
    ):
        raise NotFoundError("佐证材料不存在")

    # 当前版本老师看过 → 复制出新版本，之后移除的是新版本里的那一份
    forked = await _fork_version_if_reviewed(db, user, team)
    if forked is not None:
        # 新版本里对应的那条记录（同一个存储文件）才是要移除的
        copies = await attachment_repository.list_by_version(db, forked.id)
        att = next((a for a in copies if a.file_path == att.file_path), att)
        old_version = forked

    await _move_to_archive(db, user, team, att, old_version)
    await db.commit()
    logger.info(
        "队伍 %d 移除佐证材料 %d（%s），原属版本 %s，文件保留留档",
        team.id,
        att.id,
        att.file_name,
        old_version.version_no,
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
