from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient


def test_local_vite_preflight_and_server_errors_include_cors_headers() -> None:
    api = FastAPI()

    @api.get("/failure")
    async def failure():
        raise RuntimeError("test failure")

    app = CORSMiddleware(
        api,
        allow_origins=["http://localhost:5173"],
        allow_origin_regex=r"^https?://(?:localhost|127\.0\.0\.1)(?::\d+)?$",
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    client = TestClient(app, raise_server_exceptions=False)
    origin = "http://localhost:5174"

    preflight = client.options(
        "/api/auth/login",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    error_response = client.get("/failure", headers={"Origin": origin})

    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == origin
    assert error_response.status_code == 500
    assert error_response.headers["access-control-allow-origin"] == origin
