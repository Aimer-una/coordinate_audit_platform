from pathlib import Path

from pydantic import Field, computed_field, MySQLDsn
from pydantic_settings import BaseSettings, SettingsConfigDict

# 以当前文件为基准，找向上2级的父目录，也就是项目的根目录
APP_ROOT = Path(__file__).resolve().parents[2]

class EnvSettings(BaseSettings):
    """公共settings，配置.env文件位置"""
    model_config = SettingsConfigDict(
        env_file=(APP_ROOT / ".env",),
        env_file_encoding="utf-8",
        extra="ignore",  # settings中未定义的字段被忽略
    )

class AppSettings(EnvSettings):
    """应用相关设置"""
    # Pydantic 的读取优先级 系统环境变量  .env 文件 代码里的默认值
    name: str = Field(alias="APP_NAME")
    host: str = Field(alias="APP_HOST", default="127.0.0.1")
    port: int = Field(alias="APP_PORT", default=8001)
    debug: bool = Field(alias="APP_DEBUG", default=True, description="是否开启FastAPI的DEBUG模式")

class DatabaseSettings(EnvSettings):
    """数据库相关设置"""
    host: str = Field(alias="DB_HOST", default="localhost")
    port: int = Field(alias="DB_PORT", default=3306)
    name: str = Field(alias="DB_NAME", default="coordinate_audit_platform")
    user: str = Field(alias="DB_USER", default="root")
    password: str = Field(alias="DB_PASSWORD", default="1234")

    def build_url(self, scheme: str) -> str:
        return MySQLDsn.build(
            scheme=scheme,
            host=self.host,
            port=self.port,
            username=self.user,
            password=self.password,
            path=self.name,
        ).encoded_string()

    @computed_field
    @property
    def url(self) -> str:
        return self.build_url("mysql+aiomysql")

class JwtSettings(EnvSettings):
    """JWT 相关设置"""
    # HS256 要求密钥至少 32 字节；生产环境必须通过 .env 换掉默认值
    secret_key: str = Field(alias="JWT_SECRET_KEY", default="dev-only-secret-key-please-change-in-production-0123456789")
    access_token_expire_minutes: int = Field(alias="JWT_ACCESS_TOKEN_EXPIRE_MINUTES", default=720)  # 12 小时

class ActivateCodeSettings(EnvSettings):
    """激活码相关设置：重新生成会覆盖旧码"""
    length: int = Field(alias="ACTIVATE_CODE_LENGTH", default=10)
    expire_minutes: int = Field(alias="ACTIVATE_CODE_EXPIRE_MINUTES", default=1440)  # 24 小时

class BootstrapAdminSettings(EnvSettings):
    """首次启动时如果没有管理员账号，按这组账号密码自动创建（仅开发引导用，生产环境必须改掉）"""
    username: str = Field(alias="BOOTSTRAP_ADMIN_USERNAME", default="admin")
    password: str = Field(alias="BOOTSTRAP_ADMIN_PASSWORD", default="admin123456")

class CorsSettings(EnvSettings):
    """跨域相关设置"""
    # 允许跨域的前端地址（vite dev 默认 5173 端口）
    origins: list[str] = Field(alias="CORS_ORIGINS", default=["http://localhost:5173", "http://127.0.0.1:5173"])

class Settings(BaseSettings):
    """全局配置入口：按模块拆分，settings.app / settings.db / settings.jwt ..."""
    app: AppSettings = Field(default_factory=AppSettings)
    db: DatabaseSettings = Field(default_factory=DatabaseSettings)
    jwt: JwtSettings = Field(default_factory=JwtSettings)
    activate_code: ActivateCodeSettings = Field(default_factory=ActivateCodeSettings)
    bootstrap_admin: BootstrapAdminSettings = Field(default_factory=BootstrapAdminSettings)
    cors: CorsSettings = Field(default_factory=CorsSettings)


settings = Settings()
