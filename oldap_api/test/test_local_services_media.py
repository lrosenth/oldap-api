"""Media updates retain exact old image identities and recover partial file writes."""

import base64
import copy
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

import local_services_media as media


@pytest.fixture
def transaction(tmp_path):
    root = tmp_path / "media"
    root.mkdir()
    (root / "docker-compose.yml").write_text("services: {}\n")
    (root / ".env").write_text("# private interpolation\nTOKEN=secret\n")
    (root / "mediahelper-access.env").write_text("TOKEN=secret\n")
    (root / "mediaserver.env").write_text("TOKEN=secret\n")
    destination = tmp_path / "transaction"
    destination.mkdir()
    containers = {
        "mediaserver": {
            "id": "old-helper-container",
            "image": "sha256:old-helper",
            "running": True,
        },
        "ingest-worker": {
            "id": "old-worker-container",
            "image": "sha256:old-worker",
            "running": True,
        },
        "mobile-media-worker": {
            "id": "stopped-mobile",
            "image": "sha256:old-mobile",
            "running": False,
        },
        "caddy": {"id": "unchanged-caddy", "image": "sha256:caddy", "running": True},
    }
    snapshot = {
        "root": str(root),
        "changed": True,
        "active": ["mediaserver", "ingest-worker"],
        "desired": {
            "mediaserver": "sha256:new",
            "imageserver": "lrosenth/sipi-2@sha256:" + "a" * 64,
        },
        "containers": containers,
        "inputs": media._inputs(root),
        "runtime_hash": "runtime",
        "selection": {
            "helper": {"image": "sha256:new", "version": "0.2.17"},
            "sipi": {"version": "1.0.3"},
        },
    }
    state = {
        "version": 1,
        "state_path": str(destination / "media-state.json"),
        "phase": "prepared",
        "snapshot": snapshot,
        "sipi_id": "sha256:sipi",
        "candidate_policy": base64.b64encode(b"policy").decode(),
        "backups": {
            str(root / name): media._backup(root / name)
            for name in (".env", media.OVERRIDE, media.POLICY)
        },
        "installed_hashes": {},
        "log": str(destination / "media-command.log"),
    }
    media._save(state)
    return state


def running(state, replaced=False):
    return {
        name: {
            "Id": (
                ("new-" + old["id"])
                if replaced and name in state["snapshot"]["active"]
                else old["id"]
            ),
            "Image": old["image"],
            "State": {"Running": old["running"]},
        }
        for name, old in state["snapshot"]["containers"].items()
    }


def test_helper_source_drift_fails_before_image_inspection(tmp_path, monkeypatch):
    source = tmp_path / "app.py"
    source.write_text("changed")
    receipt = tmp_path / "accepted.json"
    receipt.write_text(
        json.dumps(
            {
                "version": "0.2.17",
                "images": {"arm64": {"id": "sha256:expected"}},
                "inputs": {"app.py": media._hash(b"original")},
            }
        )
    )
    image = Mock()
    monkeypatch.setattr(media, "_image", image)
    with pytest.raises(media.MediaUpdateError, match="source differs"):
        media._verify_helper(
            tmp_path,
            {
                "receipt": str(receipt),
                "receipt_sha256": media._file_hash(receipt),
                "version": "0.2.17",
                "image": "sha256:expected",
            },
        )
    image.assert_not_called()


def test_prepare_rejects_stale_plan_before_pull(tmp_path, monkeypatch):
    monkeypatch.setattr(media, "inspect_media", lambda *_: {"signature": "changed"})
    docker = Mock()
    monkeypatch.setattr(media, "_docker", docker)
    with pytest.raises(media.MediaUpdateError, match="since planning"):
        media.prepare_media(
            {"root": str(tmp_path), "selection": {}, "signature": "old"},
            tmp_path / "tx",
        )
    docker.assert_not_called()


def test_environment_drift_diagnostic_does_not_disclose_secret(tmp_path):
    config = {"services": {"mediaserver": {"environment": {"PASSWORD": "new-secret"}}}}
    containers = {"mediaserver": {"Config": {"Env": ["PASSWORD=old-secret"]}}}
    with pytest.raises(media.MediaUpdateError) as error:
        media._assert_runtime(tmp_path, config, containers)
    assert "secret" not in str(error.value)


