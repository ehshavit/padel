import smtplib
from email.message import EmailMessage
from typing import Optional


class SMTPMailer:
    def __init__(self, host: str, port: int, username: str, password: str, sender: str) -> None:
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.sender = sender

    @classmethod
    def from_env(cls) -> Optional["SMTPMailer"]:
        import os

        host = os.environ.get("SMTP_HOST", "").strip()
        username = os.environ.get("SMTP_USERNAME", "").strip()
        password = os.environ.get("SMTP_PASSWORD", "").strip()
        sender = os.environ.get("SMTP_SENDER", "").strip()
        if not host or not username or not password or not sender:
            return None

        port_raw = os.environ.get("SMTP_PORT", "587").strip()
        port = int(port_raw)
        return cls(host=host, port=port, username=username, password=password, sender=sender)

    def send(self, to_email: str, subject: str, body: str) -> None:
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = self.sender
        message["To"] = to_email
        message.set_content(body)

        with smtplib.SMTP(self.host, self.port, timeout=30) as server:
            server.starttls()
            server.login(self.username, self.password)
            server.send_message(message)
