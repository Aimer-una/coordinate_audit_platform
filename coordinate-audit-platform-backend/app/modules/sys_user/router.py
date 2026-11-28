from fastapi import APIRouter

from app.core.deps import DB, CurrentUser
from app.modules.sys_user import service
from app.modules.sys_user.schemas import LoginRequest, LoginResponse, UserInfo

router = APIRouter(prefix="/api/users", tags=["系统用户"])


@router.post("/login", response_model=LoginResponse)
async def login(req: LoginRequest, db: DB):
    """账号密码登录，返回 JWT 和用户信息"""
    return await service.login(db, req)


@router.get("/me", response_model=UserInfo)
async def me(user: CurrentUser):
    """获取当前登录用户信息（前端刷新页面后恢复登录态用）"""
    return user
