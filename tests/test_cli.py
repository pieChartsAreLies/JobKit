from typer.testing import CliRunner
from src.cli.commands import app

runner = CliRunner()

def test_help():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "jobkit" in result.stdout.lower() or "Usage" in result.stdout

def test_status_no_setup(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBKIT_DATA_DIR", str(tmp_path / "empty"))
    result = runner.invoke(app, ["status"])
    assert "not set up" in result.stdout.lower() or "setup" in result.stdout.lower()

def test_run_requires_setup(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBKIT_DATA_DIR", str(tmp_path / "empty"))
    result = runner.invoke(app, ["run"])
    assert result.exit_code != 0 or "setup" in result.stdout.lower()
