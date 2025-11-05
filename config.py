"""Application configuration module.

This module defines the AppConfig class which loads configuration
settings from environment variables. These settings control how
the application interacts with external services such as the
Token Metrics API, email providers, and push notification
providers. Defaults are provided to facilitate local development
and testing without requiring explicit configuration. In a
production deployment you should set the relevant environment
variables to your own values.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class AppConfig:
    """Configuration parameters for the crypto analytics application.

    Attributes defined here are read from the process environment
    variables when the class is instantiated. Where a variable is not
    provided the default value listed here is used instead. See the
    README or deployment documentation for details on required
    variables for full functionality.
    """

    # Token Metrics API configuration
    tokenmetrics_api_key: str = os.getenv("TOKENMETRICS_API_KEY", "")
    tokenmetrics_base_url: str = os.getenv("TOKENMETRICS_BASE_URL", "https://api.tokenmetrics.com")

    # Scanning parameters
    max_price: float = float(os.getenv("MAX_PRICE", "0.02"))
    min_tm_grade: float = float(os.getenv("MIN_TM_GRADE", "60"))
    min_fundamental_grade: float = float(os.getenv("MIN_FUND_GRADE", "70"))
    top_n: int = int(os.getenv("TOP_N", "20"))

    # Scheduling intervals (in seconds)
    signal_check_interval: int = int(os.getenv("SIGNAL_CHECK_INTERVAL", str(15 * 60)))  # 15 minutes
    scanner_interval: int = int(os.getenv("SCANNER_INTERVAL", str(60 * 60)))  # 1 hour

    # Email notification configuration
    email_provider: str = os.getenv("EMAIL_PROVIDER", "")  # "gmail" or "sendgrid" or empty
    # Gmail settings (only used if email_provider == "gmail")
    gmail_email: str = os.getenv("GMAIL_EMAIL", "")
    gmail_app_password: str = os.getenv("GMAIL_APP_PASSWORD", "")
    # SendGrid settings (only used if email_provider == "sendgrid")
    sendgrid_api_key: str = os.getenv("SENDGRID_API_KEY", "")
    sendgrid_from_email: str = os.getenv("SENDGRID_FROM_EMAIL", "")

    # Push notification configuration
    push_provider: str = os.getenv("PUSH_PROVIDER", "")  # "pushover" or "firebase" or empty
    # Pushover settings
    pushover_user_key: str = os.getenv("PUSHOVER_USER_KEY", "")
    pushover_api_token: str = os.getenv("PUSHOVER_API_TOKEN", "")
    # Firebase settings
    fcm_server_key: str = os.getenv("FCM_SERVER_KEY", "")

    # Database configuration
    db_path: str = os.getenv("DB_PATH", os.path.join(os.path.dirname(__file__), "data.sqlite3"))

    # Miscellaneous
    app_name: str = os.getenv("APP_NAME", "crypto-analytics-app")


def get_config() -> AppConfig:
    """Helper function to instantiate the AppConfig.

    Returns
    -------
    AppConfig
        The application configuration loaded from environment variables.
    """
    return AppConfig()