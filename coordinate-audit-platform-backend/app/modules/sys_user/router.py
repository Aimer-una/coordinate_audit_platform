from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Query

from app.core.deps import DB, CurrentUser
from app.core.email import send_reset_code_email
from app.modules.sys_user import service
from app.modules.sys_user.schemas import (
    ForgotPasswordResetRequest,
    ForgotPasswordSendRequest,
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    UserInfo,
)

router = APIRouter(prefix="/api/users", tags=["系统用户"])


@router.post("/login", response_model=LoginResponse)
async def login(req: LoginRequest, db: DB):
    """账号密码登录，返回 JWT 和用户信息"""
    return await service.login(db, req)


@router.post("/register", response_model=UserInfo, status_code=201)
async def register(req: RegisterRequest, db: DB):
    """学生/教师自助注册：需在校内名单中且持有管理员发放的激活码，角色由名单决定"""
    return await service.register(db, req)


@router.get("/search", response_model=list[UserInfo])
async def search_users(
    db: DB,
    user: CurrentUser,
    role: Literal["student", "teacher"] = Query(description="要搜索的用户角色"),
    keyword: str = Query(min_length=1, max_length=50, description="学号/工号或姓名，模糊匹配"),
    comp_id: int | None = Query(default=None, description="搜老师时带上：结果里标出该比赛的评委"),
):
    """按角色和关键字搜索用户（组队时拉队友/指导老师用），结果不含当前登录用户"""
    return await service.search_users(db, role, keyword, user, comp_id)


@router.post("/forgot-password/send")
async def forgot_password_send(req: ForgotPasswordSendRequest, db: DB, background_tasks: BackgroundTasks):
    """申请密码重置验证码：学号 + 登记邮箱匹配才发码，响应统一为模糊提示"""
    to, code = await service.send_forgot_password_code(db, req)
    if code:
        # 发信是阻塞 IO，丢给 BackgroundTasks 在线程池里跑，不阻塞响应
        background_tasks.add_task(send_reset_code_email, to, code)
    return {"message": service.FORGOT_VAGUE_MSG}


@router.post("/forgot-password/reset")
async def forgot_password_reset(req: ForgotPasswordResetRequest, db: DB):
    """凭邮箱验证码重置密码"""
    await service.reset_forgot_password(db, req)
    return {"message": "密码重置成功，请使用新密码登录"}


@router.get("/me", response_model=UserInfo)
async def me(user: CurrentUser):
    """获取当前登录用户信息（前端刷新页面后恢复登录态用）"""
    return user
