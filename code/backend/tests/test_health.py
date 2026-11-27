from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def read(relative_path):
    return (ROOT / relative_path).read_text(encoding="utf-8")


def test_main_owns_health_route():
    main = read("code/backend/app/main.py")
    assert '@app.get("/health")' in main


def test_api_v1_router_has_no_health():
    api_init = read("code/backend/app/api/v1/__init__.py")
    assert "health" not in api_init


def test_no_api_health_module():
    assert not (ROOT / "code/backend/app/api/health.py").exists()


def test_sole_health_route_is_main():
    app_dir = ROOT / "code/backend/app"
    matches = []
    for path in sorted(app_dir.rglob("*.py")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if '"/health"' in line and any(
                token in line for token in (".get(", ".post(", ".put(", ".patch(", ".delete(", ".api_route(")
            ):
                matches.append((path.relative_to(ROOT).as_posix(), line.strip()))
    assert matches == [("code/backend/app/main.py", '@app.get("/health")')]
