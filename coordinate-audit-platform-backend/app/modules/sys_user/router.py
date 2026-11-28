from fastapi import APIRouter

from app.core.deps import DB, CurrentUser
from app.modules.sys_user import service
from app.modules.sys_user.schemas import LoginRequest, LoginResponse, RegisterRequest, UserInfo

router = APIRouter(prefix="/api/users", tags=["系统用户"])


@router.post("/login", response_model=LoginResponse)
async def login(req: LoginRequest, db: DB):
    """账号密码登录，返回 JWT 和用户信息"""
    return await service.login(db, req)


@router.post("/register", response_model=UserInfo, status_code=201)
async def register(req: RegisterRequest, db: DB):
    """学生/教师自助注册：需在校内名单中且持有管理员发放的激活码，角色由名单决定"""
    return await service.register(db, req)


@router.get("/me", response_model=UserInfo)
async def me(user: CurrentUser):
    """获取当前登录用户信息（前端刷新页面后恢复登录态用）"""
    return user
