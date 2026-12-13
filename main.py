import os, base64, asyncio, secrets
from datetime import date
from contextlib import asynccontextmanager
from typing import Literal
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request, Response, Depends, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.exceptions import RequestValidationError
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from sqlalchemy import text
from pydantic import BaseModel, Field, ConfigDict
from model import (
    Base,
    engine,
    Session,
    User,
    Log,
    Record,
    Rule,
    now,
    password,
    digest,
    cipher,
    pack,
    unpack,
)
from cryptography.fernet import InvalidToken
import backup
from analysis_data import assess

history = MongoClient(
    os.environ["MONGO_URL"], serverSelectionTimeoutMS=2000
).eco.history


def require(ok, msg="Действие запрещено", code=403):
    if not ok:
        raise HTTPException(code, msg)


def db():
    with Session.begin() as s:
        s.execute(text("select pg_advisory_xact_lock(71987)"))
        yield s


def audit(s, u, event):
    s.add(Log(actor=u.name, event=event))


def rules(s):
    return {r.category: [r.archive, r.retain] for r in s.query(Rule)}


def records(s, u=None):
    q = s.query(Record)
    if u and u.role == "owner":
        q = q.filter_by(owner=u.name)
    return [r.read() for r in q]


def sweep():
    with Session.begin() as s:
        s.execute(text("select pg_advisory_xact_lock(71987)"))
        policies = rules(s)
        for r in s.query(Record):
            x = r.read()
            if (
                not x["archived"]
                and not x["hold"]
                and (date.today() - date.fromisoformat(x["access"])).days
                >= policies[x["category"]][0]
            ):
                r.data = pack(dict(x, archived=True))
                s.add(Log(actor="@timer", event="Архив " + r.id))


async def timer():
    while True:
        try:
            await asyncio.to_thread(sweep)
        except Exception:
            import logging

            logging.exception("Ошибка архивации")
        await asyncio.sleep(60)


@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    with Session.begin() as s:
        if not s.get(User, "admin"):
            s.add(
                User(
                    name="admin",
                    role="admin",
                    secret=password(os.environ["ADMIN_PASSWORD"]),
                )
            )
            for k, a, b in [
                ("Полис", 180, 1825),
                ("Убыток", 90, 1095),
                ("Расчёт", 30, 365),
            ]:
                s.add(Rule(category=k, archive=a, retain=b))
    task = asyncio.create_task(timer())
    yield
    task.cancel()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.exception_handler(RequestValidationError)
async def bad(req, e):
    return JSONResponse(
        {
            "detail": "Проверьте поле "
            + str(e.errors()[0]["loc"][-1])
            + " и формат данных"
        },
        422,
    )


@app.exception_handler(Exception)
async def error(req, e):
    return JSONResponse(
        {"detail": "Операция не выполнена. Проверьте подключение к хранилищам."}, 503
    )


@app.get("/")
@app.get("/author")
def page():
    return FileResponse("index.html")


@app.get("/app.js")
def script():
    return FileResponse("app.js")


class Login(BaseModel):
    name: str = Field(pattern=r"^[A-Za-z0-9_-]{3,30}$")
    pwd: str = Field(min_length=10, max_length=128)


@app.post("/auth/{mode}")
def auth(mode: Literal["signup", "login"], x: Login, res: Response, s=Depends(db)):
    u = s.get(User, x.name)
    if mode == "signup":
        require(not u, "Имя занято", 409)
        u = User(name=x.name, role="owner", secret=password(x.pwd))
        s.add(u)
    else:
        require(u and u.check(x.pwd), "Проверьте логин и пароль", 401)
    res.set_cookie(
        "token",
        cipher.encrypt(("login:" + u.name).encode()).decode(),
        httponly=True,
        samesite="strict",
        max_age=28800,
    )
    audit(s, u, mode)
    return u.role


