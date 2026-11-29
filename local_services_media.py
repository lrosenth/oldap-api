"""Image-only updates for the installed local Docker media project.

The native coordinator owns the development-control lock and orders worker drain
before native shutdown. State and command diagnostics are private transaction
files; reports never contain expanded Compose environments or credentials.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Any

MANAGED = (
    "mediaserver",
    "ingest-worker",
    "export-worker",
    "mobile-media-worker",
    "imageserver",
)
STOP_ORDER = (
    "mobile-media-worker",
    "ingest-worker",
    "export-worker",
    "mediaserver",
    "imageserver",
)
OVERRIDE = ".local-services-images.json"
POLICY = ".local-services-policy.lua"
HEX = re.compile(r"^[0-9a-f]{64}$")


class MediaUpdateError(RuntimeError):
    """A safe, credential-free diagnostic suitable for the operator."""


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _digest(value: Any) -> str:
    return _hash(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())


def _file_hash(path: Path) -> str | None:
    return _hash(path.read_bytes()) if path.is_file() else None


def _atomic(path: Path, data: bytes, mode: int = 0o600) -> None:
    """Replace one owned file atomically without exposing a partial selector."""
    temporary = path.with_name(path.name + ".update-tmp")
    with open(temporary, "wb") as stream:
        os.chmod(temporary, mode)
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def _docker(
    args: list[str],
    root: Path,
    log: Path | None = None,
    check: bool = True,
    timeout: int | None = 180,
) -> str:
    """Ignore remote contexts and ambient Compose settings; capture secret output."""
    sockets = (Path.home() / ".docker/run/docker.sock", Path("/var/run/docker.sock"))
    socket = next((p for p in sockets if p.exists()), None)
    if socket is None:
        raise MediaUpdateError(
            "Local Docker socket unavailable; start Docker Desktop first"
        )
    env = {
        k: os.environ[k] for k in ("PATH", "HOME", "LANG", "TMPDIR") if k in os.environ
    }
    env["DOCKER_HOST"] = "unix://" + str(socket)
    result = subprocess.run(
        ["docker", *args],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if result.returncode and log:
        with open(log, "a", encoding="utf-8") as stream:
            os.chmod(log, 0o600)
            stream.write(result.stdout + result.stderr + "\n")
    if result.returncode and check:
        raise MediaUpdateError(
            "Local Docker operation failed: "
            + args[0]
            + (" (private transaction log retained)" if log else "")
        )
    return result.stdout if result.returncode == 0 else ""


def _compose(
    root: Path,
    args: list[str],
    log: Path | None = None,
    extra_file: Path | None = None,
    replace_managed: bool = False,
) -> str:
    command = [
        "compose",
        "--env-file",
        str(root / ".env"),
        "--env-file",
        str(root / "mediahelper-access.env"),
        "--profile",
        "*",
    ]
    for path in _compose_files(root):
        if not replace_managed or path != root / OVERRIDE:
            command += ["-f", str(path)]
    if extra_file:
        command += ["-f", str(extra_file)]
    return _docker(command + args, root, log)


def _compose_files(root: Path) -> list[Path]:
    """Read the documented local selector; reject ambiguous/remote paths."""
    from dotenv import dotenv_values

    selector = dotenv_values(root / ".env").get("COMPOSE_FILE")
    files = (
        [root / "docker-compose.yml"]
        if not selector
        else [root / p for p in selector.split(os.pathsep)]
    )
    if not selector:
        overrides = [
            root / name
            for name in ("docker-compose.override.yml", "docker-compose.override.yaml")
            if (root / name).exists()
        ]
        if len(overrides) > 1:
            raise MediaUpdateError(
                "Ambiguous default Compose overrides; select COMPOSE_FILE explicitly"
            )
        files += overrides
    paths = [p.resolve() for p in files]
    if not paths or any(not p.is_file() for p in paths):
        raise MediaUpdateError("A selected local media Compose file is missing")
    return paths


def _config(root: Path, log: Path | None = None) -> dict:
    return json.loads(_compose(root, ["config", "--format", "json"], log))


def _image(root: Path, reference: str, log: Path | None = None) -> dict | None:
    raw = _docker(["image", "inspect", reference], root, log, check=False)
    return json.loads(raw)[0] if raw else None


def _containers(root: Path, config: dict) -> dict:
    """Inspect all existing project containers, including stopped optional jobs."""
    raw = _docker(
        ["ps", "-aq", "--filter", "label=com.docker.compose.project=" + config["name"]],
        root,
    )
    if not raw.strip():
        raise MediaUpdateError("No installed local media containers found")
    result = {}
    for item in json.loads(_docker(["inspect", *raw.split()], root)):
        labels = item["Config"].get("Labels") or {}
        if (
            Path(labels.get("com.docker.compose.project.working_dir", "")).resolve()
            != root
        ):
            raise MediaUpdateError("Media project belongs to another working directory")
        service = labels.get("com.docker.compose.service")
        if service in result:
            raise MediaUpdateError(
                "Multiple containers for one media service are unsupported"
            )
        result[service] = item
    return result


def _bind_source(value: str) -> str:
    """Compare host paths with Docker Desktop's VM spelling of file bind mounts.

    Compose's bind API may report /host_mnt/private/... on macOS while its
    configuration uses /var/... (a host symlink). Limit the VM alias to Darwin;
    ordinary Linux /host_mnt paths retain their actual meaning.
    """
    if sys.platform == "darwin" and value.startswith("/host_mnt/"):
        value = value[len("/host_mnt") :]
    return str(Path(value).resolve())


def _assert_runtime(root: Path, config: dict, containers: dict) -> None:
    """Refuse implicit environment, mount or runtime-setting changes on recreation."""
    for name in MANAGED:
        if name not in containers:
            continue
        want = config["services"][name]
        have = containers[name]
        env = dict(
            value.split("=", 1) for value in have["Config"]["Env"] if "=" in value
        )
        if any(
            env.get(key) != str(value)
            for key, value in want.get("environment", {}).items()
        ):
            raise MediaUpdateError(
                f"Media environment drift: {name}; reconcile before updating"
            )
        mounts = {}
        for volume in want.get("volumes", []):
            source = (
                _bind_source(volume["source"])
                if volume["type"] == "bind"
                else config["volumes"][volume["source"]]["name"]
            )
            mounts[volume["target"]] = (
                volume["type"],
                source,
                not volume.get("read_only", False),
            )
        actual = {
            m["Destination"]: (
                m["Type"],
                _bind_source(m["Source"]) if m["Type"] == "bind" else m["Name"],
                m["RW"],
            )
            for m in have["Mounts"]
        }
        if mounts != actual:
            differing = sorted(
                target
                for target in mounts.keys() | actual.keys()
                if mounts.get(target) != actual.get(target)
            )
            raise MediaUpdateError(
                f"Media mount drift: {name} (targets: {', '.join(differing)})"
            )
        for key, field in (
            ("command", "Cmd"),
            ("entrypoint", "Entrypoint"),
            ("working_dir", "WorkingDir"),
            ("user", "User"),
        ):
            if want.get(key) is not None and want[key] != have["Config"][field]:
                raise MediaUpdateError(f"Media runtime drift: {name}/{key}")
        host = have["HostConfig"]
        for key, field in (
            ("mem_limit", "Memory"),
            ("memswap_limit", "MemorySwap"),
            ("pids_limit", "PidsLimit"),
        ):
            if key in want and int(want[key]) != host[field]:
                raise MediaUpdateError(f"Media resource drift: {name}/{key}")
        for key, field in (
            ("cap_add", "CapAdd"),
            ("cap_drop", "CapDrop"),
            ("security_opt", "SecurityOpt"),
        ):
            if key in want and sorted(
                v.removeprefix("CAP_") for v in want[key]
            ) != sorted(v.removeprefix("CAP_") for v in host[field] or []):
                raise MediaUpdateError(f"Media security drift: {name}/{key}")
        if bool(want.get("read_only", False)) != host["ReadonlyRootfs"]:
            raise MediaUpdateError(f"Media filesystem-mode drift: {name}")
        if (
            "cpus" in want
            and int(float(want["cpus"]) * 1_000_000_000) != host["NanoCpus"]
        ):
            raise MediaUpdateError(f"Media CPU drift: {name}")
        if want.get("restart", "no") != host["RestartPolicy"]["Name"]:
            raise MediaUpdateError(f"Media restart-policy drift: {name}")


def _selection(selection: dict) -> None:
    helper, sipi = selection["helper"], selection["sipi"]
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", helper["image"]):
        raise MediaUpdateError(
            "Local helper selection must use an immutable accepted image ID"
        )
    if not re.fullmatch(r"lrosenth/sipi-2@sha256:[0-9a-f]{64}", sipi["image"]):
        raise MediaUpdateError("SIPI selection must use an approved repository digest")
    if not HEX.fullmatch(helper["receipt_sha256"]) or not HEX.fullmatch(
        sipi["policy_sha256"]
    ):
        raise MediaUpdateError("Media artifact hashes must be explicit SHA-256 values")


def _inputs(root: Path) -> dict[str, str | None]:
    paths = {
        *_compose_files(root),
        root / ".env",
        root / "mediahelper-access.env",
        root / "mediaserver.env",
        root / POLICY,
        root / OVERRIDE,
    }
    return {str(path): _file_hash(path) for path in sorted(paths)}


def _runtime_hash(containers: dict) -> str:
    # Healthcheck timestamps/counters and process PIDs are not configuration drift.
    return _digest(
        {
            name: {
                **{key: item[key] for key in ("Id", "Image", "Config", "HostConfig")},
                # Docker's map-backed mount inspection has no stable list order.
                "Mounts": sorted(
                    item["Mounts"], key=lambda mount: mount["Destination"]
                ),
            }
            for name, item in containers.items()
        }
    )


def inspect_media(root: str | Path, selection: dict) -> dict:
    """Return a secret-free snapshot and drift-checked plan without pulling images.

    Args:
        root: Existing oldap-mediaserver checkout/Compose working directory.
        selection: Hash-pinned helper receipt/image and SIPI image/policy selection.
    Returns:
        JSON-serializable snapshot. Only ``report`` is intended for display.
    """
    root = Path(root).resolve()
    _selection(selection)
    config = _config(root)
    containers = _containers(root, config)
    _assert_runtime(root, config, containers)
    helper_id = selection["helper"]["image"]
    sipi_image = _image(root, selection["sipi"]["image"])
    sipi_id = sipi_image["Id"] if sipi_image else None
    desired = {
        name: selection["sipi"]["image"] if name == "imageserver" else helper_id
        for name in MANAGED
        if name in config["services"]
    }
    current = {
        name: {
            "id": item["Id"],
            "image": item["Image"],
            "running": item["State"]["Running"],
            "name": item["Name"],
        }
        for name, item in containers.items()
    }
    active = [name for name in MANAGED if name in current and current[name]["running"]]
    configured = all(
        config["services"][name]["image"] == target for name, target in desired.items()
    )
    policy_ready = _file_hash(root / POLICY) == selection["sipi"]["policy_sha256"]
    image_ready = all(
        current[name]["image"] == (sipi_id if name == "imageserver" else helper_id)
        for name in active
    )
    policy_config = (
        config["services"]["imageserver"]
        .get("environment", {})
        .get("SIPI_PREFLIGHT_SCRIPT")
        == "/etc/sipi/local-services-policy.lua"
    )
    changed = not (configured and policy_ready and image_ready and policy_config)
    snapshot = {
        "root": str(root),
        "selection": selection,
        "inputs": _inputs(root),
        "config_hash": _digest(config),
        "containers": current,
        "active": active,
        "desired": desired,
        "changed": changed,
        "report": {
            "changed": changed,
            "services": [
                {
                    "service": name,
                    "running": current.get(name, {}).get("running", False),
                    "current_image": current.get(name, {}).get("image"),
                    "desired_image": desired[name],
                }
                for name in desired
            ],
        },
    }
    # Full runtime configuration contributes only a digest, never credential values.
    snapshot["runtime_hash"] = _runtime_hash(containers)
    snapshot["signature"] = _digest(
        {k: v for k, v in snapshot.items() if k != "report"}
    )
    return snapshot


def _save(state: dict) -> None:
    _atomic(Path(state["state_path"]), (json.dumps(state, indent=2) + "\n").encode())


def _load(prepared: dict) -> dict:
    return json.loads(Path(prepared["state_path"]).read_text())


def _backup(path: Path) -> dict:
    return {
        "exists": path.exists(),
        "mode": path.stat().st_mode & 0o777 if path.exists() else 0o600,
        "data": base64.b64encode(path.read_bytes()).decode() if path.exists() else "",
    }


def _verify_helper(root: Path, helper: dict) -> None:
    receipt_path = Path(helper["receipt"])
    if _file_hash(receipt_path) != helper["receipt_sha256"]:
        raise MediaUpdateError("Accepted mediahelper receipt changed")
    receipt = json.loads(receipt_path.read_text())
    if helper["image"] not in {v["id"] for v in receipt["images"].values()}:
        raise MediaUpdateError("Mediahelper image is not in the acceptance receipt")
    if receipt["version"] != helper["version"]:
        raise MediaUpdateError("Mediahelper receipt version mismatch")
    for name, digest in receipt["inputs"].items():
        path = (root / name).resolve()
        if not path.is_relative_to(root) or _file_hash(path) != digest:
            raise MediaUpdateError(
                "Mediahelper source differs from its accepted image: " + name
            )
    image = _image(root, helper["image"])
    if not image or image["Id"] != helper["image"]:
        raise MediaUpdateError("Accepted local mediahelper image is missing")
    if (
        image["Config"].get("Labels", {}).get("org.opencontainers.image.version")
        != helper["version"]
    ):
        raise MediaUpdateError("Mediahelper image version mismatch")


def prepare_media(snapshot: dict, transaction: str | Path) -> dict:
    """Verify candidates and persist complete private rollback state before stopping."""
    root = Path(snapshot["root"])
    if inspect_media(root, snapshot["selection"])["signature"] != snapshot["signature"]:
        raise MediaUpdateError("Media state changed since planning")
    transaction = Path(transaction).resolve()
    transaction.mkdir(parents=True, exist_ok=True, mode=0o700)
    state_path = transaction / "media-state.json"
    if state_path.exists():
        raise MediaUpdateError("Media transaction already exists; use recovery instead")
    selection = snapshot["selection"]
    _verify_helper(root, selection["helper"])
    policy = Path(selection["sipi"]["policy"]).read_bytes()
    if _hash(policy) != selection["sipi"]["policy_sha256"]:
        raise MediaUpdateError("SIPI policy differs from the reviewed hash")
    log = transaction / "media-command.log"
    _docker(["pull", selection["sipi"]["image"]], root, log, timeout=600)
    sipi = _image(root, selection["sipi"]["image"], log)
    if not sipi or selection["sipi"]["image"] not in sipi.get("RepoDigests", []):
        raise MediaUpdateError(
            "Pulled SIPI image does not retain the selected registry digest"
        )
    # Validate an effective candidate before stopping any running service.
    candidate = transaction / "media-candidate-images.json"
    _atomic(
        candidate,
        (json.dumps({"services": _overrides(snapshot)}, indent=2) + "\n").encode(),
    )
    staged = json.loads(
        _compose(
            root,
            ["config", "--format", "json"],
            log,
            extra_file=candidate,
            replace_managed=True,
        )
    )
    _check_config_change(_config(root, log), staged, snapshot["desired"])
    state = {
        "version": 1,
        "state_path": str(state_path),
        "phase": "prepared",
        "snapshot": snapshot,
        "sipi_id": sipi["Id"],
        "backups": {
            str(root / name): _backup(root / name)
            for name in (".env", OVERRIDE, POLICY)
        },
        "candidate_policy": base64.b64encode(policy).decode(),
        "installed_hashes": {},
        "log": str(log),
    }
    _save(state)
    return state


def _assert_inputs(state: dict) -> None:
    for name, digest in state["snapshot"]["inputs"].items():
        if _file_hash(Path(name)) != digest:
            raise MediaUpdateError("Media configuration changed after planning")


def stop_media(prepared: dict) -> None:
    """Finish running workers before native API shutdown; never escalate to SIGKILL."""
    state = _load(prepared)
    root = Path(state["snapshot"]["root"])
    current = _containers(root, _config(root, Path(state["log"])))
    if state["installed_hashes"]:
        # Also usable to drain a partly started candidate before native rollback.
        for name, digest in state["installed_hashes"].items():
            backup = state["backups"][name]
            original = (
                _hash(base64.b64decode(backup["data"])) if backup["exists"] else None
            )
            if _file_hash(Path(name)) not in {original, digest}:
                raise MediaUpdateError("Media selector changed before candidate drain")
        for name, digest in state["snapshot"]["inputs"].items():
            if (
                name not in state["installed_hashes"]
                and _file_hash(Path(name)) != digest
            ):
                raise MediaUpdateError("Media inputs changed before candidate drain")
    else:
        _assert_inputs(state)
        if _runtime_hash(current) != state["snapshot"]["runtime_hash"]:
            raise MediaUpdateError("Media runtime changed before drain")
        if state["phase"] == "prepared" and any(
            current[name]["State"]["Running"] != prior["running"]
            for name, prior in state["snapshot"]["containers"].items()
        ):
            raise MediaUpdateError("Media running set changed before drain")
    state["phase"] = "stopping"
    _save(state)
    for name in STOP_ORDER:
        if name in state["snapshot"]["active"] and current[name]["State"]["Running"]:
            _docker(
                ["stop", "--timeout", "-1", current[name]["Id"]],
                root,
                Path(state["log"]),
                timeout=None,
            )
    state["phase"] = "stopped"
    _save(state)


def _selector(original: bytes, files: list[Path]) -> bytes:
    value = "COMPOSE_FILE=" + os.pathsep.join(map(str, files))
    text = original.decode()
    if re.search(r"^\s*(?:export\s+)?COMPOSE_FILE\s*=", text, flags=re.M):
        text = re.sub(
            r"^\s*(?:export\s+)?COMPOSE_FILE\s*=.*$", lambda _: value, text, flags=re.M
        )
    else:
        text += ("" if text.endswith("\n") or not text else "\n") + value + "\n"
    return text.encode()


def _overrides(snapshot: dict) -> dict:
    root = Path(snapshot["root"])
    overrides = {name: {"image": image} for name, image in snapshot["desired"].items()}
    overrides["imageserver"].update(
        {
            "environment": {
                "SIPI_PREFLIGHT_SCRIPT": "/etc/sipi/local-services-policy.lua"
            },
            "volumes": [
                {
                    "type": "bind",
                    "source": str(root / POLICY),
                    "target": "/etc/sipi/local-services-policy.lua",
                    "read_only": True,
                }
            ],
        }
    )
    return overrides


def _check_config_change(before: dict, after: dict, desired: dict) -> None:
    """Require exact effective equality except explicitly selected images/policy."""
    before, after = json.loads(json.dumps(before)), json.loads(json.dumps(after))
    # Normalize only the intended changes; reject every other effective change.
    for name in desired:
        after["services"][name]["image"] = before["services"][name]["image"]
    after["services"]["imageserver"]["environment"]["SIPI_PREFLIGHT_SCRIPT"] = before[
        "services"
    ]["imageserver"]["environment"]["SIPI_PREFLIGHT_SCRIPT"]
    prior_mounts = before["services"]["imageserver"].get("volumes", [])
    after["services"]["imageserver"]["volumes"] = [
        v
        for v in after["services"]["imageserver"].get("volumes", [])
        if v["target"] != "/etc/sipi/local-services-policy.lua"
    ]
    after["services"]["imageserver"]["volumes"] += [
        v for v in prior_mounts if v["target"] == "/etc/sipi/local-services-policy.lua"
    ]
    # Compose can sort mount lists differently when merging an override.
    for config in (before, after):
        config["services"]["imageserver"]["volumes"].sort(key=lambda v: v["target"])
    if after != before:
        raise MediaUpdateError(
            "Media activation attempted changes outside images and policy"
        )


def activate_media(prepared: dict) -> None:
    """Install managed selectors, admitting only images and the reviewed policy mount."""
    state = _load(prepared)
    if not state["snapshot"]["changed"]:
        state["phase"] = "activated"
        _save(state)
        return
    if state["phase"] != "stopped":
        raise MediaUpdateError("Media must be drained before activation")
    _assert_inputs(state)
    root = Path(state["snapshot"]["root"])
    before = _config(root, Path(state["log"]))
    overrides = _overrides(state["snapshot"])
    files = _compose_files(root)
    if root / OVERRIDE not in files:
        files.append(root / OVERRIDE)
    payloads = {
        root / POLICY: base64.b64decode(state["candidate_policy"]),
        root
        / OVERRIDE: (json.dumps({"services": overrides}, indent=2) + "\n").encode(),
        root
        / ".env": _selector(
            base64.b64decode(state["backups"][str(root / ".env")]["data"]), files
        ),
    }
    state["installed_hashes"] = {
        str(path): _hash(data) for path, data in payloads.items()
    }
    state["phase"] = "activating"
    _save(state)
    for path, data in payloads.items():
        _atomic(path, data, 0o644 if path.name == POLICY else 0o600)
    after = _config(root, Path(state["log"]))
    _check_config_change(before, after, state["snapshot"]["desired"])
    state["phase"] = "activated"
    _save(state)


def _verify_running(state: dict, expected: dict) -> dict:
    root = Path(state["snapshot"]["root"])
    deadline = time.monotonic() + 90
    config = _config(root, Path(state["log"]))
    while True:
        current = _containers(root, config)
        waiting = [
            name
            for name in state["snapshot"]["active"]
            if name in current
            and current[name]["State"]["Running"]
            and current[name]["State"].get("Health", {}).get("Status") == "starting"
        ]
        if not waiting or time.monotonic() >= deadline:
            break
        time.sleep(0.25)
    if set(current) != set(state["snapshot"]["containers"]):
        raise MediaUpdateError("The media service inventory changed during update")
    for name in state["snapshot"]["active"]:
        item = current[name]
        if not item["State"]["Running"] or item["Image"] != expected[name]:
            raise MediaUpdateError(
                "Media activation identity/readiness failed: " + name
            )
        health = item["State"].get("Health", {}).get("Status")
        if health is not None and health != "healthy":
            raise MediaUpdateError("Media container is not healthy: " + name)
    for name, before in state["snapshot"]["containers"].items():
        if name not in state["snapshot"]["active"]:
            if (
                name not in current
                or current[name]["Id"] != before["id"]
                or current[name]["State"]["Running"] != before["running"]
            ):
                raise MediaUpdateError(
                    "An unrelated/stopped media container changed: " + name
                )
    return {
        name: {
            "id": item["Id"],
            "image": item["Image"],
            "running": item["State"]["Running"],
        }
        for name, item in current.items()
    }


def _verify_candidate(state: dict, result: dict, expected: dict) -> None:
    """Check mounted policy and service versions/HTTP after either restart path."""
    root = Path(state["snapshot"]["root"])
    if "imageserver" in expected:
        name = result["imageserver"]["id"]
        version = _docker(
            ["exec", name, "/opt/sipi/sipi-2", "--version"], root, Path(state["log"])
        )
        if state["snapshot"]["selection"]["sipi"]["version"] not in version:
            raise MediaUpdateError("Running SIPI version mismatch")
        policy = _docker(
            ["exec", name, "cat", "/etc/sipi/local-services-policy.lua"],
            root,
            Path(state["log"]),
        )
        if (
            _hash(policy.encode())
            != state["snapshot"]["selection"]["sipi"]["policy_sha256"]
        ):
            raise MediaUpdateError("Running SIPI policy hash mismatch")
    if "mediaserver" in expected:
        version = _docker(
            ["exec", result["mediaserver"]["id"], "cat", "/app/VERSION"],
            root,
            Path(state["log"]),
        )
        if version.strip() != state["snapshot"]["selection"]["helper"]["version"]:
            raise MediaUpdateError("Running mediahelper version mismatch")
        deadline = time.monotonic() + 30
        while True:
            health = _docker(
                [
                    "exec",
                    result["mediaserver"]["id"],
                    "python",
                    "-c",
                    "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).read().decode())",
                ],
                root,
                Path(state["log"]),
                check=False,
            )
            if health and json.loads(health).get("status") == "ok":
                break
            if time.monotonic() >= deadline:
                raise MediaUpdateError("Mediahelper HTTP readiness failed")
            time.sleep(0.25)


def start_media(prepared: dict) -> dict:
    """Start only the previous running set after native readiness, then verify versions."""
    state = _load(prepared)
    if not state["snapshot"]["changed"]:
        root = Path(state["snapshot"]["root"])
        expected = {
            name: state["snapshot"]["containers"][name]["image"]
            for name in state["snapshot"]["active"]
        }
        if expected:
            _docker(
                [
                    "start",
                    *[state["snapshot"]["containers"][name]["id"] for name in expected],
                ],
                root,
                Path(state["log"]),
            )
        result = _verify_running(state, expected)
        _verify_candidate(state, result, expected)
        state["phase"] = "complete"
        _save(state)
        return {"changed": False, "containers": result}
    if state["phase"] != "activated":
        raise MediaUpdateError("Media selectors were not activated")
    root = Path(state["snapshot"]["root"])
    state["phase"] = "starting"
    _save(state)
    if state["snapshot"]["active"]:
        _compose(
            root,
            [
                "up",
                "-d",
                "--no-deps",
                "--pull",
                "never",
                "--wait",
                "--wait-timeout",
                "90",
                *state["snapshot"]["active"],
            ],
            Path(state["log"]),
        )
    expected = {
        name: (
            state["sipi_id"]
            if name == "imageserver"
            else state["snapshot"]["selection"]["helper"]["image"]
        )
        for name in state["snapshot"]["active"]
    }
    result = _verify_running(state, expected)
    _verify_candidate(state, result, expected)
    state["phase"] = "complete"
    state["result"] = result
    _save(state)
    return {"changed": True, "containers": result}


def rollback_media(prepared: dict) -> dict:
    """Restore exact selectors and old per-service images after native rollback.

    Root must restore native API/Jena readiness before calling this function.
    Old helper and worker images can differ despite a shared Compose image tag.
    Existing stopped services remain stopped; volumes and archive data are untouched.
    """
    state = _load(prepared)
    if not state["snapshot"]["changed"]:
        return start_media(prepared)
    root = Path(state["snapshot"]["root"])
    for name, backup in state["backups"].items():
        old_hash = _hash(base64.b64decode(backup["data"])) if backup["exists"] else None
        if _file_hash(Path(name)) not in {
            old_hash,
            state["installed_hashes"].get(name),
        }:
            raise MediaUpdateError(
                "Refusing to overwrite a concurrent media configuration edit"
            )
    state["phase"] = "rolling-back"
    _save(state)
    for name, backup in state["backups"].items():
        path = Path(name)
        if backup["exists"]:
            _atomic(path, base64.b64decode(backup["data"]), backup["mode"])
        else:
            path.unlink(missing_ok=True)
    expected = {
        name: state["snapshot"]["containers"][name]["image"]
        for name in state["snapshot"]["active"]
    }
    override = Path(state["state_path"]).parent / "media-rollback-images.json"
    _atomic(
        override,
        json.dumps(
            {"services": {name: {"image": image} for name, image in expected.items()}}
        ).encode(),
    )
    if expected:
        current = _containers(root, _config(root, Path(state["log"])))
        if all(
            name in current
            and current[name]["Id"] == state["snapshot"]["containers"][name]["id"]
            and current[name]["Image"] == image
            for name, image in expected.items()
        ):
            _docker(
                ["start", *[current[name]["Id"] for name in expected]],
                root,
                Path(state["log"]),
            )
        else:
            _compose(
                root,
                [
                    "up",
                    "-d",
                    "--no-deps",
                    "--pull",
                    "never",
                    "--wait",
                    "--wait-timeout",
                    "90",
                    *expected,
                ],
                Path(state["log"]),
                extra_file=override,
            )
    result = _verify_running(state, expected)
    state["phase"] = "rolled-back"
    state["rollback_result"] = result
    _save(state)
    return {"changed": True, "containers": result}
