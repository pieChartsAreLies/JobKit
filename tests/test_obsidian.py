from pathlib import Path
from src.output.obsidian import setup_obsidian_vault


def test_setup_creates_vault(tmp_path):
    vault = tmp_path / "vault"
    output = tmp_path / "output"
    (output / "companies").mkdir(parents=True)
    (output / "resumes").mkdir(parents=True)
    (output / "cover_letters").mkdir(parents=True)

    setup_obsidian_vault(vault, output)
    assert vault.exists()


def test_setup_creates_symlinks(tmp_path):
    vault = tmp_path / "vault"
    output = tmp_path / "output"
    (output / "companies").mkdir(parents=True)
    (output / "resumes").mkdir(parents=True)
    (output / "cover_letters").mkdir(parents=True)

    setup_obsidian_vault(vault, output)
    assert (vault / "Companies").exists()
    assert (vault / "Resumes").exists()
    assert (vault / "Cover Letters").exists()


def test_setup_idempotent(tmp_path):
    vault = tmp_path / "vault"
    output = tmp_path / "output"
    (output / "companies").mkdir(parents=True)
    (output / "resumes").mkdir(parents=True)
    (output / "cover_letters").mkdir(parents=True)

    setup_obsidian_vault(vault, output)
    setup_obsidian_vault(vault, output)  # Should not fail
    assert vault.exists()
