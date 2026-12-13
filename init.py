import os, secrets
from base64 import urlsafe_b64encode

password = secrets.token_hex(24)
with open(os.open(".env", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
    print(
        "DB_PASSWORD=" + password,
        "DATABASE_URL=postgresql+psycopg://postgres:" + password + "@db/postgres",
        "MONGO_URL=mongodb://history:27017",
        "KEY=" + urlsafe_b64encode(os.urandom(32)).decode(),
        "ADMIN_PASSWORD=" + secrets.token_urlsafe(16),
        sep="\n",
        file=f,
    )
