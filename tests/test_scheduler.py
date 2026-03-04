def test_scheduler_imports():
    from src.cli.scheduler import run_scan, start_scheduler
    assert callable(run_scan)
    assert callable(start_scheduler)
