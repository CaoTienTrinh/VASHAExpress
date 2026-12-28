from ..test_api import create_user


def test_user_pages(admin):
    for name in ("page_alice", "page_bob", "page_carol"):
        assert create_user(admin, name).status_code == 201

    def fetch(page):
        response = admin.get("/api/v1/users", params={"search": "page_", "page": page, "page_size": 2})
        assert response.status_code == 200
        result = response.json()
        assert result["success"] and result["message"]
        assert result["data"]["pagination"] == {
            "page": page, "page_size": 2, "total_items": 3, "total_pages": 2,
        }
        assert "password_hash" not in response.text
        return result["data"]["items"]

    first, second = fetch(1), fetch(2)
    assert len(first) == 2 and len(second) == 1
    assert len({item["id"] for item in first + second}) == 3
    assert fetch(3) == []


def test_invalid_and_empty_pages(admin):
    for query in ("page=0", "page_size=0", "page_size=101"):
        response = admin.get("/api/v1/users?" + query)
        assert response.status_code == 422
        assert response.json()["success"] is False
    data = admin.get("/api/v1/users?search=unknown-id-empty").json()["data"]
    assert data["items"] == []
    assert data["pagination"] == {"page": 1, "page_size": 20, "total_items": 0, "total_pages": 0}
