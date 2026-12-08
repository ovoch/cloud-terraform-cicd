import pytest


@pytest.mark.asyncio
async def test_health_and_metrics(client):
    health = await client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["db"] == "connected"

    metrics = await client.get("/metrics")
    assert metrics.status_code == 200
    assert metrics.json()["total_requests"] >= 1


@pytest.mark.asyncio
async def test_signup_signin_and_rbac(client):
    r1 = await client.post(
        "/api/auth/signup",
        json={"username": "alice", "email": "alice@example.com", "password": "Password1!"},
    )
    assert r1.status_code == 201
    assert r1.json()["roles"] == ["user"]
    assert "password_hash" not in r1.json()

    r_dup = await client.post(
        "/api/auth/signup",
        json={"username": "alice", "email": "other@example.com", "password": "Password1!"},
    )
    assert r_dup.status_code == 409

    bad_login = await client.post(
        "/api/auth/signin",
        json={"username": "alice", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["code"] == "INVALID_CREDENTIALS"

    login = await client.post(
        "/api/auth/signin",
        json={"username": "alice", "password": "Password1!"},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    assert (await client.get("/api/test/user", headers=headers)).status_code == 200
    assert (await client.get("/api/test/admin", headers=headers)).status_code == 403


@pytest.mark.asyncio
async def test_refresh_single_use_rotation_and_logout(client):
    await client.post(
        "/api/auth/signup",
        json={"username": "bob", "email": "bob@example.com", "password": "Password1!"},
    )
    login = await client.post(
        "/api/auth/signin",
        json={"username": "bob", "password": "Password1!"},
    )
    old_refresh = login.json()["refresh_token"]

    ref1 = await client.post("/api/auth/refresh", json={"refresh_token": old_refresh})
    assert ref1.status_code == 200
    new_access = ref1.json()["access_token"]
    new_refresh = ref1.json()["refresh_token"]
    assert new_refresh != old_refresh

    replay = await client.post("/api/auth/refresh", json={"refresh_token": old_refresh})
    assert replay.status_code == 401
    assert replay.json()["code"] == "REFRESH_TOKEN_INVALID"

    logout = await client.post("/api/auth/logout", headers={"Authorization": f"Bearer {new_access}"})
    assert logout.status_code == 200

    after_logout = await client.post("/api/auth/refresh", json={"refresh_token": new_refresh})
    assert after_logout.status_code == 401


@pytest.mark.asyncio
async def test_variant15_password_history_window(client):
    await client.post(
        "/api/auth/signup",
        json={"username": "carol", "email": "carol@example.com", "password": "PassWord1!"},
    )

    async def signin_and_change(current_pwd: str, new_pwd: str):
        r = await client.post(
            "/api/auth/signin",
            json={"username": "carol", "password": current_pwd},
        )
        assert r.status_code == 200
        headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
        return await client.post(
            "/api/auth/change-password",
            json={"current_password": current_pwd, "new_password": new_pwd},
            headers=headers,
        )

    assert (await signin_and_change("PassWord1!", "PassWord2!")).status_code == 200

    reused = await signin_and_change("PassWord2!", "PassWord1!")
    assert reused.status_code == 400
    assert reused.json()["code"] == "PASSWORD_REUSED"

    assert (await signin_and_change("PassWord2!", "PassWord3!")).status_code == 200

    reused2 = await signin_and_change("PassWord3!", "PassWord1!")
    assert reused2.status_code == 400
    assert reused2.json()["code"] == "PASSWORD_REUSED"

    assert (await signin_and_change("PassWord3!", "PassWord4!")).status_code == 200
    assert (await signin_and_change("PassWord4!", "PassWord1!")).status_code == 200
