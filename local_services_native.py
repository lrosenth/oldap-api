"""Prepare and switch the native macOS development runtime without touching data.

The local-update coordinator owns the shared development lock and media shutdown.
Candidate virtualenvs keep their permanent paths (console-script shebangs must not
move). A private journal precedes each live mutation and supports explicit rollback.
This module never updates source checkouts, credentials, Redis or dataset files.
"""

import base64
import errno
from contextlib import closing
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import plistlib
import re
import select
import secrets
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import tomllib
from urllib.parse import unquote, urlsplit

import requests

import development_services as services


class NativeAuthorizationCancelled(RuntimeError):
    """The initial administrator dialog was cancelled before any live mutation."""

    no_runtime_changes = True


NATIVE_LABELS = ("org.oldap.jena-identity", "org.oldap.jena", "org.oldap.api")
ENDPOINTS = {
    "org.oldap.jena-identity": "http://127.0.0.1:8001/_ready",
    "org.oldap.jena": "http://127.0.0.1:3031/health",
    "org.oldap.api": "http://127.0.0.1:8000/status",
    services.CONSOLE_LABEL: "http://127.0.0.1:3030/_ready",
}


def digest(path):
    """Hash one input without exposing its contents in reports."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _verifier(root):
    path = Path(root).parent / "oldap-setup/scripts/update-jena-service.py"
    spec = importlib.util.spec_from_file_location("local_jena_artifact_verifier", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(
    argv, *, cwd=None, env=None, log=None, timeout=900, cancellation_is_safe=False
):
    """Capture subprocess diagnostics privately; public errors omit stderr/argv."""
    result = subprocess.run(
        argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout
    )
    if log:
        with Path(log).open("a") as stream:
            stream.write(result.stdout + result.stderr)
        Path(log).chmod(0o600)
    if result.returncode:
        if cancellation_is_safe and "(-128)" in result.stderr:
            raise NativeAuthorizationCancelled(
                "Administrator authorization cancelled; no services changed."
            )
        raise RuntimeError(
            "Native preparation command failed; inspect its private log."
        )
    return result.stdout


def _python_inventory(python):
    script = """import importlib.metadata as m,json,sys
r={'base_python':sys._base_executable,'versions':{},'packages':sorted((d.metadata['Name'].lower().replace('_','-'),d.version) for d in m.distributions())}
for name in ('oldap-api','oldaplib'):
 d=m.distribution(name);r['versions'][name]=d.version
 if name=='oldaplib':r['library_direct_url']=json.loads(d.read_text('direct_url.json') or '{}')
