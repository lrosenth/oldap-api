"""Native updater rollback/selection checks use disposable files and mocked services."""

import base64
import json
from pathlib import Path
import plistlib
from unittest.mock import Mock

import pytest

import local_services_native as native


@pytest.fixture
def state(tmp_path, monkeypatch):
    root = tmp_path / "api"
    root.mkdir()
    old = root / ".venv"
    old.mkdir()
    (old / "old-marker").write_text("existing environment")
    tx = tmp_path / "transaction"
    tx.mkdir()
    candidate = tx / "python"
    candidate.mkdir()
    plist = tmp_path / "org.oldap.jena.plist"
    before = plistlib.dumps(
        {
            "ProgramArguments": ["/old/service/start", "/private/service.properties"],
            "EnvironmentVariables": {
                "JAVA_HOME": "/jdk",
                "PRIVATE_SETTING": "preserved",
            },
        }
    )
    after = plistlib.loads(before)
    after["ProgramArguments"][0] = str(tx / "jena/start")
    plist.write_bytes(before)
    data = {
        "version": 1,
        "transaction": str(tx),
        "phase": "prepared",
        "candidate": str(candidate),
        "java": str(tx / "jena"),
        "venv_backup": str(tx / "previous-python"),
        "previous_venv": {"kind": "directory"},
        "plist_before": base64.b64encode(before).decode(),
        "plist_after": base64.b64encode(plistlib.dumps(after)).decode(),
        "snapshot": {
            "root": str(root),
            "jena_plist": str(plist),
            "manifest": {},
            "labels": list(native.NATIVE_LABELS),
        },
    }
    monkeypatch.setattr(native, "_validate_inputs", Mock())
    monkeypatch.setattr(native, "_verifier", Mock(return_value=Mock()))
    monkeypatch.setattr(native.services, "job", Mock(return_value=None))
    monkeypatch.setattr(native, "_stop_safely", Mock())
    monkeypatch.setattr(native, "_sentinel", Mock(return_value=False))
    monkeypatch.setattr(native.services, "start_agent", Mock())
    monkeypatch.setattr(native.services, "wait_ready", Mock())
    return data


def test_activation_and_rollback_preserve_environment_properties_and_candidate_path(
    state,
):
    root = Path(state["snapshot"]["root"])
    plist = Path(state["snapshot"]["jena_plist"])
    original = plist.read_bytes()
    native.activate_native(state)
    assert (root / ".venv").is_symlink()
    assert (root / ".venv").resolve() == Path(state["candidate"])
    assert (
        Path(state["venv_backup"]) / "old-marker"
    ).read_text() == "existing environment"
    selected = plistlib.loads(plist.read_bytes())
    assert (
        selected["EnvironmentVariables"]
        == plistlib.loads(original)["EnvironmentVariables"]
    )
    assert selected["ProgramArguments"][1] == "/private/service.properties"
    native.rollback_native(state)
    assert not (root / ".venv").is_symlink()
    assert (root / ".venv/old-marker").read_text() == "existing environment"
    assert plist.read_bytes() == original
    assert Path(state["candidate"]).is_dir()
    assert state["phase"] == "rolled-back"
    # Repeating recovery does not delete the restored environment.
    native.rollback_native(state)
    assert (root / ".venv/old-marker").is_file()


def test_interruption_after_directory_move_is_recoverable(state, monkeypatch):
    root = Path(state["snapshot"]["root"])
    replace = native.os.replace

    def interrupt(source, destination):
        if Path(destination) == root / ".venv":
            raise RuntimeError("injected interruption after backup")
        return replace(source, destination)

    monkeypatch.setattr(native.os, "replace", interrupt)
    with pytest.raises(RuntimeError, match="injected interruption"):
        native.activate_native(state)
    saved = json.loads((Path(state["transaction"]) / "native-state.json").read_text())
    assert saved["phase"] == "selecting-python"
    assert not (root / ".venv").exists()
    monkeypatch.setattr(native.os, "replace", replace)
    native.rollback_native(saved)
    assert (root / ".venv/old-marker").is_file()
    assert not (root / ".venv.update-link").is_symlink()


def test_previous_symlink_restored_without_moving_its_target(state):
    root = Path(state["snapshot"]["root"])
    original = root / "old-python"
    (root / ".venv").rename(original)
    (root / ".venv").symlink_to("old-python", target_is_directory=True)
    state["previous_venv"] = {"kind": "symlink", "target": "old-python"}
    native.activate_native(state)
    native.rollback_native(state)
    assert native.os.readlink(root / ".venv") == "old-python"
    assert (original / "old-marker").is_file()


