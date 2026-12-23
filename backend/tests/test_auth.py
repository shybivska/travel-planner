from datetime import timedelta

from sqlalchemy import select

from app.models import User
from app.security import create_access_token

EMAIL = "auth-test@example.com"
PASSWORD = "secret123"


def register(client, email=EMAIL, password=PASSWORD):
    return client.post("/api/auth/register", json={"email": email, "password": password})


def login(client, email=EMAIL, password=PASSWORD):
    return client.post("/api/auth/login", data={"username": email, "password": password})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_register_stores_only_hash(client, db):
    response = register(client)
    assert response.status_code == 201
    assert not {"password", "password_hash"} & response.json().keys()
    user = db.scalar(select(User).where(User.email == EMAIL))
    assert user.password_hash.startswith("$argon2")
    assert PASSWORD not in user.password_hash


def test_email_is_unique_regardless_of_case(client):
    register(client)
    assert register(client, email=EMAIL.upper()).status_code == 409


def test_login_and_me(client):
    register(client)
    token = login(client, email=EMAIL.upper()).json()["access_token"]
    assert client.get("/api/auth/me", headers=bearer(token)).json()["email"] == EMAIL


def test_wrong_password_and_unknown_email_look_the_same(client):
    register(client)
    wrong = login(client, password="wrong-password1")
    unknown = login(client, email="nobody@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_bad_tokens_are_rejected(client):
    user_id = register(client).json()["id"]
    expired = create_access_token(user_id, timedelta(seconds=-1))
    for headers in ({}, bearer("garbage"), bearer(expired)):
        assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_validation_errors_are_readable_and_hide_password(client):
    response = register(client, email="not-an-email", password="short")
    assert response.status_code == 422
    fields = {error["field"]: error["message"] for error in response.json()["errors"]}
    assert fields["email"] == "Некоректна адреса email"
    assert fields["password"] == "Щонайменше 8 символів"
    assert "short" not in response.text
