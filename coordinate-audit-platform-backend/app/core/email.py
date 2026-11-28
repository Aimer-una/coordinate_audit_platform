"""SMTP 邮件发送工具（标准库 smtplib，无第三方依赖）"""

import logging
import smtplib
from email.mime.text import MIMEText

from app.core.config import settings

logger = logging.getLogger(__name__)


def send_reset_code_email(to: str, code: str) -> None:
    """发送密码重置验证码邮件。

    阻塞 IO，由路由层用 BackgroundTasks 放进线程池执行，不阻塞事件循环。
    未配置 SMTP_USER 时为开发模式：验证码只打印到后端日志，方便本地联调。
    """
    minutes = settings.email_code.expire_minutes
    if not settings.smtp.user:
        logger.warning(
            "[开发模式] 未配置 SMTP_USER，真实发信未启用。学号对应邮箱 %s 的验证码为：%s（%d 分钟内有效）",
            to, code, minutes,
        )
        return

    body = f"你的密码重置验证码是：{code}（{minutes} 分钟内有效）。\n若非本人操作，请忽略本邮件。"
    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = "大学生竞赛协作与评审平台 - 密码重置验证码"
    msg["From"] = settings.smtp.from_email or settings.smtp.user
    msg["To"] = to
    with smtplib.SMTP_SSL(settings.smtp.host, settings.smtp.port, timeout=10) as client:
        client.login(settings.smtp.user, settings.smtp.password)
        client.sendmail(settings.smtp.user, [to], msg.as_string())
    logger.info("密码重置验证码邮件已发送至 %s", to)
