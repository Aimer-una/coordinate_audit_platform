from typing import Literal

from fastapi import APIRouter, Query, UploadFile

from app.core.deps import DB, AdminUser
from app.modules.sys_roster import excel, service
from app.modules.sys_roster.schemas import (
    ACADEMIES,
    ActivateCodeResponse,
    AcademyResponse,
    RosterCreateRequest,
    RosterImportResult,
    RosterItem,
    RosterPageResponse,
    RosterUpdateRequest,
)

# 名单管理全部是管理员操作，每个接口都挂了 require_admin
router = APIRouter(prefix="/api/roster", tags=["校内人员名单"])


@router.get("/academies", response_model=AcademyResponse)
async def list_academies(_admin: AdminUser):
    """获取可选学院列表（前端下拉的数据源，与后端校验共用一份常量）"""
    return AcademyResponse(academies=list(ACADEMIES))


@router.get("/template")
async def download_template(_admin: AdminUser):
    """下载导入用的 Excel 模板（xlsx）。管理员把学校发的人员信息填进这个模板再上传"""
    return excel.build_template()


@router.post("/import", response_model=RosterImportResult)
async def import_members(file: UploadFile, db: DB, _admin: AdminUser):
    """按模板导入名单（xlsx）。先整体检查，有任何一行有问题就整份不导入，并逐行说明原因"""
    return await service.import_excel(db, file)


@router.post("/import/errors")
async def download_import_errors(file: UploadFile, _admin: AdminUser):
    """把导入时填错的那几行单独做成一份 Excel（xlsx）：这些行原样保留，最后加一列「错误原因」。

    管理员改完这份文件后可以直接重新上传。
    """
    return await service.export_error_rows(file)


@router.get("", response_model=RosterPageResponse)
async def list_roster(
    db: DB,
    _admin: AdminUser,
    page: int = Query(1, ge=1, description="页码，从 1 开始"),
    page_size: int = Query(10, ge=1, le=100, description="每页条数"),
    user_type: Literal["student", "teacher"] | None = Query(None, description="按类型筛选"),
    keyword: str | None = Query(None, max_length=50, description="按学号/工号或姓名模糊搜索"),
):
    """分页查询校内人员名单"""
    return await service.page_members(db, user_type, keyword, page, page_size)


@router.post("", response_model=RosterItem, status_code=201)
async def add_member(req: RosterCreateRequest, db: DB, _admin: AdminUser):
    """添加学生/教师到校内名单（注册时按名单核对学号和姓名）"""
    return await service.add_member(db, req)


@router.put("/{member_id}", response_model=RosterItem)
async def update_member(member_id: int, req: RosterUpdateRequest, db: DB, _admin: AdminUser):
    """修改名单成员（填错学号/姓名/类型/学院时用）；已注册激活的不能改"""
    return await service.update_member(db, member_id, req)


@router.delete("/{member_id}", status_code=204)
async def delete_member(member_id: int, db: DB, _admin: AdminUser):
    """从名单里删除一个成员；已注册激活的不能删"""
    await service.delete_member(db, member_id)


@router.post("/{member_id}/activate-code", response_model=ActivateCodeResponse)
async def generate_activate_code(member_id: int, db: DB, _admin: AdminUser):
    """为名单成员生成激活码。明文只在本次响应里返回一次，请立即复制发给本人；
    重新生成会使旧码立即失效"""
    return await service.generate_activate_code(db, member_id)