def test_external_selection_is_not_overwritten_by_rollback(state):
    native.activate_native(state)
    venv = Path(state["snapshot"]["root"]) / ".venv"
    venv.unlink()
    venv.symlink_to("/some/other/environment")
    with pytest.raises(ValueError, match="changed externally"):
        native.rollback_native(state)
    assert native.os.readlink(venv) == "/some/other/environment"


def test_native_drain_and_start_order_excludes_redis(state):
    native.stop_native(state)
    assert [call.args[0] for call in native._stop_safely.call_args_list] == [
        "org.oldap.api",
        "org.oldap.jena",
        "org.oldap.jena-identity",
    ]
    native.start_native(state)
    assert [
        call.args[0] for call in native.services.start_agent.call_args_list
    ] == list(native.NATIVE_LABELS)


def test_failed_stop_never_activates_or_restarts(state, monkeypatch):
    monkeypatch.setattr(
        native, "_stop_safely", Mock(side_effect=TimeoutError("still draining"))
    )
    with pytest.raises(TimeoutError):
        native.stop_native(state)
    assert state["phase"] == "stopping"
    assert not (Path(state["snapshot"]["root"]) / ".venv").is_symlink()
    native.services.start_agent.assert_not_called()


def test_changed_source_rejected_before_selection(state, monkeypatch):
    monkeypatch.setattr(
        native, "_validate_inputs", Mock(side_effect=ValueError("changed source"))
    )
    with pytest.raises(ValueError, match="changed source"):
        native.activate_native(state)
    assert (Path(state["snapshot"]["root"]) / ".venv/old-marker").is_file()


def test_preparation_only_rollback_does_not_touch_running_services(state):
    native.rollback_native(state)
    native._stop_safely.assert_not_called()
    native.services.start_agent.assert_not_called()


def test_running_jobs_refuse_selection(state):
    native.services.job.return_value = "running"
    with pytest.raises(RuntimeError, match="must be stopped"):
        native.activate_native(state)
    assert (Path(state["snapshot"]["root"]) / ".venv/old-marker").is_file()


def test_native_matches_requires_health_version_and_verified_artifact(monkeypatch):
    snapshot = {
        "signature": "same",
        "environment_inventory": "packages",
        "api_version": "1.2.6",
        "library_version": "1.2.5",
        "root": "/checkout",
        "current_distribution": "/artifact",
        "manifest": {},
        "report": {"api": {"running": "v1.2.6"}, "library": {"installed": "1.2.5"}},
    }
    verifier = Mock()
    monkeypatch.setattr(native, "_verifier", Mock(return_value=verifier))
    assert native.native_matches(
        snapshot, {"signature": "same", "environment_inventory": "packages"}
    )
    assert not native.native_matches(snapshot, {"signature": "old"})
    assert not native.native_matches(
        snapshot, {"signature": "same", "environment_inventory": "drifted"}
    )
    verifier.verify.side_effect = ValueError("artifact changed")
    assert not native.native_matches(
        snapshot, {"signature": "same", "environment_inventory": "packages"}
    )


def test_admin_arming_bundles_fixed_labels_without_credentials(state, monkeypatch):
    native.services.job.return_value = "pid = 42"
    run = Mock(return_value="")
    monkeypatch.setattr(native, "_authorize_native_stop", run)
    native.arm_native_stop(state)
    commands = " && ".join(run.call_args.args[1])
    assert commands.count("/bin/launchctl debug") == 3
    assert commands.count("--program /bin/sleep -- 86400") == 3
    assert "-- /bin/sleep" not in commands
    assert state["armed_labels"] == list(native.NATIVE_LABELS)
    native._stop_safely.assert_not_called()


def test_failed_admin_authorization_retains_arming_journal_without_stopping(
    state, monkeypatch
):
    native.services.job.return_value = "pid = 42"
    monkeypatch.setattr(
        native, "_authorize_native_stop", Mock(side_effect=RuntimeError("authorization cancelled"))
    )
    with pytest.raises(RuntimeError):
        native.arm_native_stop(state)
    saved = json.loads((Path(state["transaction"]) / "native-state.json").read_text())
    assert saved["phase"] == "arming"
    native._stop_safely.assert_not_called()


