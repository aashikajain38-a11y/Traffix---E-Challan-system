import os


def setting(name: str, default: str) -> str:
    return os.getenv(name, default).strip()


APP_ENV = setting("APP_ENV", "development").lower()
DATABASE_URL = setting("DATABASE_URL", "sqlite:///./traffic_challans.db")
APP_SECRET_KEY = setting("APP_SECRET_KEY", "")
SESSION_COOKIE_NAME = "traffic_session"
SESSION_MAX_AGE_SECONDS = 8 * 60 * 60

if APP_ENV == "production" and len(APP_SECRET_KEY) < 32:
    raise RuntimeError("APP_SECRET_KEY must be set to at least 32 characters in production.")

if not APP_SECRET_KEY:
    APP_SECRET_KEY = "local-development-secret-change-before-deployment"

VIOLATIONS = {
    "No Helmet": 1000,
    "No Seat Belt": 1000,
    "Red Light Violation": 1000,
    "Over Speeding": 2000,
    "Wrong Parking": 500,
    "Driving Without Valid Documents": 5000,
}
