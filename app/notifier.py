"""Telegram + Email + throttling (LRU по ключу)."""
from __future__ import annotations
import smtplib
import time
from collections import OrderedDict
from email.message import EmailMessage
import requests
from loguru import logger
from app.config import NotificationsConfig


class ThrottleCache:
    """LRU-кэш: не слать одно и то же чаще throttle_seconds."""

    def __init__(self, max_size: int = 1000):
        self._c: "OrderedDict[str, float]" = OrderedDict()
        self._max = max_size

    def should_send(self, key: str, secs: int) -> bool:
        now = time.time()
        if key in self._c and now - self._c[key] < secs:
            return False
        self._c[key] = now
        self._c.move_to_end(key)
        if len(self._c) > self._max:
            self._c.popitem(last=False)
        return True


class Notifier:
    """Отправка алертов наружу с throttling."""

    def __init__(self, config: NotificationsConfig):
        self._cfg = config
        self._th = ThrottleCache()
        self._sec = max(0, config.throttle_minutes) * 60

    def send_alert(self, key: str, subject: str, body: str) -> None:
        """Отправить алерт, если не притуплен по ключу."""
        if not self._th.should_send(key, self._sec):
            logger.debug(f"throttle: {key}")
            return
        if self._cfg.telegram.enabled:
            self._tg(subject, body)
        if self._cfg.email.enabled:
            self._em(subject, body)

    def _tg(self, s: str, b: str) -> None:
        try:
            t = self._cfg.telegram
            requests.post(f"https://api.telegram.org/bot{t.bot_token}/sendMessage",
                          json={"chat_id": t.chat_id, "text": f"<b>{s}</b>\n{b}",
                                "parse_mode": "HTML"}, timeout=10)
            logger.info("telegram sent")
        except Exception as e:
            logger.error(f"telegram fail: {e}")

    def _em(self, s: str, b: str) -> None:
        try:
            m = self._cfg.email
            msg = EmailMessage()
            msg["Subject"] = s
            msg["From"] = m.user
            msg["To"] = ", ".join(m.recipients)
            msg.set_content(b)
            with smtplib.SMTP(m.host, m.port, timeout=10) as smtp:
                if m.use_tls:
                    smtp.starttls()
                smtp.login(m.user, m.password)
                smtp.send_message(msg)
            logger.info("email sent")
        except Exception as e:
            logger.error(f"email fail: {e}")
