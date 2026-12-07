"""Controller transaction tests use fake services and private temporary journals."""

import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest
import local_services_update as update


def test_selection_resolves_paths(tmp_path):
    selection = {
        "version": 1,
        "native": {"distribution": "artifact", "manifest": "hashes.json"},
        "media": {
            "root": "media",
            "helper": {"receipt": "accepted.json"},
            "sipi": {"policy": "policy.lua"},
        },
    }
    p = tmp_path / "selection.json"
    p.write_text(json.dumps(selection))
    loaded = update.read_selection(p)
    assert loaded["native"]["distribution"] == str(tmp_path / "artifact")
    assert loaded["media"]["sipi"]["policy"] == str(tmp_path / "policy.lua")
    selection["version"] = 2
    p.write_text(json.dumps(selection))
    with pytest.raises(ValueError):
        update.read_selection(p)


def test_private_journal_permissions_and_symlink(tmp_path):
    p = tmp_path / "state.json"
    update.private_write(p, {"phase": "prepared"})
    assert p.stat().st_mode & 0o777 == 0o600
    assert update.private_read(p) == {"phase": "prepared"}
    link = tmp_path / "link"
    link.symlink_to(p)
    with pytest.raises(ValueError):
        update.private_write(link, {})
    p.chmod(0o644)
    with pytest.raises(ValueError):
        update.private_read(p)


@pytest.fixture
def fake_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(update, "RUNTIME", tmp_path)
    monkeypatch.setattr(update, "PENDING", tmp_path / "pending.json")
    monkeypatch.setattr(update, "LAST", tmp_path / "last.json")
    events = []
    native = SimpleNamespace()
    media = SimpleNamespace()
    snapshot = {"signature": "source", "report": {"version": "target"}}
    msnapshot = {"changed": False, "report": {"version": "target"}}
    report = {"status": "planned", "native_update_needed": True}
    monkeypatch.setattr(update, "inspect", lambda *_: (snapshot, msnapshot, report))

    def prepare_native(n, transaction):
        events.append("prepare-native")
        state = {"candidate": str(transaction / "python"), "phase": "prepared"}
        update.private_write(transaction / "native-state.json", state)
        return state

    def prepare_media(m, transaction):
        events.append("prepare-media")
        state = {"state_path": str(transaction / "media-state.json")}
        update.private_write(transaction / "media-state.json", state)
        return state

    native.prepare_native = prepare_native
    media.prepare_media = prepare_media
    for obj, name, event in [
        (native, "arm_native_stop", "arm"),
        (native, "stop_native", "stop-native"),
        (native, "activate_native", "activate-native"),
        (native, "start_native", "start-native"),
        (native, "rollback_native", "rollback-native"),
        (media, "stop_media", "stop-media"),
        (media, "activate_media", "activate-media"),
        (media, "start_media", "start-media"),
        (media, "rollback_media", "rollback-media"),
    ]:
        setattr(obj, name, lambda state, e=event: events.append(e))
    native.resolve_native_authorization = lambda state: None
    native.native_matches = lambda *_: True
    monkeypatch.setitem(sys.modules, "local_services_native", native)
    monkeypatch.setitem(sys.modules, "local_services_media", media)
    return events, native, media, report, snapshot


def test_transaction_orders_media_drain_and_native_readiness(fake_runtime):
    events, _, _, _, _ = fake_runtime
    assert update.update(Path("environment"), {})["status"] == "updated"
    assert events == [
        "prepare-native",
        "prepare-media",
        "arm",
        "stop-media",
        "stop-native",
        "activate-native",
        "activate-media",
        "start-native",
        "start-media",
    ]
    assert not update.PENDING.exists()
    assert update.private_read(update.LAST)["native"]["signature"] == "source"


def test_noop_does_not_prepare_or_prompt(fake_runtime):
    events, _, _, report, _ = fake_runtime
    report["status"] = "unchanged"
    assert update.update(Path("environment"), {})["status"] == "unchanged"
    assert not events


