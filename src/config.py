from pathlib import Path
import json
import os

DEFAULT_DATA_DIR = Path("/data") if Path("/data").exists() else Path.home() / "jobkit-data"

class Config:
    def __init__(self, data_dir: Path | None = None):
        self.data_dir = data_dir or DEFAULT_DATA_DIR
        self.profile_dir = self.data_dir / "profile"
        self.db_dir = self.data_dir / "db"
        self.output_dir = self.data_dir / "output"
        self.companies_dir = self.output_dir / "companies"
        self.resumes_dir = self.output_dir / "resumes"
        self.cover_letters_dir = self.output_dir / "cover_letters"

    def ensure_dirs(self):
        for d in [self.profile_dir, self.db_dir, self.companies_dir,
                  self.resumes_dir, self.cover_letters_dir]:
            d.mkdir(parents=True, exist_ok=True)

    @property
    def config_path(self) -> Path:
        return self.profile_dir / "config.json"

    def load_config(self) -> dict:
        if self.config_path.exists():
            return json.loads(self.config_path.read_text())
        return {}

    def save_config(self, data: dict):
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(json.dumps(data, indent=2))

    def get_api_key(self) -> str:
        """Return API key from JOBKIT_API_KEY env var, falling back to config.json."""
        env_key = os.environ.get("JOBKIT_API_KEY")
        if env_key:
            return env_key
        return self.load_config().get("api_key", "")

    @property
    def is_setup_complete(self) -> bool:
        return (self.profile_dir / "cv.md").exists() and self.config_path.exists()
