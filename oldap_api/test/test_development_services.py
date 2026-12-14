"""Music/development transitions preserve writer safety and exact resume state."""

from unittest.mock import Mock, patch

import pytest

import development_services as services
from oldaplib.src.mutation_gate import MutationGateUnavailable


def test_busy_writer_cannot_stop_any_service_or_save_state():
    with (
        patch.object(
            services, "mutation_gate", side_effect=MutationGateUnavailable("busy")
        ),
        patch.object(services, "stop_agent") as stop,
        patch.object(services, "command") as run,
        patch.object(services, "save_state") as save,
    ):
        with pytest.raises(MutationGateUnavailable):
            services.stop_services(Mock(), {})
    stop.assert_not_called()
    run.assert_not_called()
    save.assert_not_called()


def test_backends_must_remain_stopped_before_stores_stop():
    state = {"phase": "backends-stopped", "containers": []}
    with (
        patch.object(services, "job", return_value="unexpected restarted API"),
        patch.object(services, "stop_agent") as stop,
    ):
        with pytest.raises(RuntimeError):
            services.stop_services(Mock(), state)
    stop.assert_not_called()


def test_completed_stop_is_idempotent_but_detects_external_restart():
    state = {"phase": "stopped", "containers": []}
    with (
        patch.object(services, "job", return_value=None),
        patch.object(services, "docker_status", return_value="stopped"),
        patch.object(services, "command") as run,
    ):
        assert services.stop_services(Mock(), state) == state
        run.assert_not_called()
    with patch.object(services, "job", return_value="external restart"):
        with pytest.raises(RuntimeError):
            services.stop_services(Mock(), state)


def test_failed_container_restore_keeps_resume_file(tmp_path):
    path = tmp_path / "development-state.json"
    path.write_text("saved resume state")
    state = {"containers": [{"id": "a" * 64}]}
    with (
        patch.object(services, "LOCAL", tmp_path),
        patch.object(services, "start_agent"),
        patch.object(services, "wait_ready"),
        patch.object(services, "docker_status", return_value="running"),
        patch.object(
            services, "command", side_effect=RuntimeError("missing exact container")
        ),
    ):
        with pytest.raises(RuntimeError):
            services.start_services(Mock(), state)
    assert path.read_text() == "saved resume state"


def test_stopped_desktop_does_not_wait_for_dead_status_rpc():
    with patch.object(
        services,
        "command",
        return_value="/Library/PrivilegedHelperTools/com.docker.vmnetd\n",
    ) as run:
        assert services.docker_status() == "stopped"
        run.assert_called_once_with("/bin/ps", "-axo", "comm=")


def test_container_commands_pin_the_local_desktop_socket():
    with patch.object(services.subprocess, "run", return_value=Mock(stdout="")) as run:
        services.command("docker", "ps")
        argv = run.call_args.args[0]
        assert argv[:2] == ("docker", "--host")
        assert argv[2].endswith("/.docker/run/docker.sock")
        assert argv[3] == "ps"


def test_no_saved_container_survives_warns_without_starting_replacements(tmp_path, capsys):
    path = tmp_path / "development-state.json"
    path.write_text("saved resume state")
    state = {"containers": [{"id": "a" * 64, "name": "oldap-mediahelper"}]}
    with (
        patch.object(services, "LOCAL", tmp_path),
        patch.object(services, "start_agent"),
        patch.object(services, "wait_ready"),
        patch.object(services, "docker_status", return_value="running"),
        patch.object(services, "command", return_value="b" * 64 + "\n") as run,
    ):
        services.start_services(Mock(), state)
    assert not path.exists()
    assert 'Warning: skipping missing Docker containers: "oldap-mediahelper" (aaaaaaaaaaaa)' in capsys.readouterr().err
    run.assert_called_once_with(
        "docker", "ps", "-a", "--no-trunc", "--format", "{{.ID}}"
    )


def test_exact_container_restore_clears_resume_file_only_after_running(tmp_path):
    path = tmp_path / "development-state.json"
    path.write_text("saved resume state")
    state = {"containers": [{"id": "a" * 64, "name": "worker"}]}
    with (
        patch.object(services, "LOCAL", tmp_path),
        patch.object(services, "start_agent"),
        patch.object(services, "wait_ready"),
        patch.object(services, "docker_status", return_value="running"),
        patch.object(
            services,
            "command",
            side_effect=["a" * 64 + "\n", "", '{"Running": true}\n'],
        ) as run,
    ):
        services.start_services(Mock(), state)
    assert not path.exists()
    assert run.call_args_list[1].args == ("docker", "start", "a" * 64)


