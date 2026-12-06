import logging
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import SessionLocal
from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError, TooManyRequestsError, UnauthorizedError
from app.core.security import create_access_token, generate_numeric_code, hash_secret, verify_secret
from app.modules.competition_judge import repository as judge_repository
from app.modules.sys_email_code import repository as email_code_repository
from app.modules.sys_roster import repository as roster_repository
from app.modules.sys_user import repository
from app.modules.sys_user.models import SysUser
from app.modules.sys_user.schemas import (
    ForgotPasswordResetRequest,
    ForgotPasswordSendRequest,
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    UserInfo,
)

logger = logging.getLogger(__name__)


async def login(db: AsyncSession, req: LoginRequest) -> LoginResponse:
    """账号密码登录：校验通过后签发 JWT"""
    user = await repository.get_by_username(db, req.username)
    # 用户不存在和密码错误返回同一个提示，避免向外界暴露“该账号是否存在”
    if user is None or not verify_secret(req.password, user.password):
        raise UnauthorizedError("用户名或密码错误")
    if user.status != 1:
        raise ForbiddenError("账号已被禁用，请联系管理员")
    return LoginResponse(
        access_token=create_access_token(user.id, user.role),
        user=UserInfo.model_validate(user),
    )


async def register(db: AsyncSession, req: RegisterRequest) -> UserInfo:
    """学生/教师自助注册：名单核对 -> 姓名核对 -> 激活码校验 -> 建账号。

    角色由名单里的 user_type 决定，不接受注册表单指定，避免学生把自己注册成教师/评委。
    """
    roster = await roster_repository.get_by_user_no(db, req.user_no)
    if roster is None:
        raise BadRequestError("学号/工号不在校内人员名单中，请联系管理员录入名单并发放激活码")
    if roster.real_name != req.real_name:
        raise BadRequestError("姓名与名单登记信息不符，请核对后重试")
    if await repository.get_by_username(db, req.user_no):
        raise ConflictError("该学号/工号已注册过账号，请直接登录")
    if roster.activate_code is None:
        raise BadRequestError("该账号还没有可用的激活码，请联系管理员生成")
    if roster.activate_expire_time is None or roster.activate_expire_time < datetime.now():
        raise BadRequestError("激活码已过期，请联系管理员重新生成")
    if not verify_secret(req.activate_code, roster.activate_code):
        raise BadRequestError("激活码不正确，请核对后重试")

    user = SysUser(
        username=req.user_no,
        password=hash_secret(req.password),
        real_name=roster.real_name,
        phone=req.phone,
        email=req.email,
        role=roster.user_type,
        academy=roster.academy,
        # 届/班级：注册表单填了用表单值，否则带名单里登记的冗余值（教师名单里为空）
        grade_year=req.grade_year or roster.grade_year,
        class_name=req.class_name or roster.class_name,
        status=1,
    )
    user = await repository.add(db, user)
    # 激活码一次性：注册成功即标记已激活并清空激活码，防止同一个码重复注册
    await roster_repository.mark_activated(db, roster)
    logger.info("新用户注册：%s（%s，角色 %s）", user.username, user.real_name, user.role)
    return UserInfo.model_validate(user)


async def search_users(
    db: AsyncSession, role: str, keyword: str, current_user: SysUser, comp_id: int | None = None
) -> list[UserInfo]:
    """按角色 + 关键字搜索用户（组队时拉队友/指导老师用），排除当前登录用户自己。

    搜老师时可以带 comp_id：结果里该比赛的评委 is_judge=True，前端据此置灰。
    """
    users = await repository.search_by_role(db, role, keyword.strip(), current_user.id)
    items = [UserInfo.model_validate(u) for u in users]
    judge_ids = await judge_repository.judge_user_ids(db, comp_id) if role == "teacher" and comp_id else set()
    for item in items:
        item.is_judge = item.id in judge_ids
    return items


# 学号与邮箱不匹配 / 验证码有问题时统一返回的模糊提示，不向外界暴露具体原因
FORGOT_VAGUE_MSG = "若学号与邮箱匹配，验证码已发送，请注意查收"


async def send_forgot_password_code(db: AsyncSession, req: ForgotPasswordSendRequest) -> tuple[str, str]:
    """申请密码重置验证码。

    学号 + 登记邮箱匹配才发码；不匹配时静默返回（响应统一为模糊提示），
    避免向外界泄露“该学号是否存在”“邮箱是否登记”。返回 (收件邮箱, 明文验证码)，
    验证码为空表示未实际发送；发送动作由路由层交给 BackgroundTasks 执行。
    """
    username = req.username.strip()
    email = req.email.strip()
    now = datetime.now()

    # 限频：60 秒内不重复发（按学号记在验证码表里，后端强制，前端倒计时只是体验）
    last = await email_code_repository.get_by_username(db, username)
    resend_limit = timedelta(seconds=settings.email_code.resend_seconds)
    if last is not None and last.last_sent_time > now - resend_limit:
        raise TooManyRequestsError("发送过于频繁，请稍后再试")

    user = await repository.get_by_username(db, username)
    if user is None or user.email is None or user.email.strip() != email:
        logger.info("忘记密码：学号 %s 与邮箱 %s 不匹配（或未绑定邮箱），未发送验证码", username, email)
        return email, ""

    code = generate_numeric_code()
    expire_time = now + timedelta(minutes=settings.email_code.expire_minutes)
    await email_code_repository.upsert(db, username, hash_secret(code), expire_time, now)
    logger.info("已为学号 %s 生成密码重置验证码（%d 分钟内有效）", username, settings.email_code.expire_minutes)
    return email, code


async def reset_forgot_password(db: AsyncSession, req: ForgotPasswordResetRequest) -> None:
    """凭邮箱验证码重置密码：校验码（存在/未过期/未超尝试次数/哈希匹配）→ 改密码 → 作废验证码"""
    username = req.username.strip()
    code_vague_msg = "验证码不正确或已过期，请重新获取"

    record = await email_code_repository.get_by_username(db, username)
    if record is None:
        raise BadRequestError(code_vague_msg)
    if record.attempts >= settings.email_code.max_attempts:
        raise BadRequestError("验证码错误次数过多，请重新获取验证码")
    if record.expire_time < datetime.now():
        raise BadRequestError(code_vague_msg)
    if not verify_secret(req.code.strip(), record.code_hash):
        await email_code_repository.increase_attempts(db, record)
        raise BadRequestError(code_vague_msg)

    user = await repository.get_by_username(db, username)
    if user is None or user.is_deleted == 1:
        raise BadRequestError(code_vague_msg)
    user.password = hash_secret(req.new_password)
    await db.commit()
    await email_code_repository.delete(db, record)
    logger.info("学号 %s 已通过邮箱验证码重置密码", username)


async def bootstrap_admin() -> None:
    """启动时如果没有管理员账号，按配置自动创建一个（开发环境引导用）"""
    async with SessionLocal() as db:
        if await repository.count_by_role(db, "admin") > 0:
            return
        admin = SysUser(
            username=settings.bootstrap_admin.username,
            password=hash_secret(settings.bootstrap_admin.password),
            real_name="系统管理员",
            role="admin",
            status=1,
        )
        await repository.add(db, admin)
        logger.warning(
            "已创建默认管理员账号 %s（密码取自 BOOTSTRAP_ADMIN_PASSWORD 配置，生产环境请务必修改）",
            admin.username,
        )
