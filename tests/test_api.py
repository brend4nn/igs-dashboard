from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from jose import jwt
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import database
from main import app

PASSWORD = "securepassword123"
SECRET = "integration-test-signing-secret-only-for-pytest"


@pytest.fixture
def client(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=engine))
    monkeypatch.setenv("JWT_SECRET_KEY", SECRET)
    monkeypatch.setenv("JWT_ALGORITHM", "HS256")
    monkeypatch.setenv("IGS_ADMIN_PASSWORD", PASSWORD)
    with TestClient(app) as test_client:
        yield test_client
    engine.dispose()


def login(client, password=PASSWORD):
    return client.post("/token", data={"username": "admin", "password": password})


@pytest.fixture
def auth(client):
    return {"Authorization": f"Bearer {login(client).json()['access_token']}"}


def test_login_success(client):
    response = login(client)
    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"


def test_wrong_password(client):
    assert login(client, "wrong").status_code == 401


@pytest.mark.parametrize("path", ["/tracts/", "/tracts/06037102107", "/users/me"])
def test_unauthorized(client, path):
    assert client.get(path).status_code == 401


def test_list_tracts(client, auth):
    result = client.get("/tracts/", headers=auth)
    assert result.status_code == 200
    assert len(result.json()) == 10
    assert all(len(row["census_tract"]) == 11 and row["census_tract"].startswith("0") for row in result.json())


def test_get_tract(client, auth):
    assert client.get("/tracts/06037102107", headers=auth).json()["inclusion_score"] == 45
    assert client.get("/tracts/00000000000", headers=auth).status_code == 404
    assert client.get("/tracts/invalid", headers=auth).status_code == 422


def test_identity(client, auth):
    assert client.get("/users/me", headers=auth).json() == {"username": "admin"}


def test_expired_token(client):
    token = jwt.encode({"sub": "admin", "exp": datetime(2000, 1, 1, tzinfo=timezone.utc)}, SECRET, algorithm="HS256")
    assert client.get("/tracts/", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_second_csv_deduplication(client, auth, tmp_path):
    extra = tmp_path / "extra.csv"
    extra.write_text("census_tract,inclusion_score,growth_score,economy_score,community_score\n"
                     "06037102107,99,99,99,99\n06037102108,10,20,30,40\n06037102108,50,60,70,80\n")
    assert database.init_db(database.ROOT / "igs_data.csv", extra) == 1
    assert database.init_db(extra) == 0
    assert client.get("/tracts/06037102107", headers=auth).json()["inclusion_score"] == 45
    assert client.get("/tracts/06037102108", headers=auth).json()["inclusion_score"] == 10
