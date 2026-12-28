"""Kiểm tra API thay đổi trạng thái chỉ chấp nhận Origin được cấu hình."""
def test_origin_required(client):
    del client.headers["origin"]
    path = "/api/v1/auth/logout"
    assert client.post(path).status_code == 403
    assert client.post(path, headers={"Origin": "https://example.invalid"}).status_code == 403
    assert client.post(path, headers={"Origin": "http://testserver"}).status_code == 200