print(json.dumps(r))
"""
    return json.loads(_run([str(python), "-c", script], timeout=30))


def _source_inputs(root, environment, library_source=None):
    """Pin editable code, locked dependencies and service configuration during apply."""
    paths = [
        root / name for name in ("pyproject.toml", "poetry.lock", "native_service.py")
    ]
    paths += [root.parent / "oldap-setup/scripts/jena_identity.py", environment]
    for directory in [
        root / "oldap_api",
        *([library_source / "oldaplib"] if library_source else []),
    ]:
        paths += [
            p
            for p in directory.rglob("*")
            if p.is_file()
            and p.suffix in (".py", ".json", ".ttl", ".trig")
            and "__pycache__" not in p.parts
        ]
    if library_source:
        paths.append(library_source / "pyproject.toml")
    return {str(p): digest(p) for p in sorted(set(paths))}


def inspect_native(root, environment, distribution, manifest_path):
    """Return a read-only native plan and internal input fingerprints.

    The caller should display only ``report`` and ``signature``. Other fields
    describe local paths/hashes for preparation; no secret values are returned.
    """
    root, environment = Path(root).resolve(), Path(environment).resolve()
    distribution, manifest_path = (
        Path(distribution).expanduser().resolve(),
        Path(manifest_path).resolve(),
    )
    if root != Path(__file__).resolve().parent:
        raise ValueError("The native updater must use its owning API checkout.")
    services.jena_runtime(environment)
    runtime = Path.home() / "Library/Application Support/OLDAP/local-jena"
    if (runtime / "development-state.json").exists():
        raise ValueError("Complete services-start before updating native services.")
    expected = json.loads(manifest_path.read_text())
    _verifier(root).verify(distribution, expected)
    inventory = _python_inventory(root / ".venv/bin/python")
    direct = inventory["library_direct_url"]
    editable = bool(direct.get("dir_info", {}).get("editable"))
    library_source = None
    if editable:
        url = urlsplit(direct.get("url", ""))
        library_source = Path(unquote(url.path)).resolve()
        if (
            url.scheme != "file"
            or library_source != (root.parent / "oldaplib").resolve()
        ):
            raise ValueError(
                "Only the sibling oldaplib checkout is supported as an editable library."
            )
    # Explicitly select the sibling checkout for an unreleased local library.
    # prepare_native installs it in the candidate, leaving the running venv intact.
    if os.environ.get("OLDAP_LOCAL_EDITABLE_LIBRARY") == "1":
        library_source = (root.parent / "oldaplib").resolve()
    project = tomllib.loads((root / "pyproject.toml").read_text())["tool"]["poetry"]
    locked = tomllib.loads((root / "poetry.lock").read_text())["package"]
    library_version = next(p["version"] for p in locked if p["name"] == "oldaplib")
    if library_source:
        library_project = tomllib.loads((library_source / "pyproject.toml").read_text())
        library_version = library_project.get("project", {}).get("version") or library_project["tool"]["poetry"]["version"]
    labels = list(NATIVE_LABELS)
    if services.CONSOLE_LABEL in services.jena_labels():
        labels.append(services.CONSOLE_LABEL)
    plist = Path.home() / "Library/LaunchAgents/org.oldap.jena.plist"
    installed = plistlib.loads(plist.read_bytes())
    args = installed.get("ProgramArguments", [])
    if (
        len(args) != 2
        or Path(args[1]) != runtime / "service.properties"
        or Path(args[0]).name != "start"
        or not Path(args[0]).is_file()
    ):
        raise ValueError("Unexpected native Jena artifact/properties layout.")
    for label in labels:
        if services.job(label) is None:
            raise ValueError(
                "Start the installed native services before updating: " + label
            )
    current_dir = Path(args[0]).parent
    current = json.loads((current_dir / "build.json").read_text())
    inputs = _source_inputs(root, environment, library_source)
    inputs[str(runtime / "service.properties")] = digest(runtime / "service.properties")
    for label in labels:
        p = Path.home() / "Library/LaunchAgents" / (label + ".plist")
        inputs[str(p)] = digest(p)
    signature_inputs = dict(inputs)
    normalized_plist = dict(
        installed, ProgramArguments=["<selected-jena>/start", args[1]]
    )
    signature_inputs[str(plist)] = hashlib.sha256(
        plistlib.dumps(normalized_plist)
    ).hexdigest()
    target = {
        "inputs": signature_inputs,
        "base_python": inventory["base_python"],
        "library_mode": "editable" if library_source else "locked",
        "manifest": expected,
    }
    signature = hashlib.sha256(json.dumps(target, sort_keys=True).encode()).hexdigest()
    api_health = requests.get("http://127.0.0.1:8000/health", timeout=5)
    api_health.raise_for_status()
    return {
        "root": str(root),
        "environment": str(environment),
        "runtime": str(runtime),
        "distribution": str(distribution),
        "manifest_path": str(manifest_path),
        "manifest": expected,
        "manifest_digest": digest(manifest_path),
        "inputs": inputs,
        "base_python": inventory["base_python"],
        "library_source": str(library_source) if library_source else None,
        "api_version": project["version"],
        "library_version": library_version,
        "installed_library_mode": "editable" if editable else "locked",
        "labels": labels,
        "jena_plist": str(plist),
        "current_distribution": str(current_dir),
        "signature": signature,
        "environment_inventory": hashlib.sha256(
            json.dumps(inventory["packages"]).encode()
        ).hexdigest(),
        "report": {
            "administrator_auth_required": True,
            "api": {
                "running": api_health.json().get("version"),
                "target": project["version"],
            },
            "library": {
                "installed": inventory["versions"]["oldaplib"],
                "target": library_version,
                "mode": target["library_mode"],
            },
            "jena": {"installed": current["version"], "target": expected["version"]},
            "fuseki": {
                "installed": current["fuseki_version"],
                "target": json.loads((distribution / "build.json").read_text())[
                    "fuseki_version"
                ],
            },
        },
    }


def native_matches(snapshot, previous):
    """Return true only for the same verified sources, environment and live release."""
    if (
        not previous
        or previous.get("signature") != snapshot["signature"]
        or previous.get("environment_inventory") != snapshot["environment_inventory"]
    ):
        return False
    report = snapshot["report"]
    if (
        str(report["api"]["running"]).lstrip("v") != snapshot["api_version"]
        or report["library"]["installed"] != snapshot["library_version"]
        or snapshot.get("installed_library_mode", report["library"].get("mode")) != report["library"].get("mode")
    ):
        return False
    try:
        _verifier(snapshot["root"]).verify(
            Path(snapshot["current_distribution"]), snapshot["manifest"]
        )
    except (ValueError, OSError):
        return False
    return True


def _atomic(path, payload):
    path = Path(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    temp.chmod(0o600)
    os.replace(temp, path)
    directory = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def _journal(state, phase):
    state["phase"] = phase
    _atomic(
        Path(state["transaction"]) / "native-state.json",
        (json.dumps(state, indent=2) + "\n").encode(),
    )


def _validate_inputs(snapshot):
    if any(
        not Path(p).is_file() or digest(p) != value
        for p, value in snapshot["inputs"].items()
    ):
        raise ValueError(
            "Native source/configuration changed since planning; plan again."
        )
    if digest(snapshot["manifest_path"]) != snapshot["manifest_digest"]:
        raise ValueError("Jena manifest changed since planning.")
    _verifier(snapshot["root"]).verify(
        Path(snapshot["distribution"]), snapshot["manifest"]
    )


def prepare_native(snapshot, transaction):
    """Build candidates while live services remain unchanged; return private journal.

    Requires the coordinator's held development lock. Failed candidates remain
    private evidence and are never selected. ``transaction`` must be new/stable.
    """
    _validate_inputs(snapshot)
    transaction = Path(transaction).resolve()
    transaction.mkdir(mode=0o700, parents=True, exist_ok=True)
    transaction.chmod(0o700)
    root = Path(snapshot["root"])
    venv = root / ".venv"
    if not venv.is_dir():
        raise ValueError("Expected an installed native virtual environment.")
    candidate = transaction / "python"
    java = transaction / "jena"
    if (
        candidate.exists()
        or java.exists()
        or (transaction / "native-state.json").exists()
    ):
        raise ValueError("Native candidate paths must be unused.")
    original = (
        {"kind": "symlink", "target": os.readlink(venv)}
        if venv.is_symlink()
        else {"kind": "directory"}
    )
    state = {
        "version": 1,
        "snapshot": snapshot,
        "transaction": str(transaction),
        "candidate": str(candidate),
        "java": str(java),
        "previous_venv": original,
        "venv_backup": str(transaction / "previous-python"),
        "plist_before": base64.b64encode(
            Path(snapshot["jena_plist"]).read_bytes()
        ).decode(),
    }
    planned = plistlib.loads(base64.b64decode(state["plist_before"]))
    planned["ProgramArguments"][0] = str(java / "start")
    state["plist_after"] = base64.b64encode(plistlib.dumps(planned)).decode()
    _journal(state, "preparing")
    shutil.copytree(snapshot["distribution"], java)
    _verifier(root).verify(java, snapshot["manifest"])
    log = transaction / "native-prepare.log"
    _run([snapshot["base_python"], "-m", "venv", str(candidate)], log=log)
    env = dict(
        os.environ,
        VIRTUAL_ENV=str(candidate),
        PATH=str(candidate / "bin") + os.pathsep + os.environ.get("PATH", ""),
        POETRY_VIRTUALENVS_CREATE="false",
        POETRY_VIRTUALENVS_IN_PROJECT="false",
        # A recorded `poetry env use` selection otherwise overrides VIRTUAL_ENV.
        # Isolate that registry without changing the operator's Poetry settings.
        POETRY_VIRTUALENVS_PATH=str(transaction / "poetry-environments"),
    )
    env.pop("CONDA_DEFAULT_ENV", None)
    actual = _run(
        ["poetry", "env", "info", "--path"], cwd=root, env=env, log=log
    ).strip()
    if Path(actual).resolve() != candidate:
        raise ValueError("Poetry did not select the staged virtual environment.")
    _run(["poetry", "sync", "--no-interaction"], cwd=root, env=env, log=log)
    if snapshot["library_source"]:
        _run(
            [
                str(candidate / "bin/python"),
                "-m",
                "pip",
                "install",
                "--no-deps",
                "-e",
                snapshot["library_source"],
            ],
            cwd=root,
            env=env,
            log=log,
        )
    installed = _python_inventory(candidate / "bin/python")["versions"]
    if installed != {
        "oldap-api": snapshot["api_version"],
        "oldaplib": snapshot["library_version"],
    }:
        raise ValueError("Prepared Python package versions differ from selection.")
    _run(
        [str(candidate / "bin/python"), "-m", "pip", "check"],
        cwd=root,
        env=env,
        log=log,
    )
    _run(
        [
            str(candidate / "bin/python"),
            "-c",
            "import gunicorn, oldap_api; from oldaplib.src.connection import Connection",
        ],
        cwd=root,
        env=env,
        log=log,
    )
    _validate_inputs(snapshot)
    _journal(state, "prepared")
    return state


def _pid(output):
    match = re.search(r"^\s*pid = (\d+)$", output or "", re.MULTILINE)
    return int(match[1]) if match else None


def _protected_native_job(label):
    """Require the exact queued harmless invocation, or its running sentinel."""
    output = services.job(label) or ""
    arguments = re.search(r"controller-supplied arguments = \{\s*([^}]+)\}", output)
    return bool(
        ("\n\t\t+ /bin/sleep\n" in output
         and arguments is not None
         and arguments.group(1).split() == ["/bin/sleep", "86400"])
        or (_pid(output) and _sentinel(_pid(output)))
    )


def resolve_native_authorization(state):
    """Resolve a durable shell receipt before any recovery service mutation.

    A client PID disappearing does not prove its privileged shell has stopped.
    Late completion can be resolved through the ordinary rollback entry point;
    without a receipt, retain the pending transaction for operator diagnosis.
    """
    if not state.get("authorization_pending"):
        return
    completion = Path(state["authorization_attempt"]) / "completed"
    receipt = completion.read_text()
    match = re.fullmatch(re.escape(state["authorization_token"]) + r":(\d+)", receipt)
    if not match:
        raise RuntimeError("A previous administrator command remains unresolved; retain its pending journal.")
    status = int(match.group(1))
    if status == 0 and not all(_protected_native_job(label) for label in state["arm_requested"]):
        raise RuntimeError("Administrator command completed without all exact next-spawn protections.")
    state["authorization_pending"] = False
    state["authorization_exit_status"] = status
    _journal(state, "arming")


def _authorize_native_stop(state, commands, loaded, *, cancellation_is_safe, timeout=300):
    """Bound authorization without waiting for macOS osascript teardown.

    The last privileged shell command writes a fresh private completion token.
    Only that acknowledgement plus all exact launchd postconditions permits the
    coordinator to continue. stdout/stderr use a file, never a pipe requiring
    process exit. An unresolved attempt keeps the journal pending and cannot be
    retried while its privileged shell might still execute.
    """
    attempt = Path(tempfile.mkdtemp(prefix="authorization-", dir=state["transaction"]))
    completion = attempt / "completed"
    completion.touch(mode=0o600)
    token = secrets.token_hex(32)
    log = attempt / "output.log"
    log.touch(mode=0o600)
    # This is the final shell operation: after acknowledgement no privileged
    # mutation remains, even if Cocoa blocks osascript's process teardown.
    finish = "printf '%s:%s' " + shlex.quote(token) + ' "$status" > ' + shlex.quote(str(completion))
    shell = "status=0; { " + " && ".join(commands) + "; } || status=$?; " + finish + '; exit "$status"'
    script = "do shell script " + json.dumps(shell) + " with administrator privileges"
    state["authorization_pending"] = True
    state["authorization_attempt"] = str(attempt)
    state["authorization_token"] = token
    _journal(state, "arming")
    with log.open("ab", buffering=0) as output:
        process = subprocess.Popen(
            ["/usr/bin/osascript", "-e", script],
            stdin=subprocess.DEVNULL, stdout=output, stderr=output,
        )
    state["authorization_pid"] = process.pid
    _journal(state, "arming")
    deadline = time.monotonic() + timeout
    while True:
        receipt = completion.read_text()
        if re.fullmatch(re.escape(token) + r":\d+", receipt):
            resolve_native_authorization(state)
            if state["authorization_exit_status"] != 0:
                raise RuntimeError("Administrator shell reported failure; inspect its private log.")
            return
        status = process.poll()  # WNOHANG only; never communicate(), wait() or kill().
        if status is not None:
            # A receipt may have arrived between the first read and poll.
            if completion.read_text() != receipt:
                continue
            if (status != 0 and cancellation_is_safe
                    and "(-128)" in log.read_text()
                    and not any(_protected_native_job(label) for label in loaded)):
                state["authorization_pending"] = False
                _journal(state, "arming")
                raise NativeAuthorizationCancelled(
                    "Administrator authorization cancelled; no services changed."
                )
            raise RuntimeError("Administrator command did not acknowledge completion; retain its pending journal.")
        if time.monotonic() >= deadline:
            raise RuntimeError(
                "Administrator authorization remains unresolved; retain the pending journal and do not retry."
            )
        time.sleep(0.1)


def arm_native_stop(state):
    """Authorize a benign next spawn before draining KeepAlive LaunchAgents.

    Disabling a loaded job does not suppress KeepAlive respawn. macOS requires
    administrator authorization for ``launchctl debug``; one system dialog arms
    all loaded jobs. The override affects only their next invocation and is
    removed with bootout. No password is accepted by this program or its logs.
    The coordinator calls this before stopping media or native consumers.
    """
    resolve_native_authorization(state)
    allowed = {*NATIVE_LABELS, services.CONSOLE_LABEL}
    labels = state["snapshot"]["labels"]
    if not set(labels) <= allowed:
        raise ValueError("Unexpected native service label in update journal.")
    loaded = [
        label
        for label in labels
        if label != services.CONSOLE_LABEL and services.job(label) is not None
    ]
    # A failed drain can leave the one-shot override queued. launchctl rejects
    # reconfiguration with EALREADY; inspect its actual override, not only our
    # journal (authorization may have succeeded before the journal was saved).
    pending = [label for label in loaded if not _protected_native_job(label)]
    # Only the first prompt can prove the complete update is still side-effect
    # free. A cancelled rollback/re-arm must retain its existing recovery marker.
    safe_cancel = (
        state.get("phase") == "prepared"
        and not state.get("armed_labels")
        and not state.get("arm_requested")
        and len(pending) == len(loaded)
    )
    state["arm_requested"] = loaded
    _journal(state, "arming")
    if pending:
        # launchctl inserts the selected program as argv[0]; supply only its
        # argument after -- (verified with a disposable KeepAlive agent).
        commands = [
            shlex.join(
                [
                    "/bin/launchctl",
                    "debug",
                    f"gui/{os.getuid()}/{label}",
                    "--program",
                    "/bin/sleep",
                    "--",
                    "86400",
                ]
            )
            for label in pending
        ]
        try:
            _authorize_native_stop(
                state, commands, loaded, cancellation_is_safe=safe_cancel,
            )
        except NativeAuthorizationCancelled:
            state["arm_requested"] = []
            state["armed_labels"] = []
            _journal(state, "prepared")
            raise
    state["armed_labels"] = loaded
    _journal(state, "armed")


def _sentinel(pid):
    """Recognize only the fixed harmless program selected by our debug override."""
    try:
        command = services.command("/bin/ps", "-p", str(pid), "-o", "command=")
    except subprocess.CalledProcessError as error:
        if error.returncode == 1 and not error.stdout:
            return False  # The inspected process has already exited.
        raise
    return command.strip() == "/bin/sleep 86400"


def _stop_safely(label, timeout=150):
    """Wait for the exact original PID before removing a benign replacement job.

    The caller must arm next-spawn protection first. No timeout sends SIGKILL;
    a still-draining JVM retains its job and the coordinator recovery marker.
    """
    # Caddy holds no database state and uses normal bounded launchd shutdown.
    # Its executable launch constraint rejects a different debug executable.
    if label == services.CONSOLE_LABEL:
        services.stop_agent(label)
        return
    target = f"gui/{os.getuid()}/{label}"
    services.command("/bin/launchctl", "disable", target)
    output = services.job(label)
    if output is None:
        return
    pid = _pid(output)
    if pid and not _sentinel(pid):
        with closing(select.kqueue()) as queue:
            try:
                queue.control(
                    [
                        select.kevent(
                            pid,
                            filter=select.KQ_FILTER_PROC,
                            flags=select.KQ_EV_ADD,
                            fflags=select.KQ_NOTE_EXIT,
                        )
                    ],
                    0,
                    0,
                )
                os.kill(pid, signal.SIGTERM)
            except OSError as error:
                if error.errno != errno.ESRCH:
                    raise
                # The original may exit between inspection, registration and
                # signalling. Refresh the job below; never assume a new PID is safe.
            else:
                deadline = time.monotonic() + timeout
                while not queue.control(None, 1, 1):
                    if time.monotonic() >= deadline:
                        raise TimeoutError(
                            "Native graceful shutdown is still pending; no replacement was activated."
                        )
        output = services.job(label)
        if output is None:
            return
        running = _pid(output)
        if running and not _sentinel(running):
            raise RuntimeError(
                "Unexpected native respawn; no running replacement was force-stopped."
            )
    services.command("/bin/launchctl", "bootout", target)
    if services.job(label) is not None:
        raise RuntimeError("Native job removal was not confirmed.")


def stop_native(state):
    """Stop only consumers/Jena/identity in dependency order; leave Redis running."""
    for label in state["snapshot"]["labels"]:
        if (
            label != services.CONSOLE_LABEL
            and services.job(label) is not None
            and label not in state.get("armed_labels", [])
        ):
            raise ValueError(
                "Native shutdown requires administrator-authorized next-spawn protection."
            )
    _journal(state, "stopping")
    for label in reversed(state["snapshot"]["labels"]):
        _stop_safely(label)
    _journal(state, "stopped")


def _require_stopped(state):
    if any(services.job(label) is not None for label in state["snapshot"]["labels"]):
        raise RuntimeError(
            "Native services must be stopped before switching their runtime."
        )


def activate_native(state):
    """Select prepared Python/Jena paths after confirmed stop, retaining rollback."""
    _require_stopped(state)
    snapshot = state["snapshot"]
    _validate_inputs(snapshot)
    _verifier(snapshot["root"]).verify(Path(state["java"]), snapshot["manifest"])
    venv, backup = Path(snapshot["root"]) / ".venv", Path(state["venv_backup"])
    previous = state["previous_venv"]
    if previous["kind"] == "symlink":
        if not venv.is_symlink() or os.readlink(venv) != previous["target"]:
            raise ValueError("Installed Python selection changed since preparation.")
    elif venv.is_symlink() or not venv.is_dir() or backup.exists():
        raise ValueError("Installed Python directory changed since preparation.")
    _journal(state, "selecting-python")
    if previous["kind"] == "directory":
        venv.rename(backup)
    link = venv.with_name(".venv.update-link")
    if link.exists() or link.is_symlink():
        raise ValueError("An unfinished Python selection link already exists.")
    link.symlink_to(state["candidate"], target_is_directory=True)
    os.replace(link, venv)
    _journal(state, "selecting-jena")
    _atomic(snapshot["jena_plist"], base64.b64decode(state["plist_after"]))
    _journal(state, "selected")


def start_native(state):
    """Start selected services and require loopback readiness in dependency order."""
    state["armed_labels"] = []
    state["arm_requested"] = []
    _journal(state, "starting")
    for label in state["snapshot"]["labels"]:
        services.start_agent(label)
        services.wait_ready(
            lambda: requests.get(ENDPOINTS[label], timeout=2).status_code == 200
        )
    _journal(state, "started")


def rollback_native(state):
    """Restore exactly the previous runtime selectors; never restore dataset/source.

    Safe after partial selection, repeat rollback or a failed start. Unknown
    external selector changes are refused rather than overwritten. The caller
    keeps its maintenance marker until media and native health also pass.
    """
    if state["phase"] in ("preparing", "prepared"):
        _journal(state, "rolled-back")
        return
    arm_native_stop(state)
    stop_native(state)
    snapshot = state["snapshot"]
    plist = Path(snapshot["jena_plist"])
    before, after = (
        base64.b64decode(state[k]) for k in ("plist_before", "plist_after")
    )
    if plist.read_bytes() not in (before, after):
        raise ValueError("Native plist changed externally; rollback refused.")
    venv, backup = Path(snapshot["root"]) / ".venv", Path(state["venv_backup"])
    previous = state["previous_venv"]
    current = os.readlink(venv) if venv.is_symlink() else None
    if current not in (None, state["candidate"], previous.get("target")):
        raise ValueError("Python selection changed externally; rollback refused.")
    _journal(state, "rolling-back")
    pending_link = venv.with_name(".venv.update-link")
    if pending_link.is_symlink() and os.readlink(pending_link) == state["candidate"]:
        pending_link.unlink()
    elif pending_link.exists() or pending_link.is_symlink():
        raise ValueError("Unexpected pending Python link prevents rollback.")
    if previous["kind"] == "directory":
        if backup.is_dir():
            if venv.exists() and not venv.is_symlink():
                raise ValueError("Unexpected Python directory prevents rollback.")
            venv.unlink(missing_ok=True)
            backup.rename(venv)
        elif not venv.is_dir() or venv.is_symlink():
            raise ValueError("Previous Python directory is missing.")
    else:
        if venv.exists() and not venv.is_symlink():
            raise ValueError("Unexpected Python directory prevents rollback.")
        link = venv.with_name(".venv.rollback-link")
        if link.is_symlink() and os.readlink(link) == previous["target"]:
            link.unlink()
        elif link.exists() or link.is_symlink():
            raise ValueError("Unexpected rollback link requires inspection.")
        link.symlink_to(previous["target"], target_is_directory=True)
        os.replace(link, venv)
    _atomic(plist, before)
    start_native(state)
    _journal(state, "rolled-back")
