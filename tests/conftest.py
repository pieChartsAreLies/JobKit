import pytest
from pathlib import Path
from src.config import Config

@pytest.fixture
def tmp_data_dir(tmp_path):
    return tmp_path / "jobkit-data"

@pytest.fixture
def config(tmp_data_dir):
    cfg = Config(data_dir=tmp_data_dir)
    cfg.ensure_dirs()
    return cfg