def test_jena_skips_missing_ids_and_starts_remaining_containers(tmp_path, capsys):
    saved = tmp_path / "development-state.json"
    saved.write_text("saved resume state")
    containers = [
        {"id": "a" * 64, "name": "temporary"},
        {"id": "b" * 64, "name": "worker"},
        {"id": "c" * 64, "name": "proxy"},
    ]
    with (
        patch.object(services, "LOCAL", tmp_path),
        patch.object(services, "start_agent"),
        patch.object(services, "wait_ready"),
        patch.object(services.Redis, "from_url"),
        patch.object(services, "docker_status", return_value="running"),
        patch.object(
            services, "command",
            side_effect=["\n".join(c * 64 for c in "bcd"), "", '{"Running": true}\n' * 2],
        ) as run,
    ):
        services.jena_start(
            {"OLDAP_STAGING_LOCK_REDIS_URL": "redis://localhost:6381/1"},
            {"containers": containers},
        )
    assert run.call_args_list[1].args == ("docker", "start", "b" * 64, "c" * 64)
    assert '"temporary" (aaaaaaaaaaaa)' in capsys.readouterr().err
    assert not saved.exists()


def test_jena_start_dependency_order_and_failed_resume_retention(tmp_path):
    saved = tmp_path / 'development-state.json'
    saved.write_text('keep')
    with (patch.object(services, 'LOCAL', tmp_path),
          patch.object(services, 'start_agent') as start,
          patch.object(services, 'wait_ready'),
          patch.object(services.Redis, 'from_url'),
          patch.object(services, 'docker_status', return_value='running'),
          patch.object(services, 'command', side_effect=['a' * 64, '', '{"Running": false}'])):
        with pytest.raises(RuntimeError, match="startup not confirmed"):
            services.jena_start({'OLDAP_STAGING_LOCK_REDIS_URL':'redis://localhost:6381/1'},
                                {'containers':[{'id':'a'*64}]})
        assert [call.args[0] for call in start.call_args_list] == list(services.jena_labels())
        assert saved.exists()


def test_jena_stop_never_closes_stores_if_backend_stop_fails():
    with (patch.object(services, 'jena_labels', return_value=services.JENA_LABELS),
          patch.object(services, 'docker_status', return_value='stopped'),
          patch.object(services, 'stop_agent', side_effect=[None, RuntimeError('Jena still running')]) as stop):
        with pytest.raises(RuntimeError, match='Jena still running'):
            services.jena_stop({'version':2,'phase':'stopping','containers':[]})
        assert [call.args[0] for call in stop.call_args_list] == ['org.oldap.api','org.oldap.jena']


def test_jena_stop_order_keeps_identity_alive_until_tdb_closed():
    with (patch.object(services, 'docker_status', return_value='stopped'),
          patch.object(services, 'stop_agent') as stop,
          patch.object(services, 'job', return_value=None),
          patch.object(services, 'save_state') as save):
        services.jena_stop({'version':2,'phase':'stopping','containers':[]})
        labels = [call.args[0] for call in stop.call_args_list]
        assert labels.index('org.oldap.api') < labels.index('org.oldap.jena')
        assert labels.index('org.oldap.jena') < labels.index('org.oldap.jena-identity')
        assert labels.index('org.oldap.jena') < labels.index('org.oldap.jena-redis')
        assert save.call_args.args[0]['phase'] == 'stopped'


def test_jena_completed_stop_refuses_external_restart_without_overwriting_resume():
    with (patch.object(services, 'job', return_value='externally loaded'),
          patch.object(services, 'save_state') as save,
          patch.object(services, 'stop_agent') as stop):
        with pytest.raises(RuntimeError, match='externally started'):
            services.jena_stop({'version':2,'phase':'stopped','containers':[]})
        save.assert_not_called()
        stop.assert_not_called()


def test_optional_console_is_started_last_and_stopped_before_backend(tmp_path):
    with patch.object(services.Path, 'home', return_value=tmp_path):
        assert services.jena_labels() == services.JENA_LABELS
        agents = tmp_path / 'Library/LaunchAgents'
        agents.mkdir(parents=True)
        (agents / (services.CONSOLE_LABEL + '.plist')).write_text('installed')
        assert services.jena_labels()[-1] == services.CONSOLE_LABEL
        with (patch.object(services, 'docker_status', return_value='stopped'),
              patch.object(services, 'stop_agent') as stop,
              patch.object(services, 'job', return_value=None),
              patch.object(services, 'save_state')):
            services.jena_stop({'version': 2, 'phase': 'stopping', 'containers': []})
        assert stop.call_args_list[0].args == (services.CONSOLE_LABEL,)
        assert stop.call_args_list[1].args == ('org.oldap.api',)
