from __future__ import annotations

import smtplib
from email.message import EmailMessage

SMTP_HOST = "mailpit"
SMTP_PORT = 1025


def main() -> None:
    message = EmailMessage()
    message["From"] = "no-reply@clinilink.test"
    message["To"] = "probe@clinilink.test"
    message["Subject"] = "CliniLink SMTP probe"
    message.set_content("If you can read this in the Mailpit inbox, SMTP works.")
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=5) as smtp:
        smtp.send_message(message)
    print("sent")


if __name__ == "__main__":
    main()