def test_live_unarmed_jobs_cannot_be_stopped(state):
    native.services.job.return_value = "pid = 42"
    with pytest.raises(ValueError, match="next-spawn protection"):
        native.stop_native(state)
    native._stop_safely.assert_not_called()


def test_graceful_stop_allows_only_verified_benign_respawn(monkeypatch):
    job = Mock(side_effect=["pid = 42", "pid = 43", None])
    command = Mock()
    monkeypatch.setattr(native.services, "job", job)
    monkeypatch.setattr(native.services, "command", command)
    monkeypatch.setattr(native, "_sentinel", lambda pid: pid == 43)
    queue = Mock()
    queue.control.side_effect = [[], [object()]]
    monkeypatch.setattr(native.select, "kqueue", Mock(return_value=queue))
    kill = Mock()
    monkeypatch.setattr(native.os, "kill", kill)
    native._stop_safely("org.oldap.jena")
    kill.assert_called_once_with(42, native.signal.SIGTERM)
    assert command.call_args.args[1] == "bootout"
    queue.close.assert_called_once_with()


def test_graceful_timeout_never_boots_out_or_force_kills(monkeypatch):
    monkeypatch.setattr(native.services, "job", Mock(return_value="pid = 42"))
    command = Mock()
    monkeypatch.setattr(native.services, "command", command)
    monkeypatch.setattr(native, "_sentinel", lambda pid: False)
    queue = Mock()
    queue.control.return_value = []
    monkeypatch.setattr(native.select, "kqueue", Mock(return_value=queue))
    monkeypatch.setattr(native.time, "monotonic", Mock(side_effect=[0, 200]))
    kill = Mock()
    monkeypatch.setattr(native.os, "kill", kill)
    with pytest.raises(TimeoutError, match="still pending"):
        native._stop_safely("org.oldap.jena")
    kill.assert_called_once_with(42, native.signal.SIGTERM)
    assert not any(call.args[1] == "bootout" for call in command.call_args_list)
    queue.close.assert_called_once_with()


def test_unexpected_respawn_is_not_booted_out(monkeypatch):
    monkeypatch.setattr(
        native.services, "job", Mock(side_effect=["pid = 42", "pid = 99"])
    )
    command = Mock()
    monkeypatch.setattr(native.services, "command", command)
    monkeypatch.setattr(native, "_sentinel", lambda pid: False)
    queue = Mock()
    queue.control.side_effect = [[], [object()]]
    monkeypatch.setattr(native.select, "kqueue", Mock(return_value=queue))
    monkeypatch.setattr(native.os, "kill", Mock())
    with pytest.raises(RuntimeError, match="Unexpected native respawn"):
        native._stop_safely("org.oldap.jena")
    assert not any(call.args[1] == "bootout" for call in command.call_args_list)
    queue.close.assert_called_once_with()


def test_initial_dialog_cancel_is_side_effect_free_and_journal_returns_prepared(
    state, monkeypatch
):
    native.services.job.return_value = "pid = 42"
    run = Mock(side_effect=native.NativeAuthorizationCancelled("cancelled"))
    monkeypatch.setattr(native, "_authorize_native_stop", run)
    with pytest.raises(native.NativeAuthorizationCancelled) as error:
        native.arm_native_stop(state)
    assert error.value.no_runtime_changes is True
    assert run.call_args.kwargs["cancellation_is_safe"] is True
    saved = json.loads((Path(state["transaction"]) / "native-state.json").read_text())
    assert saved["phase"] == "prepared"
    assert saved["arm_requested"] == saved["armed_labels"] == []
    native._stop_safely.assert_not_called()


def test_rearming_existing_update_never_classifies_cancel_as_no_changes(
    state, monkeypatch
):
    state["phase"] = "started"
    native.services.job.return_value = "pid = 42"
    run = Mock(side_effect=RuntimeError("cancelled rollback authentication"))
    monkeypatch.setattr(native, "_authorize_native_stop", run)
    with pytest.raises(RuntimeError):
        native.arm_native_stop(state)
    assert run.call_args.kwargs["cancellation_is_safe"] is False
    assert state["phase"] == "arming"


