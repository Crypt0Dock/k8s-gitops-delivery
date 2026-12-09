from fastapi.testclient import TestClient

WEB_01 = {"hostname": "web-01", "ip": "10.0.10.11", "environment": "prod", "role": "nginx"}


def test_create_and_get_host(client: TestClient) -> None:
    created = client.post("/hosts", json=WEB_01)
    assert created.status_code == 201
    assert created.json() == WEB_01

    fetched = client.get("/hosts/web-01")
    assert fetched.status_code == 200
    assert fetched.json() == WEB_01


def test_duplicate_hostname_is_rejected(client: TestClient) -> None:
    client.post("/hosts", json=WEB_01)
    assert client.post("/hosts", json=WEB_01).status_code == 409


def test_list_filters_by_environment(client: TestClient) -> None:
    client.post("/hosts", json=WEB_01)
    client.post("/hosts", json={"hostname": "db-01", "ip": "10.0.20.5", "environment": "dev"})

    assert [h["hostname"] for h in client.get("/hosts").json()] == ["db-01", "web-01"]
    dev = client.get("/hosts", params={"environment": "dev"}).json()
    assert [h["hostname"] for h in dev] == ["db-01"]


def test_update_host(client: TestClient) -> None:
    client.post("/hosts", json=WEB_01)
    resp = client.put("/hosts/web-01", json={"ip": "10.0.10.12", "environment": "staging"})
    assert resp.status_code == 200
    assert resp.json() == {
        "hostname": "web-01",
        "ip": "10.0.10.12",
        "environment": "staging",
        "role": None,
    }


def test_delete_host(client: TestClient) -> None:
    client.post("/hosts", json=WEB_01)
    assert client.delete("/hosts/web-01").status_code == 204
    assert client.get("/hosts/web-01").status_code == 404


def test_unknown_host_returns_404(client: TestClient) -> None:
    assert client.get("/hosts/nope").status_code == 404
    update = {"ip": "10.0.0.1", "environment": "dev"}
    assert client.put("/hosts/nope", json=update).status_code == 404
    assert client.delete("/hosts/nope").status_code == 404


def test_validation_rejects_bad_input(client: TestClient) -> None:
    bad_ip = {**WEB_01, "ip": "999.1.1.1"}
    bad_name = {**WEB_01, "hostname": "Web_01"}
    bad_env = {**WEB_01, "environment": "qa"}
    for payload in (bad_ip, bad_name, bad_env):
        assert client.post("/hosts", json=payload).status_code == 422


def test_ipv6_is_accepted(client: TestClient) -> None:
    resp = client.post("/hosts", json={**WEB_01, "ip": "2001:db8::10"})
    assert resp.status_code == 201
    assert resp.json()["ip"] == "2001:db8::10"
