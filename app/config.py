"""Pydantic-модели + загрузка YAML/.env, сохранение без секретов."""
from __future__ import annotations
import os
from pathlib import Path
from typing import List, Optional
import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config.yaml"
CONFIG_EXAMPLE = BASE_DIR / "config.yaml.example"
ENV_PATH = BASE_DIR / ".env"
ENV_EXAMPLE = BASE_DIR / ".env.example"


class ServerConfig(BaseModel):
    """Удалённый сервер для SSH-проверок."""
    name: str
    host: str
    port: int = 22
    user: str = "root"
    key_path: Optional[str] = None
    paths: List[str] = Field(default_factory=lambda: ["/"])


class DiskConfig(BaseModel):
    """Настройки проверки дисков."""
    threshold_percent: int = 85
    paths: List[str] = Field(default_factory=lambda: ["/"])

    @field_validator("threshold_percent")
    @classmethod
    def _range(cls, v: int) -> int:
        if not 0 < v <= 100:
            raise ValueError("threshold_percent должен быть 1..100")
        return v


class BackupJob(BaseModel):
    """Одна задача бэкапа."""
    name: str
    src: str
    dst: str
    method: str = "copy"
    retention_days: int = 30
    pre_command: Optional[str] = None
    post_command: Optional[str] = None

    @field_validator("retention_days")
    @classmethod
    def _ret(cls, v: int) -> int:
        if v < 1:
            raise ValueError("retention_days должен быть >= 1")
        return v


class BackupConfig(BaseModel):
    jobs: List[BackupJob] = Field(default_factory=list)


class ADConfig(BaseModel):
    enabled: bool = False
    domain: str = ""
    inactive_days: int = 90
    password_expiry_warn_days: int = 14
    report_dir: str = "reports"


class UptimeTarget(BaseModel):
    name: str
    target: str
    type: str = "ping"
    timeout_sec: float = 2.0


class UptimeConfig(BaseModel):
    targets: List[UptimeTarget] = Field(default_factory=list)
    check_interval_sec: int = 60
    db_path: str = "data/uptime.db"
    anti_flap_failures: int = 3


class TelegramConfig(BaseModel):
    enabled: bool = False
    bot_token: str = ""
    chat_id: str = ""


class EmailConfig(BaseModel):
    enabled: bool = False
    host: str = "smtp.gmail.com"
    port: int = 587
    use_tls: bool = True
    user: str = ""
    password: str = ""
    recipients: List[str] = Field(default_factory=list)


class NotificationsConfig(BaseModel):
    telegram: TelegramConfig = Field(default_factory=TelegramConfig)
    email: EmailConfig = Field(default_factory=EmailConfig)
    throttle_minutes: int = 30


class AppConfig(BaseModel):
    """Корневая модель конфигурации."""
    servers: List[ServerConfig] = Field(default_factory=list)
    disk: DiskConfig = Field(default_factory=DiskConfig)
    backup: BackupConfig = Field(default_factory=BackupConfig)
    ad: ADConfig = Field(default_factory=ADConfig)
    uptime: UptimeConfig = Field(default_factory=UptimeConfig)
    notifications: NotificationsConfig = Field(default_factory=NotificationsConfig)


def _expand(obj):
    """Рекурсивно заменить ${VAR} на значения окружения."""
    if isinstance(obj, str):
        return os.getenv(obj[2:-1], obj) if obj.startswith("${") and obj.endswith("}") else obj
    if isinstance(obj, list):
        return [_expand(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _expand(v) for k, v in obj.items()}
    return obj


def _ensure_example_files() -> None:
    """Создать config.yaml и .env из примеров, если их нет."""
    if CONFIG_EXAMPLE.exists() and not CONFIG_PATH.exists():
        CONFIG_PATH.write_text(CONFIG_EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
    if ENV_EXAMPLE.exists() and not ENV_PATH.exists():
        ENV_PATH.write_text(ENV_EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")


def load_config() -> AppConfig:
    """Загрузить YAML, подставить секреты из .env, валидировать."""
    _ensure_example_files()
    load_dotenv(ENV_PATH)
    if not CONFIG_PATH.exists():
        return AppConfig()
    raw = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) or {}
    raw = _expand(raw)
    n = raw.setdefault("notifications", {})
    tg = n.setdefault("telegram", {})
    tg.setdefault("bot_token", os.getenv("TG_BOT_TOKEN", ""))
    tg.setdefault("chat_id", os.getenv("TG_CHAT_ID", ""))
    em = n.setdefault("email", {})
    em.setdefault("user", os.getenv("SMTP_USER", ""))
    em.setdefault("password", os.getenv("SMTP_PASS", ""))
    return AppConfig.model_validate(raw)


def save_config(cfg: AppConfig) -> None:
    """Сохранить config.yaml, вырезав секреты (они в .env)."""
    data = cfg.model_dump(exclude_none=True)
    t = data["notifications"]["telegram"]
    t.pop("bot_token", None)
    t.pop("chat_id", None)
    e = data["notifications"]["email"]
    e.pop("user", None)
    e.pop("password", None)
    CONFIG_PATH.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")


def save_secrets(cfg: AppConfig) -> None:
    """Сохранить секреты в .env."""
    lines = [
        f"TG_BOT_TOKEN={cfg.notifications.telegram.bot_token}",
        f"TG_CHAT_ID={cfg.notifications.telegram.chat_id}",
        f"SMTP_USER={cfg.notifications.email.user}",
        f"SMTP_PASS={cfg.notifications.email.password}",
    ]
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