def current(req: Request, s=Depends(db)):
    try:
        name = cipher.decrypt(req.cookies.get("token", "").encode(), ttl=28800).decode()
    except InvalidToken:
        raise HTTPException(401, "Войдите в систему")
    require(name.startswith("login:"))
    u = s.get(User, name[6:])
    require(u)
    if req.method != "GET":
        require(req.headers.get("x-eco") == "1")
    return u


@app.post("/logout")
def logout(res: Response, u=Depends(current)):
    res.delete_cookie("token")


@app.get("/state")
def state(
    dark: int = Query(90, ge=1),
    price: float = Query(3, ge=0, le=1e6),
    energy: float = Query(0.02, ge=0, le=1e6),
    budget: float = Query(10, gt=0, le=1e9),
    u=Depends(current),
    s=Depends(db),
):
    rows = records(s, u)
    policy = rules(s)
    stats = assess(rows, policy, dark, price, energy, budget)
    for x in rows:
        x.pop("body")
    scope = u.name if u.role == "owner" else "*"
    query = dict(scope=scope, dark=dark, budget=budget)
    trend = []
    online = True
    try:
        if u.role != "auditor":
            history.insert_one(
                dict(
                    **query,
                    time=now(),
                    index=stats["index"],
                    volume=stats["total"]["bytes"],
                    metrics=stats["percent"],
                )
            )
        trend = list(history.find(query, {"_id": 0}).sort("_id", -1).limit(30))[::-1]
    except PyMongoError:
        online = False
    audit(s, u, "Просмотр каталога")
    return dict(
        name=u.name,
        role=u.role,
        users=s.query(User).count(),
        rows=rows,
        rules=policy,
        stats=stats,
        trend=trend,
        online=online,
        accounts={a.name: a.role for a in s.query(User)} if u.role == "admin" else {},
        copies=backup.files() if u.role == "admin" else [],
        logs=[
            f"{l.time} • {l.actor} • {l.event}"
            for l in s.query(Log).order_by(Log.id.desc())
        ]
        if u.role in ("admin", "auditor")
        else [],
    )


class Meta(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, str_max_length=180)
    policy: str
    category: str
    department: str
    series: str = Field(min_length=1)
    version: int = Field(ge=1, le=100000)
    copy_type: Literal["оригинал", "резерв", "производная"]
    limit: int = Field(ge=0, le=10**12)
    paid: int = Field(ge=0, le=10**12)


class Item(Meta):
    model_config = ConfigDict(str_max_length=6000000)
    name: str = Field(min_length=1, max_length=180)
    body: str
    created: date
    modified: date
    access: date


@app.post("/import")
def load(items: list[Item], u=Depends(current), s=Depends(db)):
    require(u.role in ("owner", "admin"))
    require(0 < len(items) <= 500, "Выберите от 1 до 500 файлов", 422)
    policy = rules(s)
    for x in items:
        require(
            x.created <= x.modified <= date.today()
            and x.created <= x.access <= date.today()
            and x.category in policy,
            "Проверьте даты и категорию",
            422,
        )
        try:
            raw = base64.b64decode(x.body, validate=True)
        except ValueError:
            raise HTTPException(422, "Неверная кодировка файла")
        key = secrets.token_hex(12)
        data = dict(
            x.model_dump(mode="json"),
            sha=digest(raw),
            kind=Path(x.name).suffix.lower() or "без расширения",
            hold=False,
            archived=False,
            request="",
            verified=False,
        )
        s.add(Record(id=key, owner=u.name, data=pack(data)))
        audit(s, u, "Загрузка " + key)
    return len(items)


def get(s, u, key):
    r = s.get(Record, key)
    require(r and (u.role != "owner" or r.owner == u.name), "Документ недоступен", 404)
    return r, r.read()


