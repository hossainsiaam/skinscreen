from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All settings come from environment variables or a .env file."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "SkinScreen"

    # "firebase" = verify Firebase ID tokens (production)
    # "dev"      = accept tokens like "dev:you@example.com" (local testing only)
    auth_mode: str = "dev"

    # "firebase" = Firestore (+ Cloud Storage if a bucket is set)
    # "local"    = SQLite file + images on disk (local testing only)
    storage_mode: str = "local"
    local_data_dir: str = "./data"

    # Firebase service account. Use ONE of these:
    firebase_credentials_file: str = ""   # path to the downloaded JSON key
    firebase_credentials_json: str = ""   # the JSON itself (handy on Render)
    # Leave empty on the free Spark plan: images are then kept in Firestore.
    firebase_storage_bucket: str = ""

    # AI Inference Service
    inference_url: str = "http://localhost:7860"
    inference_api_key: str = ""
    # Only if your Hugging Face Space is PRIVATE: a Hugging Face read token (hf_...)
    inference_hf_token: str = ""
    inference_timeout_s: float = 90.0  # free Hugging Face Spaces can take ~60 s to wake up

    # Upload rules
    max_upload_mb: float = 8.0
    max_image_side_px: int = 1600

    # Only accounts whose email was verified (link in the Firebase email) may use the API
    require_verified_email: bool = True

    # Email codes (sign up, password reset). Gmail: SMTP_USER = your Gmail address,
    # SMTP_PASSWORD = a 16 letter App Password (not your normal password).
    mail_mode: str = ""            # "smtp" or "log". Empty = smtp when SMTP_USER is set, else log
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 465
    smtp_user: str = ""
    smtp_password: str = ""
    mail_from: str = ""            # e.g. SkinScreen <yourname@gmail.com>
    otp_secret: str = ""           # any long random text; keeps codes valid across restarts
    code_ttl_s: int = 600
    code_resend_s: int = 60
    code_max_attempts: int = 5
    rate_codes_per_hour_email: int = 5
    rate_codes_per_hour_ip: int = 20

    # Result rules. Below this confidence the result is "inconclusive".
    # Empty = use the model's own MIN_CONFIDENCE (saved in gate.pkl by the notebook, 0.50).
    uncertain_threshold: float | None = None

    # Image quality thresholds (calibrate with tools/calibrate_quality.py)
    q_min_side_px: int = 224
    q_blur_error: float = 10.0
    q_blur_warning: float = 30.0
    q_dark_error: float = 40.0
    q_dark_warning: float = 70.0
    q_bright_error: float = 235.0
    q_glare_warning: float = 0.25
    q_skin_warning: float = 0.15

    # Rate limits (per user)
    rate_scans_per_minute: int = 6
    rate_scans_per_day: int = 100
    rate_quality_per_minute: int = 30

    # Plans (see plans.py). PLANS_ENFORCED=false lets everyone scan freely (handy for a live demo).
    plans_enforced: bool = True
    # "demo" = the Buy button switches the plan without real payment (prototype)
    # "off"  = buying is refused until a real payment gateway is added
    payments_mode: str = "demo"
    free_history_days: int = 30     # free plan: scans older than this are deleted
    ads_per_scan: int = 2           # free plan: rewarded ads needed for one screening
    ad_seconds: int = 15            # length of one rewarded ad
    max_ad_credits: int = 2         # unlocked screenings a user can keep unused
    rate_ads_per_day: int = 60
    pro_tokens_per_period: int = 30
    pro_period_days: int = 30

    consent_version: str = "1.0"

    # Comma separated list; "*" allows all (fine for a mobile app + local web testing)
    cors_origins: str = "*"


@lru_cache
def get_settings() -> Settings:
    return Settings()