def test_only_explicit_initial_osascript_cancellation_gets_safe_exception(monkeypatch):
    result = Mock(
        returncode=1, stdout="", stderr="execution error: User canceled. (-128)"
    )
    monkeypatch.setattr(native.subprocess, "run", Mock(return_value=result))
    with pytest.raises(native.NativeAuthorizationCancelled):
        native._run(["osascript"], cancellation_is_safe=True)
    with pytest.raises(RuntimeError) as error:
        native._run(["osascript"], cancellation_is_safe=False)
    assert not isinstance(error.value, native.NativeAuthorizationCancelled)
    result.stderr = "some shell command failed (1)"
    with pytest.raises(RuntimeError) as error:
        native._run(["osascript"], cancellation_is_safe=True)
    assert not isinstance(error.value, native.NativeAuthorizationCancelled)


def test_pending_override_is_reused_after_interrupted_authorization(state, monkeypatch):
    native.services.job.return_value = (
        "pid = 42\n\t\t+ /bin/sleep\n"
        "\tcontroller-supplied arguments = {\n\t\t/bin/sleep\n\t\t86400\n\t}"
    )
    run = Mock()
    monkeypatch.setattr(native, "_authorize_native_stop", run)
    native.arm_native_stop(state)
    run.assert_not_called()
    assert state["armed_labels"] == list(native.NATIVE_LABELS)


def test_real_kqueue_resource_can_be_closed():
    with native.closing(native.select.kqueue()) as queue:
        assert queue.fileno() >= 0
    assert queue.closed


def test_console_is_excluded_from_privileged_arming(state, monkeypatch):
    state["snapshot"]["labels"].append(native.services.CONSOLE_LABEL)
    native.services.job.return_value = "pid = 42"
    monkeypatch.setattr(native, "_sentinel", lambda pid: False)
    run = Mock(return_value="")
    monkeypatch.setattr(native, "_authorize_native_stop", run)
    native.arm_native_stop(state)
    script = " && ".join(run.call_args.args[1])
    assert native.services.CONSOLE_LABEL not in script
    assert state["armed_labels"] == list(native.NATIVE_LABELS)
    native.stop_native(state)
    assert native._stop_safely.call_args_list[0].args == (
        native.services.CONSOLE_LABEL,
    )


def test_console_uses_ordinary_stop_without_debug_or_process_signals(monkeypatch):
    stop = Mock()
    command = Mock()
    kill = Mock()
    monkeypatch.setattr(native.services, "stop_agent", stop)
    monkeypatch.setattr(native.services, "command", command)
    monkeypatch.setattr(native.os, "kill", kill)
    native._stop_safely(native.services.CONSOLE_LABEL)
    stop.assert_called_once_with(native.services.CONSOLE_LABEL)
    command.assert_not_called()
    kill.assert_not_called()


@pytest.mark.parametrize("failure_at", ["registration", "signal"])
@pytest.mark.parametrize("refreshed", [None, "state = waiting", "pid = 43"])
def test_original_exit_race_refreshes_job_before_optional_bootout(
    monkeypatch, failure_at, refreshed
):
    jobs = ["pid = 42", refreshed] + ([None] if refreshed is not None else [])
    monkeypatch.setattr(native.services, "job", Mock(side_effect=jobs))
    command = Mock()
    monkeypatch.setattr(native.services, "command", command)
    monkeypatch.setattr(native, "_sentinel", lambda pid: pid == 43)
    queue = Mock()
    queue.control.side_effect = (
        OSError(native.errno.ESRCH, "process exited")
        if failure_at == "registration"
        else None
    )
    queue.control.return_value = []
    monkeypatch.setattr(native.select, "kqueue", Mock(return_value=queue))
    kill = Mock(side_effect=OSError(native.errno.ESRCH, "process exited"))
    monkeypatch.setattr(native.os, "kill", kill)
    native._stop_safely("org.oldap.jena")
    queue.close.assert_called_once_with()
    assert queue.control.call_count == 1
    if failure_at == "registration":
        kill.assert_not_called()
    else:
        kill.assert_called_once_with(42, native.signal.SIGTERM)
    assert any(call.args[1] == "bootout" for call in command.call_args_list) == (
        refreshed is not None
    )