@app.put("/edit/{key}")
def edit(key: str, m: Meta, u=Depends(current), s=Depends(db)):
    r, x = get(s, u, key)
    require(u.role in ("owner", "steward") and not x["archived"])
    require(m.category in rules(s))
    require(
        u.role == "steward" or m.category == x["category"],
        "Переклассификация доступна стюарду",
    )
    changed = [k for k, v in m.model_dump().items() if x[k] != v]
    r.data = pack(
        dict(
            x, **m.model_dump(), modified=str(date.today()), request="", verified=False
        )
    )
    audit(s, u, "Правка " + key + " " + ",".join(changed))


@app.post("/record/{key}/{op}")
def act(
    key: str,
    op: Literal["read", "archive", "delete", "approve", "hold", "verify", "unarchive"],
    confirm: str = "",
    u=Depends(current),
    s=Depends(db),
):
    r, x = get(s, u, key)
    audit(s, u, op + " " + key)
    if op == "read":
        require(u.role != "auditor")
        x["access"] = str(date.today())
    elif op in ("archive", "delete"):
        require(u.role == "owner" and not x["hold"])
        x["request"] = op
    elif op == "hold":
        require(u.role == "steward")
        x.update(hold=not x["hold"], request="")
    elif op == "verify":
        require(u.role == "steward")
        require(
            any(a["id"] != key and a["sha"] == x["sha"] for a in records(s)),
            "Совпадений нет",
            409,
        )
        x["verified"] = True
    else:
        require(u.role == "admin")
        if op == "unarchive":
            x["archived"] = False
        else:
            require(
                not x["hold"]
                and x["request"] in ("delete", "archive")
                and confirm == key,
                "Нужна действующая заявка и подтверждение",
                409,
            )
            if x["request"] == "delete":
                require(
                    (date.today() - date.fromisoformat(x["created"])).days
                    >= rules(s)[x["category"]][1],
                    "Срок хранения не истёк",
                    409,
                )
                s.delete(r)
                audit(s, u, "Удаление " + key)
                return
            x.update(archived=True, request="")
    r.data = pack(x)
    if op == "read":
        return x["body"]


@app.post("/role")
def role(
    name: str,
    value: Literal["owner", "steward", "admin", "auditor"],
    u=Depends(current),
    s=Depends(db),
):
    require(
        u.role == "admin" and name != u.name and name != "admin" and s.get(User, name)
    )
    s.get(User, name).role = value
    audit(s, u, "Роль " + name + " " + value)


@app.post("/rule")
def rule(
    category: str,
    archive: int = Query(ge=1),
    retain: int = Query(ge=1, le=36500),
    u=Depends(current),
    s=Depends(db),
):
    require(u.role == "steward")
    r = s.get(Rule, category)
    require(
        r and archive < retain,
        "Архивирование должно предшествовать истечению срока",
        422,
    )
    r.archive, r.retain = archive, retain
    audit(s, u, f"Сроки {category} {archive}/{retain}")


@app.post("/backup/{mode}")
def copies(
    mode: Literal["full", "increment", "verify", "restore"],
    name: str = "",
    confirm: bool = False,
    u=Depends(current),
    s=Depends(db),
):
    require(u.role == "admin")
    try:
        if mode in ("full", "increment"):
            require(
                mode == "full" or backup.files(), "Сначала создайте полную копию", 409
            )
            name = backup.save(records(s), mode == "increment")
        require(name in backup.files(), "Копия не найдена", 404)
        data = backup.restore(name)
    except (OSError, ValueError, InvalidToken, KeyError):
        raise HTTPException(409, "Цепочка повреждена или недоступна")
    if mode == "restore":
        require(confirm)
        require(
            not any(x["hold"] and data.get(x["id"]) != x for x in records(s)),
            "Восстановление затронет спор",
            409,
        )
        s.query(Record).delete()
        for k, x in data.items():
            s.add(Record(id=k, owner=x["owner"], data=pack(x)))
        s.flush()
        require(
            backup.checksum({x["id"]: x for x in records(s)}) == backup.checksum(data),
            "Ошибка сверки",
            409,
        )
    audit(s, u, mode + " " + name)
    return dict(name=name, count=len(data), sha=backup.checksum(data))
