from pathlib import Path
from runpy import run_path

from sqlalchemy import text

from zuban_ai import database, db_init
from zuban_ai.config import get_settings
from zuban_ai.database import reset_database_caches

REPO_ROOT = Path(__file__).parents[1]


def test_db_session_does_not_create_schema_during_request(tmp_path, monkeypatch):
    database_file = tmp_path / "request-session.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{database_file.as_posix()}")
    get_settings.cache_clear()
    reset_database_caches()

    def unexpected_schema_creation():
        raise AssertionError("schema creation must not run during request handling")

    monkeypatch.setattr(database, "create_tables", unexpected_schema_creation)
    engine, _ = database.get_session_factory()
    session_generator = database.get_db_session()
    session = next(session_generator)
    try:
        assert session.execute(text("SELECT 1")).scalar_one() == 1
    finally:
        session_generator.close()
        engine.dispose()
        get_settings.cache_clear()
        reset_database_caches()


def test_db_init_command_uses_explicit_schema_bootstrap(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(db_init, "create_tables", lambda: calls.append("create"))

    db_init.main()

    assert calls == ["create"]
    assert capsys.readouterr().out == "Database schema bootstrap completed.\n"

    # Exercise the module entrypoint without opening a real database.
    monkeypatch.setattr(database, "create_tables", lambda: calls.append("entrypoint"))
    run_path(str(REPO_ROOT / "src/zuban_ai/db_init.py"), run_name="__main__")
    assert calls == ["create", "entrypoint"]


def test_dockerfile_is_cloud_run_hardened():
    dockerfile = (REPO_ROOT / "Dockerfile").read_text()

    assert "USER 10001:10001" in dockerfile
    assert "${PORT:-8080}" in dockerfile
    assert "COPY --chown=zuban:zuban data/registry ./data/registry" in dockerfile
    assert (REPO_ROOT / "data/registry/models.json").is_file()
    assert "WHATSAPP_APP_SECRET" not in dockerfile


def test_dockerignore_excludes_environment_and_runtime_artifacts():
    dockerignore = (REPO_ROOT / ".dockerignore").read_text()

    for excluded in (".env", "__pycache__/", "*.db", "reports/", "tests/"):
        assert excluded in dockerignore


def test_github_deployment_uses_oidc_and_no_service_account_key():
    workflow = (REPO_ROOT / ".github/workflows/deploy-gcp.yml").read_text()

    assert "id-token: write" in workflow
    assert "workload_identity_provider" in workflow
    assert "service_account:" in workflow
    assert "service_account_key" not in workflow
    assert "-----BEGIN PRIVATE KEY-----" not in workflow


def test_deployment_templates_use_placeholders_and_secret_references():
    service_yaml = (REPO_ROOT / "deploy/gcp/service.yaml").read_text()
    secret_script = (REPO_ROOT / "deploy/gcp/setup_secrets.sh").read_text()

    assert "${SERVICE_NAME}" in service_yaml
    assert "${RUNTIME_SERVICE_ACCOUNT}" in service_yaml
    assert "name: DATABASE_URL" in service_yaml
    assert "gcloud secrets versions add" not in secret_script
    assert "DATABASE_URL" in secret_script


def test_deployment_smoke_script_checks_live_and_ready_endpoints():
    smoke_script = (REPO_ROOT / "deploy/gcp/smoke_test.sh").read_text()

    assert "/health/live" in smoke_script
    assert "/health/ready" in smoke_script
    assert "model_registry" in smoke_script