@pytest.mark.parametrize("new_pid", [42, 99])
def test_exit_race_refuses_unverified_refreshed_pid(monkeypatch, new_pid):
    monkeypatch.setattr(
        native.services, "job", Mock(side_effect=["pid = 42", f"pid = {new_pid}"])
    )
    command = Mock()
    monkeypatch.setattr(native.services, "command", command)
    monkeypatch.setattr(native, "_sentinel", lambda pid: False)
    queue = Mock()
    queue.control.side_effect = OSError(native.errno.ESRCH, "process exited")
    monkeypatch.setattr(native.select, "kqueue", Mock(return_value=queue))
    kill = Mock()
    monkeypatch.setattr(native.os, "kill", kill)
    with pytest.raises(RuntimeError, match="Unexpected native respawn"):
        native._stop_safely("org.oldap.jena")
    assert not any(call.args[1] == "bootout" for call in command.call_args_list)
    kill.assert_not_called()
    queue.close.assert_called_once_with()


def test_non_esrch_registration_error_is_not_treated_as_exit(monkeypatch):
    monkeypatch.setattr(native.services, "job", Mock(return_value="pid = 42"))
    command = Mock()
    monkeypatch.setattr(native.services, "command", command)
    monkeypatch.setattr(native, "_sentinel", lambda pid: False)
    queue = Mock()
    queue.control.side_effect = PermissionError(native.errno.EPERM, "not permitted")
    monkeypatch.setattr(native.select, "kqueue", Mock(return_value=queue))
    with pytest.raises(PermissionError):
        native._stop_safely("org.oldap.jena")
    assert not any(call.args[1] == "bootout" for call in command.call_args_list)
    queue.close.assert_called_once_with()


def test_disappeared_ps_process_is_not_a_verified_sentinel(monkeypatch):
    monkeypatch.setattr(
        native.services,
        "command",
        Mock(side_effect=native.subprocess.CalledProcessError(1, ["ps"], output="")),
    )
    assert native._sentinel(42) is False


@pytest.fixture
def authorization_process(state, monkeypatch):
    """Simulate shell acknowledgement separately from macOS process teardown."""
    process = Mock(pid=12345)
    process.poll.return_value = None
    process.wait.side_effect = AssertionError("Unbounded process wait forbidden")
    process.communicate.side_effect = AssertionError("Pipe drain forbidden")
    process.kill.side_effect = AssertionError("Process kills forbidden")
    monkeypatch.setattr(native.secrets, "token_hex", lambda size: "test-completion-token")
    monkeypatch.setattr(native.time, "sleep", lambda seconds: None)
    popen = Mock(return_value=process)
    monkeypatch.setattr(native.subprocess, "Popen", popen)
    return process, popen


def acknowledge(state):
    Path(state["authorization_attempt"], "completed").write_text("test-completion-token:0")


def authorize(state, **kwargs):
    state["arm_requested"] = list(native.NATIVE_LABELS)
    native._authorize_native_stop(
        state, ["/bin/launchctl debug gui/501/org.oldap.api --program /bin/sleep -- 86400"],
        list(native.NATIVE_LABELS), cancellation_is_safe=True, **kwargs,
    )


def test_acknowledged_complete_overrides_allow_hanging_osascript_exit(state, monkeypatch, authorization_process):
    process, popen = authorization_process
    def launch(*args, **kwargs):
        acknowledge(state)
        return process
    popen.side_effect = launch
    monkeypatch.setattr(native, "_protected_native_job", lambda label: True)
    authorize(state)
    assert state["authorization_exit_status"] == 0
    assert state["authorization_pending"] is False
    process.wait.assert_not_called()
    process.poll.assert_not_called()
    argv = popen.call_args.args[0]
    assert argv[:2] == ["/usr/bin/osascript", "-e"]
    script = json.loads(argv[2].removeprefix("do shell script ").removesuffix(" with administrator privileges"))
    assert script.endswith(" > " + native.shlex.quote(str(Path(state["authorization_attempt"], "completed"))) + '; exit "$status"')
    assert script.count("printf '%s:%s'") == 1
    assert Path(state["authorization_attempt"]).stat().st_mode & 0o777 == 0o700
    assert Path(state["authorization_attempt"], "completed").stat().st_mode & 0o777 == 0o600


def test_acknowledgement_without_complete_overrides_fails(state, monkeypatch, authorization_process):
    process, popen = authorization_process
    popen.side_effect = lambda *args, **kwargs: (acknowledge(state), process)[1]
    monkeypatch.setattr(native, "_protected_native_job", lambda label: label == native.NATIVE_LABELS[0])
    with pytest.raises(RuntimeError, match="without all exact"):
        authorize(state)
    assert state["phase"] == "arming"
    assert state["authorization_pending"] is True


