from .conftest import login

API = "/api/v1"


def role_id(admin, name):
    return next(r["id"] for r in admin.get(f"{API}/roles").json()["data"] if r["name"] == name)


def create_user(admin, username="alice", role="USER"):
    return admin.post(f"{API}/users", json={
        "username": username, "full_name": "Alice Nguyen",
        "password": "UserPass123", "role_id": role_id(admin, role),
    })


def test_health_and_origin_check(make_client):
    client = make_client()
    assert client.get(f"{API}/health").status_code == 200
    res = client.post(f"{API}/auth/logout", headers={"Origin": "http://evil.example"})
    assert res.status_code == 403


def test_first_login_must_change_password(make_client):
    client = make_client()
    res = login(client, "admin", "InitPass123")
    assert res.json()["data"]["must_change_password"] is True
    assert client.cookies.get("access_token") not in res.text
    assert client.get(f"{API}/users/me").status_code == 200
    assert client.get(f"{API}/users").status_code == 403
    assert client.post(f"{API}/auth/refresh").status_code == 200
    res = client.patch(f"{API}/users/me/password",
                       json={"current_password": "InitPass123", "new_password": "InitPass123"})
    assert res.status_code == 400


def test_validation_does_not_echo_password(make_client):
    res = make_client().post(f"{API}/auth/login", json={"password": "secret-value"})
    assert res.status_code == 422
    assert "secret-value" not in res.text


def test_new_login_revokes_previous_refresh_token(admin, make_client):
    other = make_client()
    login(other, "admin", "AdminPass123")
    assert admin.post(f"{API}/auth/refresh").status_code == 401
    assert other.post(f"{API}/auth/refresh").status_code == 200


def test_create_list_and_duplicate(admin):
    assert create_user(admin).status_code == 201
    assert create_user(admin).status_code == 409
    data = admin.get(f"{API}/users", params={"search": "ALI", "page_size": 1}).json()["data"]
    assert data["pagination"]["total_items"] == 1
    assert "password_hash" not in data["items"][0]
    assert admin.get(f"{API}/users", params={"page_size": 101}).status_code == 422


def test_self_protection(admin):
    me = admin.get(f"{API}/users/me").json()["data"]["id"]
    assert admin.patch(f"{API}/users/{me}/status", json={"is_active": False}).status_code == 403
    res = admin.patch(f"{API}/users/{me}", json={"role_id": role_id(admin, "USER")})
    assert res.status_code == 403


def test_disable_account(admin, make_client):
    user_id = create_user(admin).json()["data"]["id"]
    client = make_client()
    login(client, "alice", "UserPass123")
    assert admin.patch(f"{API}/users/{user_id}/status", json={"is_active": False}).status_code == 200
    assert client.get(f"{API}/users/me").status_code == 401
    assert client.post(f"{API}/auth/refresh").status_code == 401
    assert login(client, "alice", "UserPass123").status_code == 401


def test_role_and_permission_rules(admin):
    admin_role = role_id(admin, "ADMIN")
    assert admin.delete(f"{API}/roles/{admin_role}").status_code == 409
    res = admin.put(f"{API}/roles/{admin_role}/permissions", json={"permission_ids": []})
    assert res.status_code == 409
    res = admin.post(f"{API}/roles", json={"name": "MANAGER"})
    assert res.status_code == 201
    new_id = res.json()["data"]["id"]
    assert create_user(admin, "bob", "MANAGER").status_code == 201
    assert admin.delete(f"{API}/roles/{new_id}").status_code == 409


def test_custom_role_cannot_create_admin(admin, make_client):
    manager = admin.post(f"{API}/roles", json={"name": "MANAGER"}).json()["data"]["id"]
    wanted = [p["id"] for p in admin.get(f"{API}/permissions").json()["data"]]
    admin.put(f"{API}/roles/{manager}/permissions", json={"permission_ids": wanted})
    create_user(admin, "mgr", "MANAGER")
    client = make_client()
    login(client, "mgr", "UserPass123")
    client.patch(f"{API}/users/me/password",
                 json={"current_password": "UserPass123", "new_password": "MgrPass1234"})
    login(client, "mgr", "MgrPass1234")
    assert create_user(client, "evil", "ADMIN").status_code == 403


def test_management_routes_reject_anonymous_requests(make_client):
    """Exercise every management route with valid input but no session cookie."""
    client = make_client()
    uid = "00000000-0000-0000-0000-000000000001"
    requests = [
        ("GET", "/users", None),
        ("GET", "/users/me", None),
        ("PATCH", "/users/me/password", {"current_password": "OldPass123", "new_password": "NewPass123"}),
        ("GET", f"/users/{uid}", None),
        ("POST", "/users", {"username": "test", "full_name": "Test", "password": "TestPass123", "role_id": uid}),
        ("PATCH", f"/users/{uid}", {"full_name": "Changed"}),
        ("PATCH", f"/users/{uid}/status", {"is_active": False}),
        ("GET", "/roles", None),
        ("GET", f"/roles/{uid}", None),
        ("POST", "/roles", {"name": "TEST"}),
        ("PATCH", f"/roles/{uid}", {"name": "TEST"}),
        ("DELETE", f"/roles/{uid}", None),
        ("GET", "/permissions", None),
        ("GET", f"/roles/{uid}/permissions", None),
        ("PUT", f"/roles/{uid}/permissions", {"permission_ids": []}),
    ]
    # A new management operation must also have an anonymous-access test.
    from re import sub
    documented = {
        (method.upper(), sub(r"\{[^}]+\}", uid, path[len(API):]))
        for path, operations in client.get("/openapi.json").json()["paths"].items()
        if path.startswith(("/api/v1/users", "/api/v1/roles", "/api/v1/permissions"))
        for method in operations if method in {"get", "post", "put", "patch", "delete"}
    }
    assert documented == {(method, path) for method, path, _ in requests}
    for method, path, body in requests:
        response = client.request(method, API + path, json=body)
        assert response.status_code == 401, (method, path, response.status_code)
