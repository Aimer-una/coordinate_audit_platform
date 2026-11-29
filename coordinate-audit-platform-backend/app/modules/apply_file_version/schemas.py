from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class VersionCreateRequest(BaseModel):
    """创建申报材料版本的请求体（版本号自动生成 v1/v2/...）"""

    team_id: int = Field(description="申报队伍 id")
    remark: str | None = Field(default=None, max_length=200, description="版本修改备注")


class VersionItem(BaseModel):
    """申报材料版本"""

    id: int
    team_id: int
    version_no: str
    upload_user_id: int
    uploader_name: str
    remark: str | None
    is_latest: int
    create_time: datetime


class AttachmentItem(BaseModel):
    """申报材料附件（不含 MinIO 存储键，下载走鉴权接口）"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    version_id: int
    file_name: str
    file_type: str
    file_size: int
    tag: str | None
    create_time: datetime
