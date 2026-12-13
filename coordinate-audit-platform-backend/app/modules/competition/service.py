from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, ForbiddenError, NotFoundError
from app.modules.competition import repository
from app.modules.competition.models import Competition
from app.modules.sys_user.models import SysUser
from app.modules.competition.schemas import (
    CompetitionCreateRequest,
    CompetitionItem,
    CompetitionListResponse,
    CompetitionUpdateRequest,
    check_publish, check_time_order,
)


async def create_competition(db: AsyncSession, req: CompetitionCreateRequest, admin_id: int) -> CompetitionItem:
    """管理员创建比赛项目"""
    competition = Competition(
        comp_name=req.comp_name,
        comp_type=req.comp_type,
        comp_desc=req.comp_desc,
        max_members=req.max_members,
        max_teachers=req.max_teachers,
        start_time=req.start_time,
        end_time=req.end_time,
        review_start=req.review_start,
        review_end=req.review_end,
        status=req.status,
        create_user_id=admin_id,
    )
    competition = await repository.add(db, competition)
    # 延迟导入：review_criterion.service 会用到本模块的 repository
    from app.modules.review_criterion import service as criterion_service

    await criterion_service.add_default(db, competition.id)
    return CompetitionItem.model_validate(competition)


# 修改接口能改到的全部字段
EDITABLE_FIELDS = (
    "comp_name", "comp_type", "comp_desc", "start_time", "end_time", "review_start", "review_end",
    "max_members", "max_teachers", "status",
)

# 已发布的比赛还允许修改的字段
PUBLISHED_EDITABLE = {"start_time", "end_time", "review_start", "review_end"}


def _check_times(start_time, end_time, review_start, review_end) -> None:
    """复用 schemas 里的校验；它抛的是 ValueError，这里转成接口的 400"""
    try:
        check_time_order(start_time, end_time, review_start, review_end)
    except ValueError as e:
        raise BadRequestError(str(e)) from e


def _same_as_before(competition: Competition, field: str, value) -> bool:
    """这次传上来的值和数据库里的原值是不是一样。

    时间比较时忽略微秒：库里存的时间不带微秒，内存里的对象可能带，
    直接用 != 比会把没改过的时间误判成改过。
    """
    current = getattr(competition, field)
    if isinstance(current, datetime) and isinstance(value, datetime):
        return current.replace(microsecond=0) == value.replace(microsecond=0)
    return current == value


async def update_competition(
    db: AsyncSession, comp_id: int, req: CompetitionUpdateRequest, admin_id: int
) -> CompetitionItem:
    """管理员修改比赛项目。

    草稿：什么都能改。已发布：只能改四个时间，而且已经开始的「开始时间」不能动。
    先校验能不能改，再按「原数据 + 修改项」合并后校验时间先后，所以只传一个字段也绕不过检查。
    """
    competition = await repository.get_by_id(db, comp_id)
    if competition is None or competition.is_deleted:
        raise NotFoundError("比赛项目不存在")

    # model_dump(exclude_unset=True) 如果该请求体的有参数没穿，该方法会直接把传的参数去掉，如果不加这个没传的参数值为null，会把原来的数据给替换掉
    changes = req.model_dump(exclude_unset=True)
    # 传上来但和原值一样的字段不算修改。前端会把表单里的四个时间一起传上来，
    # 不筛掉的话，没动过的「申报开始时间」也会被下面的锁定规则拦住
    changes = {field: value for field, value in changes.items() if not _same_as_before(competition, field, value)}
    if not changes:
        # .model_validate()类型转换
        return CompetitionItem.model_validate(competition)

    now = datetime.now()
    if competition.status == "closed":
        raise BadRequestError("比赛已关闭，不能再修改")

    if competition.status == "open":
        # set(把字典中的key给提取出来)
        # set(changes) - PUBLISHED_EDITABLE 的逻辑是把用户这次提交要修改的字段，减去允许修改的字段，看看还剩下什么。
        # 如果剩下的是空集合 set()：说明用户想改的字段全在白名单里，校验通过。
        # 如果剩下的是非空集合：说明用户试图修改白名单之外的字段
        if set(changes) - PUBLISHED_EDITABLE:
            raise BadRequestError("比赛已发布，只能修改申报和评审的起止时间")
        if "start_time" in changes and competition.start_time and now >= competition.start_time:
            raise BadRequestError("申报已开始，申报开始时间不能再修改")
        if "review_start" in changes and competition.review_start and now >= competition.review_start:
            raise BadRequestError("评审已开始，评审开始时间不能再修改")

    # 合并后再做一次完整校验（时间先后、发布前必填申报时间）
    # 注意是先取「全部字段」的原值再覆盖：只取传上来的字段的话，没传的字段就比不到
    # 这里的意思是把前端的值和后端从数据库查的值相结合，如果前端这个字段没有传值，那么直接用后端同名字段的值
    merged = {f: getattr(competition, f) for f in EDITABLE_FIELDS} | changes
    _check_times(merged["start_time"], merged["end_time"], merged["review_start"], merged["review_end"])
    try:
        check_publish(merged["status"], merged["start_time"], merged["end_time"])
    except ValueError as e:
        raise BadRequestError(str(e)) from e

    competition = await repository.update(db, competition, changes)
    return CompetitionItem.model_validate(competition)


async def list_for_user(
    db: AsyncSession,
    user: SysUser,
    finished_only: bool = False,
    page: int | None = None,
    page_size: int = 10,
    phase: str | None = None,
) -> CompetitionListResponse:
    """比赛列表：管理员看全部，学生等角色看除“已结束/草稿/手动关闭”外的比赛。

    finished_only=True 时只返回评审已结束的比赛（「比赛排名」入口页用）。
    传了 page 就按页返回（第 page 页，每页 page_size 条，total 是筛选后的总数）；
    不传则返回全部。phase 传阶段名（报名中 / 评审中 / 待评审 / 未开始）就只返回这个阶段的比赛。
    """
    now = datetime.now()
    offset = (page - 1) * page_size if page is not None else None
    phase_counts: dict[str, int] = {}
    if finished_only:
        competitions = await repository.list_finished(db, now, offset, page_size)
        total = await repository.count_finished(db, now) if page is not None else len(competitions)
    elif user.role == "admin":
        competitions = await repository.list_all(db)
        total = len(competitions)
    else:
        competitions = await repository.list_for_students(db, now, user.id, offset, page_size, phase)
        total = await repository.count_for_students(db, now, phase) if page is not None else len(competitions)
        # 各阶段的数量始终按全部可见的比赛算，不随当前选中的阶段变化
        phase_counts = await repository.count_students_by_phase(db, now)
    return CompetitionListResponse(
        total=total,
        items=[CompetitionItem.model_validate(c) for c in competitions],
        phase_counts=phase_counts,
    )
