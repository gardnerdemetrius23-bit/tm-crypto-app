"""Notification utilities for crypto analytics alerts.

This module encapsulates the logic required to send notifications
via email (using Gmail SMTP or SendGrid) and push notifications
using either Pushover or Firebase Cloud Messaging (FCM). The
NotificationManager class reads from the application configuration
to determine which providers are enabled and dispatches messages
accordingly. Each notifier method will silently do nothing if
insufficient configuration is provided. Exceptions are raised on
HTTP or SMTP errors to aid debugging.
"""

from __future__ import annotations

import json
import smtplib
from email.message import EmailMessage
from typing import Iterable, Optional, Tuple, List

import requests

from .config import AppConfig


class NotificationManager:
    """Dispatch notifications via configured email and push providers."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def send_email(self, subject: str, body: str, to_addrs: Optional[Iterable[str]] = None) -> None:
        """Send an email to one or more recipients.

        Depending on ``config.email_provider`` this method will send
        via Gmail or SendGrid. If no provider is configured or if
        required credentials are missing the call is silently
        ignored. Errors from the underlying HTTP or SMTP library will
        propagate to the caller to aid troubleshooting.

        Parameters
        ----------
        subject: str
            Subject line of the email.
        body: str
            Body text of the email.
        to_addrs: Iterable[str], optional
            List of recipient email addresses. If omitted the
            ``GMAIL_EMAIL`` or ``SENDGRID_FROM_EMAIL`` environment
            value from the config will be used as the sole recipient.
        """
        provider = self.config.email_provider.lower()
        recipients = list(to_addrs) if to_addrs else []
        if provider == "gmail":
            if not (self.config.gmail_email and self.config.gmail_app_password):
                return  # missing credentials
            if not recipients:
                recipients = [self.config.gmail_email]
            self._send_email_gmail(subject, body, recipients)
        elif provider == "sendgrid":
            if not (self.config.sendgrid_api_key and self.config.sendgrid_from_email):
                return
            if not recipients:
                recipients = [self.config.sendgrid_from_email]
            self._send_email_sendgrid(subject, body, recipients)
        else:
            # No email provider configured
            return

    def _send_email_gmail(self, subject: str, body: str, recipients: List[str]) -> None:
        """Send an email using Gmail SMTP with app password.

        The Gmail account and app password must be supplied in the
        configuration. SSL/TLS is used on port 587. Multiple
        recipients may be specified.
        """
        msg = EmailMessage()
        msg["From"] = self.config.gmail_email
        msg["To"] = ", ".join(recipients)
        msg["Subject"] = subject
        msg.set_content(body)
        with smtplib.SMTP("smtp.gmail.com", 587) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.login(self.config.gmail_email, self.config.gmail_app_password)
            smtp.send_message(msg)

    def _send_email_sendgrid(self, subject: str, body: str, recipients: List[str]) -> None:
        """Send an email using the SendGrid API.

        Builds the JSON payload expected by SendGrid and performs a
        POST request to the v3/mail/send endpoint. Requires a valid
        API key and sender address in the configuration.
        """
        # Build the SendGrid message payload
        payload = {
            "personalizations": [
                {
                    "to": [{"email": addr} for addr in recipients],
                    "subject": subject,
                }
            ],
            "from": {"email": self.config.sendgrid_from_email},
            "content": [
                {
                    "type": "text/plain",
                    "value": body,
                }
            ],
        }
        headers = {
            "Authorization": f"Bearer {self.config.sendgrid_api_key}",
            "Content-Type": "application/json",
        }
        resp = requests.post(
            "https://api.sendgrid.com/v3/mail/send",
            headers=headers,
            data=json.dumps(payload),
            timeout=30,
        )
        if resp.status_code >= 400:
            raise RuntimeError(
                f"SendGrid email failed with status {resp.status_code}: {resp.text}"
            )

    def send_push(self, title: str, message: str, tokens: Optional[Iterable[str]] = None) -> None:
        """Send a push notification via the configured provider.

        Parameters
        ----------
        title: str
            The title of the notification.
        message: str
            The body text of the notification.
        tokens: Iterable[str], optional
            A list of target device tokens for providers that support
            addressing multiple devices (e.g. FCM). If omitted all
            known tokens will be notified (when using FCM). For
            Pushover this parameter is ignored as the user key is
            configured globally.
        """
        provider = self.config.push_provider.lower()
        if provider == "pushover":
            # Send a single push to the configured user key
            if not (self.config.pushover_api_token and self.config.pushover_user_key):
                return
            self._send_push_pushover(title, message)
        elif provider == "firebase":
            # Send a push via Firebase to the provided tokens (or all)
            if not self.config.fcm_server_key:
                return
            self._send_push_fcm(title, message, tokens)
        else:
            # No push provider configured
            return

    def _send_push_pushover(self, title: str, message: str) -> None:
        """Send a push notification via Pushover.

        Uses the configured API token and user key. See
        https://pushover.net/api for details on the request format.
        """
        payload = {
            "token": self.config.pushover_api_token,
            "user": self.config.pushover_user_key,
            "title": title,
            "message": message,
            "priority": 0,
        }
        resp = requests.post(
            "https://api.pushover.net/1/messages.json", data=payload, timeout=30
        )
        if resp.status_code >= 400:
            raise RuntimeError(
                f"Pushover notification failed with status {resp.status_code}: {resp.text}"
            )

    def _send_push_fcm(self, title: str, message: str, tokens: Optional[Iterable[str]]) -> None:
        """Send a notification via Firebase Cloud Messaging (FCM).

        Builds a message payload and sends it to each device token via the
        FCM HTTP API. If ``tokens`` is None or empty the call
        silently does nothing. Each device token in the list will
        receive the same notification. An exception will be raised if
        the request fails.
        """
        if not tokens:
            return
        headers = {
            "Authorization": f"key={self.config.fcm_server_key}",
            "Content-Type": "application/json",
        }
        for device_token in tokens:
            payload = {
                "to": device_token,
                "notification": {
                    "title": title,
                    "body": message,
                },
                "priority": "high",
            }
            resp = requests.post(
                "https://fcm.googleapis.com/fcm/send",
                headers=headers,
                data=json.dumps(payload),
                timeout=30,
            )
            if resp.status_code >= 400:
                raise RuntimeError(
                    f"FCM notification failed with status {resp.status_code}: {resp.text}"
                )