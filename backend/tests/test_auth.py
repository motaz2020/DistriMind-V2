"""Authentication, refresh-rotation and password-reset tests."""

from __future__ import annotations

from httpx import AsyncClient


async def test_signup_creates_retailer_and_returns_tokens(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/signup",
        json={
            "email": "new-retailer@example.com",
            "password": "StrongPass123",
            "full_name": "New Retailer",
            "retailer_name": "New Retail Co",
            "city": "Riyadh",
        },
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["token_type"] == "bearer"
    assert payload["user"]["role"] == "retailer"
    assert payload["access_token"]

    me = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {payload['access_token']}"}
    )
    assert me.status_code == 200
    assert me.json()["email"] == "new-retailer@example.com"


async def test_public_signup_cannot_create_manager(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/signup",
        json={
            "email": "sneaky@example.com",
            "password": "StrongPass123",
            "full_name": "Sneaky",
            "role": "manager",
        },
    )
    assert response.status_code == 422


async def test_login_and_refresh_rotation(client: AsyncClient, seed_world) -> None:
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_world["manager_email"], "password": seed_world["manager_password"]},
    )
    assert login.status_code == 200
    tokens = login.json()

    refreshed = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 200
    replacement = refreshed.json()
    assert replacement["refresh_token"] != tokens["refresh_token"]

    reused = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert reused.status_code == 401


async def test_wrong_password_is_rejected(client: AsyncClient, seed_world) -> None:
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_world["manager_email"], "password": "not-the-password"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_failed"


async def test_password_reset_flow(client: AsyncClient, seed_world) -> None:
    request = await client.post(
        "/api/v1/auth/forgot-password", json={"email": seed_world["retailer_email"]}
    )
    assert request.status_code == 202
    token = request.json()["reset_token"]
    assert token

    reset = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "BrandNewPass123"},
    )
    assert reset.status_code == 200

    stale = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_world["retailer_email"], "password": seed_world["retailer_password"]},
    )
    assert stale.status_code == 401

    fresh = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_world["retailer_email"], "password": "BrandNewPass123"},
    )
    assert fresh.status_code == 200


async def test_login_envelope_has_no_secrets(client: AsyncClient, seed_world) -> None:
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_world["manager_email"], "password": seed_world["manager_password"]},
    )
    payload = response.json()
    assert "hashed_password" not in payload["user"]
    assert "password" not in payload["user"]