def test_overrides_without_acknowledgement_time_out_and_block_recovery(state, monkeypatch, authorization_process):
    monkeypatch.setattr(native, "_protected_native_job", lambda label: True)
    with pytest.raises(RuntimeError, match="unresolved"):
        authorize(state, timeout=0)
    assert state["authorization_pending"] is True
    with pytest.raises(RuntimeError, match="previous administrator"):
        native.arm_native_stop(state)
    assert authorization_process[1].call_count == 1
    native._stop_safely.assert_not_called()


def test_clean_process_exit_without_acknowledgement_is_not_success(state, authorization_process):
    authorization_process[0].poll.return_value = 0
    with pytest.raises(RuntimeError, match="did not acknowledge"):
        authorize(state)
    assert state["authorization_pending"] is True


def test_confirmed_initial_cancel_is_safe_only_without_partial_overrides(state, monkeypatch, authorization_process):
    process, popen = authorization_process
    process.poll.return_value = 1
    def launch(*args, **kwargs):
        Path(state["authorization_attempt"], "output.log").write_text("User canceled. (-128)")
        return process
    popen.side_effect = launch
    monkeypatch.setattr(native, "_protected_native_job", lambda label: False)
    with pytest.raises(native.NativeAuthorizationCancelled):
        authorize(state)
    monkeypatch.setattr(native, "_protected_native_job", lambda label: label == native.NATIVE_LABELS[0])
    with pytest.raises(RuntimeError) as error:
        authorize(state)
    assert not isinstance(error.value, native.NativeAuthorizationCancelled)


def test_late_acknowledgement_resolves_pending_through_recovery_guard(state, monkeypatch, authorization_process):
    monkeypatch.setattr(native, "_protected_native_job", lambda label: True)
    with pytest.raises(RuntimeError, match="unresolved"):
        authorize(state, timeout=0)
    acknowledge(state)
    native.resolve_native_authorization(state)
    assert state["authorization_pending"] is False
    assert state["authorization_exit_status"] == 0


def test_shell_failure_receipt_proves_no_late_mutation(state, authorization_process):
    process, popen = authorization_process
    def launch(*args, **kwargs):
        Path(state["authorization_attempt"], "completed").write_text("test-completion-token:1")
        return process
    popen.side_effect = launch
    with pytest.raises(RuntimeError, match="shell reported failure"):
        authorize(state)
    assert state["authorization_pending"] is False
    assert state["authorization_exit_status"] == 1


@pytest.mark.parametrize("command,expected_status", [("true", 0), ("false", 1)])
def test_actual_terminal_shell_receipt_preserves_private_user_owned_file(state, monkeypatch, command, expected_status):
    """Execute only a disposable shell, never osascript, launchctl or services."""
    real_popen = native.subprocess.Popen
    def launch(argv, **kwargs):
        shell = json.loads(argv[2].removeprefix("do shell script ").removesuffix(" with administrator privileges"))
        return real_popen(["/bin/sh", "-c", shell], **kwargs)
    monkeypatch.setattr(native.subprocess, "Popen", launch)
    monkeypatch.setattr(native, "_protected_native_job", lambda label: True)
    state["arm_requested"] = list(native.NATIVE_LABELS)
    if expected_status:
        with pytest.raises(RuntimeError, match="shell reported failure"):
            native._authorize_native_stop(state, [command], list(native.NATIVE_LABELS), cancellation_is_safe=False)
    else:
        native._authorize_native_stop(state, [command], list(native.NATIVE_LABELS), cancellation_is_safe=False)
    receipt = Path(state["authorization_attempt"], "completed")
    assert receipt.stat().st_uid == native.os.getuid()
    assert receipt.stat().st_mode & 0o777 == 0o600
    assert receipt.read_text() == state["authorization_token"] + ":" + str(expected_status)


def test_wrong_attempt_receipt_cannot_release_pending(state, monkeypatch, authorization_process):
    process, popen = authorization_process
    def launch(*args, **kwargs):
        Path(state["authorization_attempt"], "completed").write_text("stale-token:0")
        return process
    popen.side_effect = launch
    monkeypatch.setattr(native, "_protected_native_job", lambda label: True)
    with pytest.raises(RuntimeError, match="unresolved"):
        authorize(state, timeout=0)
    assert state["authorization_pending"] is True
