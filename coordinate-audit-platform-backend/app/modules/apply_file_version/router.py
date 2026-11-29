from fastapi import APIRouter, Form, UploadFile

from app.core.deps import DB, CurrentUser
from app.modules.apply_file_version import service
from app.modules.apply_file_version.schemas import (
    AttachmentItem,
    VersionCreateRequest,
    VersionItem,
)

router = APIRouter(prefix="/api/files", tags=["申报材料"])


@router.post("/versions", response_model=VersionItem, status_code=201)
async def create_version(req: VersionCreateRequest, db: DB, user: CurrentUser):
    """创建申报材料新版本（版本号自动 v1/v2/...），队长或队员操作"""
    return await service.create_version(db, user, req)


@router.get("/versions", response_model=list[VersionItem])
async def list_versions(db: DB, user: CurrentUser, team_id: int):
    """队伍的申报材料版本列表"""
    return await service.list_versions(db, user, team_id)


@router.post("/upload", response_model=AttachmentItem, status_code=201)
async def upload_attachment(
    db: DB,
    user: CurrentUser,
    file: UploadFile,
    version_id: int = Form(..., description="材料版本 id"),
    tag: str | None = Form(default=None, max_length=30, description="标签，如：申报书/佐证材料"),
):
    """上传申报材料到指定版本（pdf/doc/docx/jpg/png，默认上限 20MB）"""
    return await service.upload_attachment(db, user, version_id, file, tag)


@router.get("/versions/{version_id}/attachments", response_model=list[AttachmentItem])
async def list_attachments(version_id: int, db: DB, user: CurrentUser):
    """版本下的有效附件列表"""
    return await service.list_attachments(db, user, version_id)


@router.get("/{attachment_id}/download")
async def download_attachment(attachment_id: int, db: DB, user: CurrentUser):
    """下载申报材料（以原始文件名返回）"""
    return await service.download_attachment(db, user, attachment_id)


@router.delete("/{attachment_id}")
async def delete_attachment(attachment_id: int, db: DB, user: CurrentUser):
    """删除申报材料（软删除，仅队长或管理员）"""
    await service.delete_attachment(db, user, attachment_id)
    return {"message": "附件已删除"}
