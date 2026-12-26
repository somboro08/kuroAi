from app.workers.workspace_cleaner import destructive_orphan_cleanup_enabled


def test_orphan_cleanup_is_dry_run_by_default(monkeypatch):
    monkeypatch.delenv("SANDBOX_ORPHAN_CLEANUP_ENABLED", raising=False)
    assert destructive_orphan_cleanup_enabled() is False


def test_orphan_cleanup_requires_explicit_true(monkeypatch):
    for value in ("", "false", "0", "yes", "TRUE "):
        monkeypatch.setenv("SANDBOX_ORPHAN_CLEANUP_ENABLED", value)
        assert destructive_orphan_cleanup_enabled() is (value == "TRUE ")


def test_orphan_cleanup_can_be_enabled_explicitly(monkeypatch):
    monkeypatch.setenv("SANDBOX_ORPHAN_CLEANUP_ENABLED", "true")
    assert destructive_orphan_cleanup_enabled() is True
