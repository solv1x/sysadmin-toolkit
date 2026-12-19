"""Active Directory. Windows — через ADsProvider; иначе заглушка."""
from __future__ import annotations
import platform
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional


@dataclass
class ADUser:
    name: str
    sam_account: str
    email: Optional[str] = None
    password_last_set: Optional[datetime] = None
    last_logon: Optional[datetime] = None
    groups: List[str] = field(default_factory=list)
    enabled: bool = True


@dataclass
class ADComputer:
    name: str
    os: Optional[str] = None
    last_logon: Optional[datetime] = None
    enabled: bool = True


class ADModule:
    """Обёртка над AD. Реальные LDAP-запросы — заготовка под домен."""

    def __init__(self, domain: str = ""):
        self.domain = domain
        self._win = platform.system() == "Windows"
        self._conn = None
        if self._win:
            try:
                import win32com.client
                c = win32com.client.Dispatch("ADODB.Connection")
                c.Provider = "ADsDSOObject"
                c.Open("ADs Provider")
                self._conn = c
            except Exception:
                self._conn = None

    def is_available(self) -> bool:
        return self._win and self._conn is not None

    def get_expired_passwords(self) -> List[ADUser]:
        return []

    def get_expiring_passwords(self, days: int = 14) -> List[ADUser]:
        return []

    def get_inactive_users(self, days: int = 90) -> List[ADUser]:
        return []

    def get_users_without_groups(self) -> List[ADUser]:
        return []

    def get_offline_computers(self, days: int = 30) -> List[ADComputer]:
        return []
