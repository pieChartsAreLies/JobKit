import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from src.profile.models import JobResult, ScoredJob

class JobDB:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path), timeout=15)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self._init_tables()

    def _init_tables(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS seen_jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                canonical_id TEXT UNIQUE NOT NULL,
                job_url TEXT NOT NULL,
                job_id TEXT,
                title TEXT NOT NULL,
                company TEXT NOT NULL,
                score INTEGER,
                archetype TEXT,
                recommendation TEXT,
                summary TEXT,
                source TEXT,
                status TEXT DEFAULT 'new',
                salary_range TEXT,
                reports_to TEXT,
                team_size TEXT,
                tech_stack TEXT,
                output_path TEXT,
                date_seen TEXT NOT NULL,
                date_scored TEXT
            );
            CREATE TABLE IF NOT EXISTS run_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_date TEXT NOT NULL,
                jobs_found INTEGER,
                jobs_new INTEGER,
                jobs_scored INTEGER
            );
            CREATE TABLE IF NOT EXISTS llm_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                payload TEXT NOT NULL,
                task_type TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                created_at TEXT NOT NULL,
                completed_at TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_canonical_id ON seen_jobs(canonical_id);
            CREATE INDEX IF NOT EXISTS idx_score ON seen_jobs(score);
        """)
        self.conn.commit()

    def is_seen(self, canonical_id: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM seen_jobs WHERE canonical_id = ?", (canonical_id,)
        ).fetchone()
        return row is not None

    def filter_new(self, jobs: list[JobResult]) -> list[JobResult]:
        if not jobs:
            return []
        ids = [j.canonical_id for j in jobs]
        placeholders = ",".join("?" * len(ids))
        rows = self.conn.execute(
            f"SELECT canonical_id FROM seen_jobs WHERE canonical_id IN ({placeholders})", ids
        ).fetchall()
        existing = {r["canonical_id"] for r in rows}
        return [j for j in jobs if j.canonical_id not in existing]

    def insert_job(self, job: JobResult, scored: ScoredJob, output_path: str | None = None):
        now = datetime.now(timezone.utc).isoformat()
        self.conn.execute("""
            INSERT OR IGNORE INTO seen_jobs
                (canonical_id, job_url, job_id, title, company, score, archetype,
                 recommendation, summary, source, status, salary_range, reports_to,
                 team_size, tech_stack, output_path, date_seen, date_scored)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (job.canonical_id, job.job_url, job.job_id, job.title, job.company,
              scored.score, scored.archetype, scored.recommendation, scored.summary,
              job.site, "active" if scored.score >= 7 else "skipped",
              scored.salary_range, scored.reports_to, scored.team_size,
              scored.tech_stack, output_path, now, now))
        self.conn.commit()

    def log_run(self, jobs_found: int, jobs_new: int, jobs_scored: int):
        now = datetime.now(timezone.utc).isoformat()
        self.conn.execute(
            "INSERT INTO run_history (run_date, jobs_found, jobs_new, jobs_scored) VALUES (?, ?, ?, ?)",
            (now, jobs_found, jobs_new, jobs_scored))
        self.conn.commit()

    def last_run(self) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM run_history ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None

    def score_distribution(self) -> dict[int, int]:
        rows = self.conn.execute(
            "SELECT score, COUNT(*) as cnt FROM seen_jobs WHERE score IS NOT NULL GROUP BY score"
        ).fetchall()
        return {r["score"]: r["cnt"] for r in rows}

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False

    def close(self):
        self.conn.close()
