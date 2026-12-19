from pathlib import Path
from typing import Literal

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

class SmtpSettings(EnvSettings):
    """SMTP 邮件服务配置（QQ 邮箱示例：host 用 smtp.qq.com，端口 465 SSL）"""
    host: str = Field(alias="SMTP_HOST", default="smtp.qq.com")
    port: int = Field(alias="SMTP_PORT", default=465)
    # 发件邮箱；不配置 SMTP_USER 时进入开发模式：验证码只打印到后端日志，不真实发信
    user: str = Field(alias="SMTP_USER", default="")
    # SMTP 授权码（不是邮箱登录密码），在邮箱设置里开启 SMTP 服务后生成
    password: str = Field(alias="SMTP_PASSWORD", default="")
    # 发件人显示地址，默认同 SMTP_USER
    from_email: str = Field(alias="SMTP_FROM", default="")

class EmailCodeSettings(EnvSettings):
    """邮箱验证码配置（忘记密码）"""
    expire_minutes: int = Field(alias="EMAIL_CODE_EXPIRE_MINUTES", default=3)
    resend_seconds: int = Field(alias="EMAIL_CODE_RESEND_SECONDS", default=60)
    max_attempts: int = Field(alias="EMAIL_CODE_MAX_ATTEMPTS", default=5)

class RustfsSettings(EnvSettings):
    """RustFS 对象存储配置（申报材料文件存储，S3 兼容，客户端沿用）"""
    # RustFS 服务的地址:端口，部署在虚拟机上时填虚拟机的 IP
    endpoint: str = Field(alias="RUSTFS_ENDPOINT", default="localhost:9000")
    access_key: str = Field(alias="RUSTFS_ACCESS_KEY", default="coordinate")
    secret_key: str = Field(alias="RUSTFS_SECRET_KEY", default="coordinate123456")
    bucket: str = Field(alias="RUSTFS_BUCKET", default="coordinate-audit")
    secure: bool = Field(alias="RUSTFS_SECURE", default=False)

class StorageSettings(EnvSettings):
    """申报材料的存储方式：rustfs（默认，S3 兼容对象存储）或 local（本地磁盘，单机部署用）"""
    backend: Literal["rustfs", "local"] = Field(alias="STORAGE_BACKEND", default="rustfs")
    # 本地存储的根目录，默认是后端项目下的 uploads/
    dir: Path = Field(alias="LOCAL_STORAGE_DIR", default=APP_ROOT / "uploads")

class FileSettings(EnvSettings):
    """上传文件限制"""
    max_size_mb: int = Field(alias="FILE_MAX_SIZE_MB", default=20)

class Settings(BaseSettings):
    """全局配置入口：按模块拆分，settings.app / settings.db / settings.jwt ..."""
    app: AppSettings = Field(default_factory=AppSettings)
    db: DatabaseSettings = Field(default_factory=DatabaseSettings)
    jwt: JwtSettings = Field(default_factory=JwtSettings)
    activate_code: ActivateCodeSettings = Field(default_factory=ActivateCodeSettings)
    bootstrap_admin: BootstrapAdminSettings = Field(default_factory=BootstrapAdminSettings)
    cors: CorsSettings = Field(default_factory=CorsSettings)
    smtp: SmtpSettings = Field(default_factory=SmtpSettings)
    email_code: EmailCodeSettings = Field(default_factory=EmailCodeSettings)
    rustfs: RustfsSettings = Field(default_factory=RustfsSettings)
    storage: StorageSettings = Field(default_factory=StorageSettings)
    file: FileSettings = Field(default_factory=FileSettings)


settings = Settings()
