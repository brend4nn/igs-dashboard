import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Annotated

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Path, Request
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import ROOT, SCORES, CensusTract, get_db, init_db

load_dotenv(ROOT / ".env")
oauth2 = OAuth2PasswordBearer(tokenUrl="token")
passwords = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")
algorithm = "HS256"


@asynccontextmanager
async def lifespan(app):
    secret = os.getenv("JWT_SECRET_KEY", "")
    password = os.getenv("IGS_ADMIN_PASSWORD", "")
    if len(secret) < 32 or not password or os.getenv("JWT_ALGORITHM", algorithm) != algorithm:
        raise RuntimeError("Set a JWT_SECRET_KEY of at least 32 characters and IGS_ADMIN_PASSWORD. Use HS256.")
    app.state.secret = secret
    app.state.users = {"admin": passwords.hash(password)}
    init_db()
    yield


app = FastAPI(title="IGS API", lifespan=lifespan)
Score = Annotated[float, Field(ge=0, le=100)]
TractID = Annotated[str, Field(pattern=r"^[0-9]{11}$")]


class CensusTractModel(BaseModel):
    census_tract: TractID
    inclusion_score: Score
    growth_score: Score
    economy_score: Score
    community_score: Score


class Token(BaseModel):
    access_token: str
    token_type: str


class User(BaseModel):
    username: str


def unauthorized(detail):
    return HTTPException(401, detail=detail, headers={"WWW-Authenticate": "Bearer"})


def current_user(request: Request, token: Annotated[str, Depends(oauth2)]):
    try:
        claims = jwt.decode(token, request.app.state.secret, algorithms=[algorithm],
                            options={"require_exp": True, "require_sub": True})
    except JWTError as exc:
        raise unauthorized("Invalid or expired token") from exc
    username = claims["sub"]
    if username not in request.app.state.users:
        raise unauthorized("Invalid token subject")
    return username


@app.post("/token", response_model=Token)
def login(request: Request, form: Annotated[OAuth2PasswordRequestForm, Depends()]):
    users = request.app.state.users
    password_hash = users.get(form.username, users["admin"])
    if not passwords.verify(form.password, password_hash) or form.username not in users:
        raise unauthorized("Incorrect username or password")
    expiration = datetime.now(timezone.utc) + timedelta(minutes=30)
    token = jwt.encode({"sub": form.username, "exp": expiration},
                       request.app.state.secret, algorithm=algorithm)
    return {"access_token": token, "token_type": "bearer"}


def tract_dict(tract):
    return {"census_tract": tract.census_tract,
            **{score: getattr(tract, score) for score in SCORES}}


@app.get("/tracts/", response_model=list[CensusTractModel], dependencies=[Depends(current_user)])
def get_tracts(db: Annotated[Session, Depends(get_db)]):
    rows = db.scalars(select(CensusTract).order_by(CensusTract.census_tract))
    return [tract_dict(row) for row in rows]


@app.get("/tracts/{census_tract}", response_model=CensusTractModel,
         dependencies=[Depends(current_user)])
def get_tract(census_tract: Annotated[str, Path(pattern=r"^[0-9]{11}$")],
              db: Annotated[Session, Depends(get_db)]):
    row = db.scalar(select(CensusTract).where(CensusTract.census_tract == census_tract))
    if row is None:
        raise HTTPException(404, detail="Census tract not found")
    return tract_dict(row)


@app.get("/users/me", response_model=User)
def me(username: Annotated[str, Depends(current_user)]):
    return {"username": username}
