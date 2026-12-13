import os, secrets, hashlib, hmac, json
from datetime import datetime, timezone
from cryptography.fernet import Fernet
from sqlalchemy import create_engine, String, LargeBinary, Integer, DateTime, Text
from sqlalchemy.orm import declarative_base, mapped_column, sessionmaker

Base = declarative_base()
engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
Session = sessionmaker(engine, expire_on_commit=False)
cipher = Fernet(os.environ["KEY"])


def now():
    return datetime.now(timezone.utc)


def pack(data):
    return cipher.encrypt(json.dumps(data, sort_keys=True).encode())


def unpack(data):
    return json.loads(cipher.decrypt(data))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def password(value, salt=None):
    salt = salt or secrets.token_hex(16)
    return (
        salt
        + ":"
        + hashlib.scrypt(
            value.encode(), salt=salt.encode(), n=2**15, r=8, p=1, maxmem=67108864
        ).hex()
    )


class User(Base):
    __tablename__ = "users"
    name = mapped_column(String, primary_key=True)
    secret = mapped_column(String)
    role = mapped_column(String, default="owner")

    def check(self, value):
        return hmac.compare_digest(
            self.secret, password(value, self.secret.split(":")[0])
        )


class Record(Base):
    __tablename__ = "records"
    id = mapped_column(String, primary_key=True)
    owner = mapped_column(String, nullable=False, index=True)
    data = mapped_column(LargeBinary, nullable=False)

    def read(self):
        return dict(unpack(self.data), id=self.id, owner=self.owner)


class Log(Base):
    __tablename__ = "events"
    id = mapped_column(Integer, primary_key=True)
    time = mapped_column(DateTime(timezone=True), default=now)
    actor = mapped_column(String)
    event = mapped_column(Text)


class Rule(Base):
    __tablename__ = "rules"
    category = mapped_column(String, primary_key=True)
    archive = mapped_column(Integer)
    retain = mapped_column(Integer)
