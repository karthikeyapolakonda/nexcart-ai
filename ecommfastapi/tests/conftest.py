import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Only inject fake test defaults when NOT running real PostgreSQL integration tests
# (otherwise python-decouple reads real DATABASE_URL/JWT_* from ecommfastapi/.env)
if os.getenv("RUN_PG_INTEGRATION") != "1":
    os.environ.setdefault("DATABASE_URL", "postgresql://test:test@localhost:5432/nexcart_test")
    os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-not-for-production-0123456789abcdef")
    os.environ.setdefault("JWT_ALGORITHM", "HS256")
    os.environ.setdefault("JWT_ACCESS_TOKEN_TIME_MIN", "60")
    os.environ.setdefault("JWT_REFRESH_TOKEN_TIME_DAY", "7")
    os.environ.setdefault("EMAIL_VERIFICATION_TOKEN_TIME_HOUR", "24")
    os.environ.setdefault("EMAIL_PASSWORD_RESET_TOKEN_TIME_HOUR", "1")
