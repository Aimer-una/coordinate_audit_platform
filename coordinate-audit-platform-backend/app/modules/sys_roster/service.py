import logging
from datetime import datetime, timedelta

from fastapi import Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.core.config import settings
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.modules.sys_roster import excel, repository
from app.modules.sys_roster.models import SysRoster
from app.modules.sys_roster.schemas import (
    ActivateCodeResponse,
    RosterCreateRequest,
    RosterImportResult,
    RosterItem,
    RosterPageResponse,
    RosterUpdateRequest,
)

logger = logging.getLogger(__name__)

USER_TYPE_NAMES = {"student": "学生", "teacher": "教师"}


async def add_member(db: AsyncSession, req: RosterCreateRequest) -> RosterItem:
    """添加学生/教师到校内名单"""
    if await repository.get_by_user_no(db, req.user_no):
        raise ConflictError(f"{USER_TYPE_NAMES[req.user_type]} {req.user_no} 已在名单中")
    member = SysRoster(
        user_no=req.user_no,
        user_type=req.user_type,
        real_name=req.real_name,
        academy=req.academy,
        grade_year=req.grade_year,
        class_name=req.class_name,
    )
    try:
        member = await repository.add(db, member)
    except IntegrityError:
        # 并发插入撞了 uk_user_no 唯一索引的兜底
        await db.rollback()
        raise ConflictError(f"学号/工号 {req.user_no} 已在名单中")
    return _to_item(member)


async def import_excel(db: AsyncSession, file) -> RosterImportResult:
    """导入名单 Excel：先解析并逐行检查，全部没问题才写库。

    任何一行有问题 -> 整份不导入，把每一行的原因返回给管理员，改完重新上传。
    没问题时：已经在名单里的人跳过（不覆盖，他们可能已经注册了账号），其余写入。
    """
    content = await _read_upload(file)
    rows, errors = _parse(content)
    if errors:
        return RosterImportResult(total=len(rows) + len(errors), imported=0, skipped=0, errors=errors)

    skipped = 0
    members: list[SysRoster] = []
    for row in rows:
        # 名单里已经有这个学号/工号：跳过。表里同一学号只允许出现一次（唯一索引）
        if await repository.get_by_user_no(db, row["user_no"]):
            skipped += 1
            continue
        members.append(SysRoster(**row))
    db.add_all(members)
    await db.commit()
    logger.info("管理员从 Excel 导入名单：读入 %s 人，新增 %s，跳过 %s", len(rows), len(members), skipped)
    return RosterImportResult(
        total=len(rows), imported=len(members), skipped=skipped, errors=[]
    )


async def export_error_rows(file) -> Response:
    """导出导入时填错的行：管理员点「下载出错的行」时调用，把刚才那份文件再传上来一次"""
    content = await _read_upload(file)
    _rows, errors = _parse(content)
    if not errors:
        raise BadRequestError("这份文件没有填错的行，可以直接导入")
    return excel.build_error_report(content, errors)


async def _read_upload(file) -> bytes:
    """读出上传的 Excel 文件内容，顺便检查大小"""
    if file.size is not None and file.size > excel.MAX_FILE_BYTES:
        raise BadRequestError("文件太大，请确认上传的是填写好的名单模板（不超过 5 MB）")
    content = await file.read()
    if len(content) > excel.MAX_FILE_BYTES:
        raise BadRequestError("文件太大，请确认上传的是填写好的名单模板（不超过 5 MB）")
    return content


def _parse(content: bytes) -> tuple[list[dict], list[dict]]:
    """解析并检查一份名单 Excel。文件打不开 / 表头和模板不一致时转成 400"""
    try:
        return excel.parse_workbook(content)
    except ValueError as e:
        raise BadRequestError(str(e)) from e


async def page_members(
    db: AsyncSession,
    user_type: str | None,
    keyword: str | None,
    page: int,
    page_size: int,
) -> RosterPageResponse:
    """分页查询名单"""
    items, total = await repository.page(
        db, user_type, keyword, offset=(page - 1) * page_size, limit=page_size
    )
    return RosterPageResponse(total=total, items=[_to_item(i) for i in items])


async def generate_activate_code(db: AsyncSession, member_id: int) -> ActivateCodeResponse:
    """为名单成员生成激活码：明文只返回一次，库里只存哈希和过期时间"""
    member = await repository.get_by_id(db, member_id)
    if member is None or member.is_deleted == 1:
        raise NotFoundError("名单记录不存在")
    if member.is_activated == 1:
        raise ConflictError("该学号/工号已完成注册激活，无需再生成激活码")
    # 注意用模块限定调用：本模块里有同名的 generate_activate_code 服务函数，
    # 直接写 generate_activate_code() 会调到自己
    code = security.generate_activate_code()
    expire_time = datetime.now() + timedelta(minutes=settings.activate_code.expire_minutes)
    await repository.set_activate_code(db, member, security.hash_secret(code), expire_time)
    logger.info("已为名单成员 %s（%s）生成新激活码", member.real_name, member.user_no)
    return ActivateCodeResponse(code=code, expire_time=expire_time)


def _to_item(member: SysRoster) -> RosterItem:
    """转成响应模型，顺便算出激活/注册状态（绝不带出哈希）"""
    now = datetime.now()
    if member.is_activated == 1:
        code_status = "activated"  # 已用激活码完成注册，激活码已被清空
    elif member.activate_code is None:
        code_status = "none"
    elif member.activate_expire_time is not None and member.activate_expire_time > now:
        code_status = "active"
    else:
        code_status = "expired"
    return RosterItem(
        id=member.id,
        user_no=member.user_no,
        user_type=member.user_type,
        real_name=member.real_name,
        academy=member.academy,
        grade_year=member.grade_year,
        class_name=member.class_name,
        code_status=code_status,
        activate_expire_time=member.activate_expire_time,
        create_time=member.create_time,
    )


def _ensure_not_activated(member: SysRoster, action: str) -> None:
    """已激活的成员：账号已经按名单建好了，名单再改也不会同步到账号，所以不允许动"""
    if member.is_activated == 1:
        raise ConflictError(f"该成员已注册账号，名单不能再{action}（修改名单不会影响已注册的账号）")


async def update_member(db: AsyncSession, member_id: int, req: RosterUpdateRequest) -> RosterItem:
    """修改名单成员：管理员录入时填错了学号/姓名/类型/学院，在这里改正"""
    member = await repository.get_by_id(db, member_id)
    if member is None or member.is_deleted == 1:
        raise NotFoundError("名单记录不存在")
    _ensure_not_activated(member, "修改")
    # 学号改成了别人的：唯一索引会报错，这里提前查一下给出友好提示
    other = await repository.get_by_user_no(db, req.user_no)
    if other is not None and other.id != member.id:
        raise ConflictError(f"学号/工号 {req.user_no} 已在名单中")
    member.user_no = req.user_no
    member.user_type = req.user_type
    member.real_name = req.real_name
    member.academy = req.academy
    member.grade_year = req.grade_year
    member.class_name = req.class_name
    await db.commit()
    await db.refresh(member)
    logger.info("管理员修改了名单成员 %s（%s）", member.real_name, member.user_no)
    return _to_item(member)


async def delete_member(db: AsyncSession, member_id: int) -> None:
    """从名单里删掉一个成员（还没激活的才能删）"""
    member = await repository.get_by_id(db, member_id)
    if member is None or member.is_deleted == 1:
        raise NotFoundError("名单记录不存在")
    _ensure_not_activated(member, "删除")
    await repository.delete(db, member)
    logger.info("管理员从名单删除了成员 %s（%s）", member.real_name, member.user_no)