def test_preparation_failure_leaves_runtime_untouched(fake_runtime):
    events, _, media, _, _ = fake_runtime

    def fail(*args):
        raise RuntimeError("preparation failed")

    media.prepare_media = fail
    with pytest.raises(RuntimeError):
        update.update(Path("environment"), {})
    assert events == ["prepare-native"]
    assert not update.PENDING.exists()


def test_failure_restores_native_before_media_and_prior_receipt(fake_runtime):
    events, _, media, _, _ = fake_runtime
    update.private_write(update.LAST, {"previous": True})

    def fail(*args):
        raise RuntimeError("startup failed")

    media.start_media = fail
    with pytest.raises(RuntimeError):
        update.update(Path("environment"), {})
    assert events[-3:] == ["stop-media", "rollback-native", "rollback-media"]
    assert not update.PENDING.exists()
    assert update.private_read(update.LAST) == {"previous": True}


def test_failed_recovery_retains_pending_and_no_media_restart(fake_runtime):
    events, native, media, _, _ = fake_runtime

    def fail(*args):
        raise RuntimeError("failed")

    media.start_media = fail
    native.rollback_native = fail
    with pytest.raises(RuntimeError):
        update.update(Path("environment"), {})
    assert update.PENDING.exists()
    assert "rollback-media" not in events
    assert not update.LAST.exists()


def test_native_nonconvergence_rolls_back(fake_runtime):
    events, native, _, _, _ = fake_runtime
    native.native_matches = lambda *_: False
    with pytest.raises(RuntimeError, match="converge"):
        update.update(Path("environment"), {})
    assert events[-2:] == ["rollback-native", "rollback-media"]
    assert not update.LAST.exists()


def test_recovery_bootstrap_uses_stable_candidate(tmp_path, monkeypatch):
    monkeypatch.setattr(update, "PENDING", tmp_path / "pending.json")
    python = tmp_path / "python/bin/python"
    python.parent.mkdir(parents=True)
    python.touch()
    update.private_write(update.PENDING, {"recovery_python": str(python)})
    calls = []
    monkeypatch.setattr(os, "execv", lambda *args: calls.append(args))
    update.bootstrap_recovery()
    assert calls[0][0] == str(python)


def test_cancelled_initial_authorization_never_drains(fake_runtime):
    events, native, _, _, _ = fake_runtime

    class Cancelled(RuntimeError):
        no_runtime_changes = True

    def cancel(*args):
        raise Cancelled("cancelled")

    native.arm_native_stop = cancel
    with pytest.raises(Cancelled):
        update.update(Path("environment"), {})
    assert events == ["prepare-native", "prepare-media"]
    assert not update.PENDING.exists()
    assert not update.LAST.exists()


def test_lifecycle_mutations_refuse_pending_update(tmp_path, monkeypatch):
    import development_services as services
    from types import SimpleNamespace

    runtime = tmp_path / "Library/Application Support/OLDAP/local-jena"
    runtime.mkdir(parents=True)
    (runtime / "services-update-pending.json").write_text("{}")
    monkeypatch.setattr(services.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(services, "jena_runtime", lambda _: {})
    for action in ("start", "stop", "restart"):
        with pytest.raises(RuntimeError, match="services-rollback"):
            services.control_jena(
                SimpleNamespace(action=action, environment=tmp_path / "env")
            )


def test_unresolved_authorization_blocks_automatic_and_explicit_recovery_before_media(fake_runtime):
    events, native, _, _, _ = fake_runtime
    def unresolved(state):
        raise RuntimeError("authorization unresolved")
    native.arm_native_stop = unresolved
    native.resolve_native_authorization = unresolved
    with pytest.raises(RuntimeError):
        update.update(Path("environment"), {})
    assert events == ["prepare-native", "prepare-media"]
    assert update.PENDING.exists()
    with pytest.raises(RuntimeError, match="authorization unresolved"):
        update.recover(update.private_read(update.PENDING))
    assert events == ["prepare-native", "prepare-media"]
