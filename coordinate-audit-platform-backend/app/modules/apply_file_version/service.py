import logging
import uuid
from pathlib import PurePosixPath
from urllib.parse import quote

from fastapi import Response, UploadFile
from starlette.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import storage
from app.core.config import settings
from app.core.exceptions import BadRequestError, ForbiddenError, NotFoundError
from app.modules.apply_file_version import repository as version_repository
from app.modules.apply_file_version.models import ApplyFileVersion
from app.modules.apply_file_version.schemas import (
    AttachmentItem,
    VersionCreateRequest,
    VersionItem,
)
from app.modules.attachment import repository as attachment_repository
from app.modules.attachment.models import Attachment
from app.modules.sys_user import repository as user_repository
from app.modules.sys_user.models import SysUser
from app.modules.team_member import repository as team_member_repository

logger = logging.getLogger(__name__)

# 允许的上传扩展名 -> (file_type 标签, Content-Type)
ALLOWED_EXTS = {
    ".pdf": ("pdf", "application/pdf"),
    ".doc": ("doc", "application/msword"),
    ".docx": ("doc", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    ".jpg": ("image", "image/jpeg"),
    ".jpeg": ("image", "image/jpeg"),
    ".png": ("image", "image/png"),
}


async def _ensure_team_role(
    db: AsyncSession, team_id: int, user: SysUser, *, uploadable: bool = False
) -> None:
    """校验用户是队伍成员（管理员放行）；uploadable=True 时指导老师不能操作上传类动作"""
    if user.role == "admin":
        return
    role = await team_member_repository.get_role(db, team_id, user.id)
    if role is None:
        raise ForbiddenError("你不在这个队伍中")
    if uploadable and role == "teacher":
        raise ForbiddenError("指导老师不能上传或修改申报材料")


async def create_version(db: AsyncSession, user, req: VersionCreateRequest) -> VersionItem:
    """创建申报材料新版本：版本号自动 v1/v2/...，新版本即最新版本"""
    await _ensure_team_role(db, req.team_id, user, uploadable=True)
    count = await version_repository.count_by_team(db, req.team_id)
    version = await version_repository.create_version(
        db, req.team_id, user.id, f"v{count + 1}", req.remark
    )
    return VersionItem(
        id=version.id,
        team_id=version.team_id,
        version_no=version.version_no,
        upload_user_id=version.upload_user_id,
        uploader_name=user.real_name,
        remark=version.remark,
        is_latest=version.is_latest,
        create_time=version.create_time,
    )


async def list_versions(db: AsyncSession, user, team_id: int) -> list[VersionItem]:
    """队伍的版本列表（含旧版本，最新版本标记 is_latest）"""
    await _ensure_team_role(db, team_id, user)
    versions = await version_repository.list_by_team(db, team_id)
    user_ids = list({v.upload_user_id for v in versions} | {user.id})
    users = {u.id: u.real_name for u in await user_repository.get_by_ids(db, user_ids)}
    return [
        VersionItem(
            id=v.id,
            team_id=v.team_id,
            version_no=v.version_no,
            upload_user_id=v.upload_user_id,
            uploader_name=users.get(v.upload_user_id, "未知用户"),
            remark=v.remark,
            is_latest=v.is_latest,
            create_time=v.create_time,
        )
        for v in versions
    ]


async def upload_attachment(
    db: AsyncSession, user, version_id: int, file: UploadFile, tag: str | None
) -> AttachmentItem:
    """上传申报材料：校验 -> 写入 MinIO -> 建 attachment 记录"""
    version = await version_repository.get_by_id(db, version_id)
    if version is None or version.is_deleted == 1:
        raise NotFoundError("材料版本不存在")
    await _ensure_team_role(db, version.team_id, user, uploadable=True)
    # 已封存的版本是历史记录，不能再往里加文件
    if version.status != attachment_repository.STATUS_ACTIVE:
        raise BadRequestError("该版本已封存，不能再上传材料")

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

    # 存储键：attachments/{版本id}/{uuid}{扩展名}，不含任何用户输入，防路径问题
    key = f"attachments/{version_id}/{uuid.uuid4().hex}{ext}"
    await run_in_threadpool(storage.put_object, key, data, content_type)

    attachment = await attachment_repository.add(
        db,
        Attachment(
            version_id=version_id,
            file_name=file.filename,
            file_path=key,
            file_type=file_type,
            file_size=len(data),
            tag=tag,
        ),
    )
    logger.info("学号 %s 上传申报材料 %s（%d 字节）到版本 %d", user.username, key, len(data), version_id)
    return AttachmentItem.model_validate(attachment)


async def list_attachments(db: AsyncSession, user, version_id: int) -> list[AttachmentItem]:
    """版本下的附件列表（含被封存版本里的历史文件）"""
    version = await version_repository.get_by_id(db, version_id)
    if version is None or version.is_deleted == 1:
        raise NotFoundError("材料版本不存在")
    await _ensure_team_role(db, version.team_id, user)
    attachments = await attachment_repository.list_by_version(db, version_id)
    return [AttachmentItem.model_validate(a) for a in attachments]


async def download_attachment(db: AsyncSession, user, attachment_id: int) -> Response:
    """下载申报材料：从 MinIO 取出内容，以原始文件名返回"""
    attachment = await attachment_repository.get_by_id(db, attachment_id)
    if attachment is None:
        raise NotFoundError("附件不存在")
    version = await version_repository.get_by_id(db, attachment.version_id)
    if version is None:
        raise NotFoundError("材料版本不存在")
    await _ensure_team_role(db, version.team_id, user)

    data = await run_in_threadpool(storage.get_object_bytes, attachment.file_path)
    content_type = next(
        (ct for label, ct in ALLOWED_EXTS.values() if label == attachment.file_type),
        "application/octet-stream",
    )
    headers = {
        # 中文文件名按 RFC 5987 编码，浏览器才能显示正确名字
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(attachment.file_name)}"
    }
    return Response(content=data, media_type=content_type, headers=headers)


