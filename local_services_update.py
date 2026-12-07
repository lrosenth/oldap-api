"""Plan and transactionally update this Mac's existing OLDAP development services.

The controller owns one lifecycle lock and a durable recovery marker. Component
helpers retain private rollback evidence. No Git operation, data migration, remote
Docker context, image pruning or credential printing is performed.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import subprocess
import stat
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
RUNTIME = Path.home() / "Library/Application Support/OLDAP/local-jena"
PENDING = RUNTIME / "services-update-pending.json"
LAST = RUNTIME / "services-update-last.json"


def private_write(path: Path, value: dict) -> None:
    """Replace a private JSON record durably; never follow a symlink destination."""
    if path.is_symlink():
        raise ValueError("Refusing a symlink journal.")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        os.fchmod(stream.fileno(), 0o600)
        stream.write((json.dumps(value, indent=2) + "\n").encode())
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def private_read(path: Path) -> dict:
    """Read owner-only recovery state, not arbitrary public JSON."""
    info = path.lstat()
    if (
        path.is_symlink()
        or not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise ValueError("Recovery state must be an owner-only regular file.")
    return json.loads(path.read_text())


def resolve_path(value: str, base: Path) -> str:
    """Resolve explicit selection paths without changing files or using a shell."""
    path = Path(value).expanduser()
    return str((path if path.is_absolute() else base / path).resolve())


def read_selection(path: Path) -> dict:
    """Load reviewed artifacts; intentionally do not discover mutable latest tags."""
    data = json.loads(path.read_text())
    if set(data) != {"version", "native", "media"} or data["version"] != 1:
        raise ValueError("Unsupported local service selection.")
    if set(data["native"]) != {"distribution", "manifest"}:
        raise ValueError("Expected explicit Jena distribution and manifest.")
    for key in ("distribution", "manifest"):
        data["native"][key] = resolve_path(data["native"][key], path.parent)
    data["media"]["root"] = resolve_path(data["media"]["root"], path.parent)
    data["media"]["helper"]["receipt"] = resolve_path(
        data["media"]["helper"]["receipt"], path.parent
    )
    data["media"]["sipi"]["policy"] = resolve_path(
        data["media"]["sipi"]["policy"], path.parent
    )
    return data


@contextmanager
def lifecycle_lock():
    """Serialize with existing start/stop/restart; never wait on another operator."""
    if not RUNTIME.is_dir():
        raise ValueError("The native OLDAP installation is required.")
    path = RUNTIME / "development-control.lock"
    if path.is_symlink():
        raise ValueError("Symlink lifecycle lock refused.")
    with path.open("a+") as stream:
        os.chmod(path, 0o600)
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def inspect(environment: Path, selection: dict):
    """Collect private snapshots and a safe human-readable plan."""
    import local_services_native as native
    import local_services_media as media

    previous = private_read(LAST) if LAST.exists() else {}
    n = native.inspect_native(
        ROOT,
        environment,
        Path(selection["native"]["distribution"]),
        Path(selection["native"]["manifest"]),
    )
    m = media.inspect_media(Path(selection["media"]["root"]), selection["media"])
    native_changed = not native.native_matches(n, previous.get("native"))
    report = {
        "native": n["report"],
        "native_update_needed": native_changed,
        "media": m["report"],
        "media_update_needed": m["changed"],
        "status": "planned" if native_changed or m["changed"] else "unchanged",
    }
    return n, m, report


def recover(record: dict) -> None:
    """Restore code/dependency selections after failure, never restore datasets.

    Media must drain before native rollback, then resume only after native health.
    Component journals are authoritative after interruption between controller steps.
    """
    import local_services_native as native
    import local_services_media as media

    transaction = Path(record["transaction"])
    m = private_read(transaction / "media-state.json")
    npath = transaction / "native-state.json"
    n = private_read(npath) if npath.exists() else None
    if n is not None:
        native.resolve_native_authorization(n)
    # Native arming/stop may have failed before media stop, so inspect/journals decide
    # what is safe to drain; no running TDB process is ever force-killed.
    media.stop_media(m)
    if n is not None:
        native.rollback_native(n)
    media.rollback_media(m)
    record["status"] = "rolled-back"
    private_write(transaction / "result.json", record)
    previous = record.get("previous_success")
    if previous is None:
        LAST.unlink(missing_ok=True)
    else:
        private_write(LAST, previous)
    PENDING.unlink()


def update(environment: Path, selection: dict) -> dict:
    """Prepare all candidates before closing ingress, then switch or roll back."""
    import local_services_native as native
    import local_services_media as media

    n, m, report = inspect(environment, selection)
    print(json.dumps(report, indent=2), flush=True)
    if report["status"] == "unchanged":
        return report
    parent = RUNTIME / "service-updates"
    parent.mkdir(mode=0o700, exist_ok=True)
    transaction = Path(
        tempfile.mkdtemp(
            prefix=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-"), dir=parent
        )
    )
    os.chmod(transaction, 0o700)
    print(
        "Preparing candidates; services remain running. Private receipt: "
        + str(transaction),
        flush=True,
    )
    prepared_n = (
        native.prepare_native(n, transaction)
        if report["native_update_needed"]
        else None
    )
    prepared_m = media.prepare_media(m, transaction)
    record = {
        "version": 1,
        "transaction": str(transaction),
        "status": "prepared",
        "recovery_python": (
            str(Path(prepared_n["candidate"]) / "bin/python")
            if prepared_n
            else str(Path(sys.prefix) / "bin/python")
        ),
        "environment": str(environment),
        "selection": selection,
        "previous_success": private_read(LAST) if LAST.exists() else None,
    }
    private_write(PENDING, record)
    try:
        if prepared_n is not None:
            native.arm_native_stop(prepared_n)
        media.stop_media(prepared_m)
        if prepared_n is not None:
            native.stop_native(prepared_n)
            native.activate_native(prepared_n)
        media.activate_media(prepared_m)
        if prepared_n is not None:
            native.start_native(prepared_n)
        media.start_media(prepared_m)
        # Reinspect actual installed state; persist a baseline for future no-op plans.
        after_n, after_m, _ = inspect(environment, selection)
        if after_m["changed"]:
            raise RuntimeError("Media selection did not converge.")
        if after_n["signature"] != n["signature"] or not native.native_matches(
            after_n, after_n
        ):
            raise RuntimeError(
                "Native runtime did not converge or source inputs changed."
            )
        receipt = {
            "version": 1,
            "status": "updated",
            "transaction": str(transaction),
            "native": after_n,
            "media": after_m,
        }
        private_write(LAST, receipt)
        private_write(transaction / "result.json", receipt)
        PENDING.unlink()
        return {
            "status": "updated",
            "receipt": str(transaction),
            "native": after_n["report"],
            "media": after_m["report"],
        }
    except BaseException as error:
        if getattr(error, "no_runtime_changes", False):
            record["status"] = "cancelled-before-stop"
            private_write(transaction / "result.json", record)
            PENDING.unlink()
            raise
        print(
            "Update did not complete. Restoring previous service selections...",
            flush=True,
        )
        try:
            recover(record)
        except BaseException:
            print(
                "Rollback needs attention. Run make services-rollback; private state retained: "
                + str(transaction),
                flush=True,
            )
        raise


def bootstrap_recovery() -> None:
    """Use the immutable prepared interpreter even if .venv swapping was interrupted."""
    if not PENDING.exists():
        return
    record = private_read(PENDING)
    python = Path(record["recovery_python"])
    # sys.executable.resolve() follows Python's executable symlink, losing the venv;
    # sys.prefix is the authoritative environment identity instead.
    expected_prefix = python.parent.parent
    if Path(sys.prefix).resolve() != expected_prefix.resolve():
        if not python.is_file() or expected_prefix.is_symlink():
            raise ValueError("Prepared recovery interpreter is unavailable.")
        os.execv(
            str(python), [str(python), str(Path(__file__).resolve()), *sys.argv[1:]]
        )


def main() -> int:
    """CLI entry point; plan does not download, install or restart anything."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "update", "rollback"))
    parser.add_argument("--environment", type=Path, default=ROOT / ".env.local")
    parser.add_argument("--selection", type=Path, default=ROOT / "local-services.json")
    args = parser.parse_args()
    try:
        if sys.platform != "darwin":
            raise ValueError(
                "This updater is for the existing native macOS installation."
            )
        if args.action == "rollback":
            bootstrap_recovery()
        with lifecycle_lock():
            if (RUNTIME / "development-state.json").exists():
                raise ValueError(
                    "Finish make services-start before updating or rolling back."
                )
            if args.action == "rollback":
                if not PENDING.exists():
                    raise ValueError("No interrupted service update exists.")
                recover(private_read(PENDING))
                print("Previous service selections restored.")
                return 0
            if PENDING.exists():
                raise ValueError(
                    "An interrupted update exists; use make services-rollback first."
                )
            selection = read_selection(args.selection.resolve())
            environment = args.environment.resolve()
            result = (
                inspect(environment, selection)[2]
                if args.action == "plan"
                else update(environment, selection)
            )
            print(json.dumps(result, indent=2))
        return 0
    except (Exception, KeyboardInterrupt) as error:
        # Component wrappers sanitize subprocess failures; never dump stderr/env.
        if isinstance(error, subprocess.SubprocessError):
            print(
                "Local update command failed; inspect its private receipt.",
                file=sys.stderr,
            )
        else:
            print(
                str(error) or "Interrupted; inspect the pending update state.",
                file=sys.stderr,
            )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
