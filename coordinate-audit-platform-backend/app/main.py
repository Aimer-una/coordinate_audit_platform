import sys
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.modules.sys_roster.router import router as roster_router
from app.modules.sys_user.router import router as user_router
from app.modules.sys_user.service import bootstrap_admin


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动时确保存在管理员账号（开发环境引导逻辑，详见 sys_user/service.py）
    await bootstrap_admin()
    yield


app = FastAPI(title=settings.app.name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors.origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(user_router)
app.include_router(roster_router)

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",  # uvicorn 这里要的是 import 字符串，不能传应用名称
        host=settings.app.host,
        port=settings.app.port,
        reload=settings.app.debug,  # debug 模式顺带开启代码热重载
        loop="asyncio:SelectorEventLoop" if sys.platform == "win32" else "auto",
    )
