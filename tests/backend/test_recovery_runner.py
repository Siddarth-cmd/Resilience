import fcntl
import json
import subprocess as sp

import pytest

from infra.recovery import runner


def test_scope_allowlist_rejects_baseline():
    runner.assert_cd_job("resilience-cd-backend")
    runner.assert_cd_job("resilience-cd-history")
    runner.assert_cd_job("resilience-cd-frontend")
    with pytest.raises(runner.RecoveryError, match="Refused non-CD target job"):
        runner.assert_cd_job("resilience-backend")


def test_recovery_lock_prevents_overlap(monkeypatch, tmp_path):
    lock_file = tmp_path / "recovery.lock"
    monkeypatch.setattr(runner, "RECOVERY_LOCK_FILE", lock_file)
    fh = runner.acquire_recovery_lock()
    try:
        with pytest.raises(runner.RecoveryError, match="recovery.lock is held"):
            runner.acquire_recovery_lock()
    finally:
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        fh.close()


def test_active_deployment_blocks_recovery(monkeypatch, tmp_path):
    st_file = tmp_path / "state.json"
    dep_lock = tmp_path / "deploy.lock"
    st_file.write_text(json.dumps({"current_status": "DEPLOYMENT_IN_PROGRESS"}))
    monkeypatch.setattr(runner, "RELEASE_STATE_FILE", st_file)
    monkeypatch.setattr(runner, "DEPLOY_LOCK_FILE", dep_lock)
    with pytest.raises(runner.RecoveryError, match="DEPLOYMENT_IN_PROGRESS"):
        runner.ensure_no_active_deployment()


def test_find_container_retries_and_validates_network(monkeypatch):
    calls = {"ps": 0}

    def fake_podman(*args):
        if args[0] == "ps":
            calls["ps"] += 1
            if calls["ps"] < 2:
                return ""
            return "backend-a7e46115-1111-2222-3333-444455556666\n"
        if args[0] == "inspect":
            return "resilience-phase9-net\n"
        raise AssertionError(args)

    monkeypatch.setattr(runner, "podman_cmd", fake_podman)
    name = runner.find_container("resilience-cd-backend", "a7e46115-1111-2222-3333-444455556666", retries=3, delay_s=0.01)
    assert name == "backend-a7e46115-1111-2222-3333-444455556666"
    assert calls["ps"] == 2

    def fake_missing(*args):
        return ""

    monkeypatch.setattr(runner, "podman_cmd", fake_missing)
    with pytest.raises(runner.RecoveryError, match="Container not found for resilience-cd-backend alloc a7e46115"):
        runner.find_container("resilience-cd-backend", "a7e46115-1111-2222-3333-444455556666", retries=2, delay_s=0.01)


def test_preflight_backend_requires_two_replicas(monkeypatch, tmp_path):
    monkeypatch.setattr(runner, "RELEASE_STATE_FILE", tmp_path / "missing.json")
    monkeypatch.setattr(runner, "DEPLOY_LOCK_FILE", tmp_path / "deploy.lock")
    monkeypatch.setattr(runner, "http_get", lambda url, timeout=3.0: (200, '{"status":"ready"}'))
    monkeypatch.setattr(runner, "cd_allocs", lambda job: [{"ID": "aaaaaaaa-0000"}])
    with pytest.raises(runner.RecoveryError, match="Expected >=2 running resilience-cd-backend allocations, got 1"):
        runner.preflight_backend(2)


def test_interruption_recovery_unpauses_and_checks_readiness(monkeypatch):
    unpaused = []

    def fake_podman(*args):
        if args[:3] == ("ps", "--filter", "status=paused"):
            return "backend-11111111-test\n"
        if args[0] == "unpause":
            unpaused.append(args[1])
            return ""
        raise sp.CalledProcessError(1, args)

    monkeypatch.setattr(runner, "podman_cmd", fake_podman)
    monkeypatch.setattr(runner, "http_get", lambda url, timeout=2.0: (200, '{"status":"ready"}'))
    monkeypatch.setattr(runner, "cd_allocs", lambda job: [{"ID": "1"}, {"ID": "2"}])

    res = runner.bounded_interruption_recovery({"experiment_id": "exp1-backend-task-failure"})
    assert res["status"] == "interrupted"
    assert res["recovered_after_interrupt"] is True
    assert unpaused == ["backend-11111111-test"]