async def delete_attachment(db: AsyncSession, user, attachment_id: int) -> None:
    """删除申报材料 = 从当前版本移除（只有队长或管理员可以操作）。

    不做软删除：被移除的附件挪进一个归档版本（archived），记录和文件都保留，老师可追溯。
    """
    attachment = await attachment_repository.get_by_id(db, attachment_id)
    if attachment is None:
        raise NotFoundError("附件不存在")
    version = await version_repository.get_by_id(db, attachment.version_id)
    if version is None:
        raise NotFoundError("材料版本不存在")
    await _ensure_team_role(db, version.team_id, user)
    if user.role != "admin":
        role = await team_member_repository.get_role(db, version.team_id, user.id)
        if role != "leader":
            raise ForbiddenError("只有队长可以删除申报材料")
    # 只能移除当前版本（active）里的材料；已封存的是历史记录，不再改动
    if version.status != attachment_repository.STATUS_ACTIVE:
        raise BadRequestError("该材料属于已封存的历史版本，不能移除")

    count = await version_repository.count_by_team(db, version.team_id)
    removed_version = ApplyFileVersion(
        team_id=version.team_id,
        version_no=f"v{count + 1}",
        upload_user_id=user.id,
        remark=f"移除材料（原属 {version.version_no}）",
        is_latest=0,
        status=attachment_repository.STATUS_ARCHIVED,
    )
    db.add(removed_version)
    await db.flush()
    attachment.version_id = removed_version.id
    await db.commit()
    logger.info(
        "附件 %d（%s）已被 %s 从版本 %s 移除到归档版本 %s",
        attachment.id,
        attachment.file_name,
        user.username,
        version.version_no,
        removed_version.version_no,
    )
