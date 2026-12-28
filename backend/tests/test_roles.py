"""Kiểm tra vòng đời vai trò và các ràng buộc bảo vệ vai trò mặc định."""
def test_role_lifecycle(client, admin):
    roles = "/api/v1/roles"
    created = client.post(roles, json={"name": "Staff"})
    assert created.status_code == 201
    path = roles + "/" + created.json()["data"]["id"]
    assert client.get(path).status_code == 200
    assert client.patch(path, json={"name": "Dispatch"}).status_code == 200
    permission = client.get("/api/v1/permissions").json()["data"][0]
    body = {"permission_ids": [permission["id"]]}
    assert client.put(path + "/permissions", json=body).status_code == 200
    assert client.get(path + "/permissions").json()["data"] == [permission]
    assert client.delete(path).status_code == 200
    assert client.get(path).status_code == 404


def test_default_roles_and_essential_permissions(client, admin):
    for role in client.get("/api/v1/roles").json()["data"]:
        path = "/api/v1/roles/" + role["id"]
        assert client.delete(path).status_code == 409
        assert client.patch(path, json={"name": "Other"}).status_code == 409
        assert client.patch(path, json={"description": "Edited"}).status_code == 200
        if role["name"] == "ADMIN":
            assert client.put(path + "/permissions", json={"permission_ids": []}).status_code == 409
            assert len(client.get(path + "/permissions").json()["data"]) == 6