def test_implicit_override_is_explicitly_tracked(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("")
    (tmp_path / "docker-compose.yml").write_text("services: {}")
    override = tmp_path / "docker-compose.override.yml"
    override.write_text("services: {}")
    assert override in media._compose_files(tmp_path)
    assert str(override) in media._inputs(tmp_path)
    docker = Mock(return_value="{}")
    monkeypatch.setattr(media, "_docker", docker)
    media._compose(tmp_path, ["config"])
    args = docker.call_args.args[0]
    assert args.count("-f") == 2


def test_only_intended_semantic_changes_are_allowed():
    before = {
        "services": {
            "imageserver": {
                "image": "old",
                "environment": {"SIPI_PREFLIGHT_SCRIPT": "old.lua"},
                "volumes": [],
            },
            "mediaserver": {"image": "old", "environment": {"TOKEN": "secret"}},
        }
    }
    after = copy.deepcopy(before)
    after["services"]["imageserver"].update(
        image="new",
        environment={"SIPI_PREFLIGHT_SCRIPT": "/etc/sipi/local-services-policy.lua"},
        volumes=[{"target": "/etc/sipi/local-services-policy.lua", "read_only": True}],
    )
    media._check_config_change(before, after, {"imageserver": "new"})
    after["services"]["mediaserver"]["environment"]["TOKEN"] = "different"
    with pytest.raises(media.MediaUpdateError, match="outside images"):
        media._check_config_change(before, after, {"imageserver": "new"})


@pytest.mark.parametrize("written", [0, 1, 2, 3])
def test_partial_activation_can_drain_and_restore_each_file(
    transaction, monkeypatch, written
):
    state = transaction
    root = Path(state["snapshot"]["root"])
    paths = [root / media.POLICY, root / media.OVERRIDE, root / ".env"]
    payloads = [b"new policy", b"{}", b"TOKEN=secret\nCOMPOSE_FILE=new\n"]
    state["installed_hashes"] = {
        str(path): media._hash(data) for path, data in zip(paths, payloads)
    }
    state["phase"] = "activating"
    media._save(state)
    for path, data in list(zip(paths, payloads))[:written]:
        path.write_bytes(data)
    monkeypatch.setattr(media, "_config", lambda *_: {})
    monkeypatch.setattr(media, "_containers", lambda *_: running(state))
    docker = Mock(return_value="")
    monkeypatch.setattr(media, "_docker", docker)
    monkeypatch.setattr(media, "_verify_running", lambda *_: {})
    media.stop_media(state)
    stops = [call.args[0] for call in docker.call_args_list]
    assert stops == [
        ["stop", "--timeout", "-1", "old-worker-container"],
        ["stop", "--timeout", "-1", "old-helper-container"],
    ]
    media.rollback_media(state)
    assert (root / ".env").read_text() == "# private interpolation\nTOKEN=secret\n"
    assert not (root / media.POLICY).exists()
    assert not (root / media.OVERRIDE).exists()
    assert media._load(state)["phase"] == "rolled-back"


def test_rollback_uses_each_original_image_and_never_starts_absent_workers(
    transaction, monkeypatch
):
    state = transaction
    monkeypatch.setattr(media, "_config", lambda *_: {})
    monkeypatch.setattr(media, "_containers", lambda *_: running(state, replaced=True))
    compose = Mock(return_value="")
    monkeypatch.setattr(media, "_compose", compose)
    monkeypatch.setattr(media, "_verify_running", lambda *_: {})
    media.rollback_media(state)
    payload = json.loads(
        (Path(state["state_path"]).parent / "media-rollback-images.json").read_text()
    )
    assert payload["services"] == {
        "mediaserver": {"image": "sha256:old-helper"},
        "ingest-worker": {"image": "sha256:old-worker"},
    }
    command = compose.call_args.args[1]
    assert command[-2:] == ["mediaserver", "ingest-worker"]
    assert "mobile-media-worker" not in command


def test_rollback_refuses_concurrent_edit(transaction, monkeypatch):
    root = Path(transaction["snapshot"]["root"])
    (root / ".env").write_text("USER_EDIT=keep")
    compose = Mock()
    monkeypatch.setattr(media, "_compose", compose)
    with pytest.raises(media.MediaUpdateError, match="concurrent"):
        media.rollback_media(transaction)
    assert (root / ".env").read_text() == "USER_EDIT=keep"
    compose.assert_not_called()


def test_native_only_update_still_drains_and_restarts_exact_old_ids(
    transaction, monkeypatch
):
    monkeypatch.setattr(media, "_verify_candidate", lambda *_: None)
    transaction["snapshot"]["changed"] = False
    media._save(transaction)
    monkeypatch.setattr(media, "_config", lambda *_: {})
    monkeypatch.setattr(media, "_containers", lambda *_: running(transaction))
    monkeypatch.setattr(media, "_runtime_hash", lambda *_: "runtime")
    monkeypatch.setattr(media, "_verify_running", lambda *_: {})
    docker = Mock(return_value="")
    monkeypatch.setattr(media, "_docker", docker)
    media.stop_media(transaction)
    media.activate_media(transaction)
    result = media.start_media(transaction)
    assert result["changed"] is False
    assert docker.call_args.args[0] == [
        "start",
        "old-helper-container",
        "old-worker-container",
    ]
    assert not (Path(transaction["snapshot"]["root"]) / media.OVERRIDE).exists()


def test_initial_drain_refuses_changed_running_set(transaction, monkeypatch):
    current = running(transaction)
    current["mediaserver"]["State"]["Running"] = False
    monkeypatch.setattr(media, "_config", lambda *_: {})
    monkeypatch.setattr(media, "_containers", lambda *_: current)
    monkeypatch.setattr(media, "_runtime_hash", lambda *_: "runtime")
    docker = Mock()
    monkeypatch.setattr(media, "_docker", docker)
    with pytest.raises(media.MediaUpdateError, match="running set"):
        media.stop_media(transaction)
    docker.assert_not_called()


def test_peer_identity_change_is_rejected(transaction, monkeypatch):
    current = running(transaction)
    current["caddy"]["Id"] = "external-replacement"
    monkeypatch.setattr(media, "_config", lambda *_: {})
    monkeypatch.setattr(media, "_containers", lambda *_: current)
    with pytest.raises(media.MediaUpdateError, match="unrelated/stopped"):
        media._verify_running(
            transaction,
            {n: v["image"] for n, v in transaction["snapshot"]["containers"].items()},
        )


def test_runtime_fingerprint_ignores_mount_order_but_detects_mount_changes():
    current = {
        "mediaserver": {
            "Id": "container",
            "Image": "image",
            "Config": {},
            "HostConfig": {},
            "Mounts": [
                {"Destination": "/data/a", "Source": "/source/a", "RW": True},
                {"Destination": "/data/b", "Source": "/source/b", "RW": False},
            ],
        }
    }
    reordered = copy.deepcopy(current)
    reordered["mediaserver"]["Mounts"].reverse()
    assert media._runtime_hash(current) == media._runtime_hash(reordered)
    reordered["mediaserver"]["Mounts"][0]["RW"] = True
    assert media._runtime_hash(current) != media._runtime_hash(reordered)


def test_docker_desktop_file_bind_vm_alias_preserves_mount_identity(
    tmp_path, monkeypatch
):
    """Compose file binds use /host_mnt; directory binds may keep host spelling."""
    monkeypatch.setattr(media.sys, "platform", "darwin")
    policy = tmp_path / "policy.lua"
    policy.write_text("-- policy")
    config = {
        "services": {
            "imageserver": {
                "environment": {},
                "volumes": [
                    {
                        "type": "bind",
                        "source": str(policy),
                        "target": "/etc/sipi/policy.lua",
                        "read_only": True,
                    }
                ],
            }
        }
    }
    container = {
        "Config": {"Env": []},
        "Mounts": [
            {
                "Type": "bind",
                "Source": "/host_mnt" + str(policy.resolve()),
                "Destination": "/etc/sipi/policy.lua",
                "RW": False,
            }
        ],
        "HostConfig": {"ReadonlyRootfs": False, "RestartPolicy": {"Name": "no"}},
    }
    media._assert_runtime(tmp_path, config, {"imageserver": container})
    # Canonical spelling must not hide a changed path or a writable policy.
    container["Mounts"][0]["RW"] = True
    with pytest.raises(media.MediaUpdateError, match="/etc/sipi/policy.lua"):
        media._assert_runtime(tmp_path, config, {"imageserver": container})
    container["Mounts"][0]["RW"] = False
    container["Mounts"][0]["Source"] += ".other"
    with pytest.raises(media.MediaUpdateError, match="mount drift"):
        media._assert_runtime(tmp_path, config, {"imageserver": container})


def test_linux_host_mnt_is_not_a_docker_desktop_alias(tmp_path, monkeypatch):
    monkeypatch.setattr(media.sys, "platform", "linux")
    path = "/host_mnt" + str(tmp_path)
    assert media._bind_source(path) == str(Path(path).resolve())
    assert media._bind_source(path) != str(tmp_path.resolve())
