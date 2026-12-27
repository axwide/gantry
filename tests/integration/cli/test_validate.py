from __future__ import annotations

import json
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import pytest
from rich.console import Console
from typer.testing import CliRunner

from gemseo_gantry.cli.main import app
from tests.integration.cli._envelope import assert_valid_envelope

runner = CliRunner()


def _console() -> tuple[Console, StringIO]:
    sio = StringIO()
    return Console(file=sio, force_terminal=False), sio


def _inv(path: Path):
    """Build the invocation `_run` expects, mirroring what `validate()` passes."""
    from gemseo_gantry.cli._result import Invocation

    return Invocation(command=["validate"], params={"toml": path.name})


VALID_TOML = (
    '[disciplines.drag]\ninputs = ["h"]\noutputs = ["duty_cycle"]\n\n'
    '[[variables]]\nname = "h"\nunit = "m"\ndata_type = "real"\ndimension = 1\n\n'
    '[[variables]]\nname = "duty_cycle"\nunit = "-"\ndata_type = "real"\ndimension = 1\n'
)


# -- Rich output (no --json) ---------------------------------------------------


def test_valid_file_returns_0(tmp_path: Path) -> None:
    toml = tmp_path / "problem.toml"
    toml.write_text(VALID_TOML)
    con, out = _console()
    from gemseo_gantry.cli.validate import _run

    assert (
        _run(toml, invocation=_inv(toml), watch=False, console=con, json_mode=False)
        == 0
    )
    assert "✓" in out.getvalue()


def test_missing_file_returns_1(tmp_path: Path) -> None:
    con, out = _console()
    from gemseo_gantry.cli.validate import _run

    assert (
        _run(
            tmp_path / "ghost.toml",
            invocation=_inv(tmp_path / "ghost.toml"),
            watch=False,
            console=con,
            json_mode=False,
        )
        == 1
    )
    assert "✗" in out.getvalue()


def test_toml_syntax_error_returns_1(tmp_path: Path) -> None:
    toml = tmp_path / "bad.toml"
    toml.write_text("[disciplines\n")
    con, out = _console()
    from gemseo_gantry.cli.validate import _run

    assert (
        _run(toml, invocation=_inv(toml), watch=False, console=con, json_mode=False)
        == 1
    )
    assert "✗" in out.getvalue()


def test_schema_error_returns_1(tmp_path: Path) -> None:
    toml = tmp_path / "bad.toml"
    toml.write_text(
        "[disciplines.drag]\n"
        'inputs = ["h"]\n'
        'outputs = ["duty_cycle"]\n'
        "\n[[variables]]\n"
        'name = "h"\n'
    )
    con, out = _console()
    from gemseo_gantry.cli.validate import _run

    assert (
        _run(toml, invocation=_inv(toml), watch=False, console=con, json_mode=False)
        == 1
    )
    assert "✗" in out.getvalue()


def test_semantic_error_returns_1_and_names_variable(tmp_path: Path) -> None:
    toml = tmp_path / "bad.toml"
    toml.write_text(
        "[disciplines.drag]\n"
        'inputs = ["h"]\noutputs = ["duty_cycle"]\n'
        "[disciplines.power]\n"
        'inputs = ["h"]\noutputs = ["duty_cycle"]\n' + _VARIABLES
    )
    con, out = _console()
    from gemseo_gantry.cli.validate import _run

    assert (
        _run(toml, invocation=_inv(toml), watch=False, console=con, json_mode=False)
        == 1
    )
    assert "duty_cycle" in out.getvalue()


def test_no_disciplines_returns_1(tmp_path: Path) -> None:
    toml = tmp_path / "empty.toml"
    toml.write_text("")
    con, _ = _console()
    from gemseo_gantry.cli.validate import _run

    assert (
        _run(toml, invocation=_inv(toml), watch=False, console=con, json_mode=False)
        == 1
    )


# Declares h and duty_cycle, so a TOML that adds it fails only on its own error.
_VARIABLES = (
    "[[variables]]\nname = 'h'\nunit = 'm'\ndata_type = 'real'\ndimension = 1\n"
    "[[variables]]\nname = 'duty_cycle'\nunit = '-'\ndata_type = 'real'\n"
    "dimension = 1\n"
)

_SINGLE_ERROR_TOML = (
    "[disciplines.drag]\ninputs = ['h']\noutputs = ['dup']\n"
    "[disciplines.power]\ninputs = ['h']\noutputs = ['dup']\n"  # double output: one error
    "[[variables]]\nname = 'h'\nunit = '-'\ndata_type = 'real'\ndimension = 1\n"
    "[[variables]]\nname = 'dup'\nunit = '-'\ndata_type = 'real'\ndimension = 1\n"
)


def test_rich_error_output_is_bulleted_even_for_single_error(tmp_path: Path) -> None:
    toml = tmp_path / "bad.toml"
    toml.write_text(_SINGLE_ERROR_TOML)
    con, out = _console()
    from gemseo_gantry.cli.validate import _run

    assert (
        _run(toml, invocation=_inv(toml), watch=False, console=con, json_mode=False)
        == 1
    )
    text = out.getvalue()
    assert "• " in text
    assert "dup" in text


# -- JSON output (--json) ------------------------------------------------------


def test_json_valid_file(tmp_path: Path, capsys) -> None:
    toml = tmp_path / "problem.toml"
    toml.write_text(VALID_TOML)
    result = runner.invoke(app, ["validate", str(toml), "--json"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data["invocation"]["command"] == ["validate"]
    assert data["success"] is True
    assert data["errors"] == []
    assert "warnings" in data


def test_json_output_is_plain_ascii_and_bullet_free(tmp_path: Path) -> None:
    """JSON message text must be plain ASCII with no rich bullet decoration."""
    toml = tmp_path / "bad.toml"
    toml.write_text(_SINGLE_ERROR_TOML)
    result = runner.invoke(app, ["validate", str(toml), "--json"])
    assert result.exit_code != 0
    data = json.loads(result.output)
    message = data["errors"][0]["message"]
    assert "•" not in message
    assert message.isascii()


def test_json_invalid_file(tmp_path: Path) -> None:
    toml = tmp_path / "bad.toml"
    toml.write_text(
        "[disciplines.drag]\ninputs = ['h']\noutputs = ['f']\n"
        "[disciplines.power]\ninputs = ['h']\noutputs = ['f']\n"  # double output
    )
    result = runner.invoke(app, ["validate", str(toml), "--json"])
    assert result.exit_code != 0
    data = json.loads(result.output)
    assert data["success"] is False
    assert len(data["errors"]) > 0


def test_json_reports_each_semantic_error_separately(tmp_path: Path) -> None:
    toml = tmp_path / "bad.toml"
    toml.write_text(
        "[disciplines.drag]\ninputs = ['h', 'hh']\noutputs = ['duty_cycle']\n"
        "[disciplines.idle]\noutputs = ['unused_out']\n" + _VARIABLES
    )
    result = runner.invoke(app, ["validate", str(toml), "--json"])
    assert result.exit_code == 1
    errors = json.loads(result.output)["errors"]
    assert [(e["code"], e.get("loc")) for e in errors] == [
        ("unknown_variable", "disciplines.drag.inputs[1]"),
        ("unknown_variable", "disciplines.idle.outputs[0]"),
        ("discipline_without_inputs", "disciplines.idle"),
    ]


def test_human_output_groups_semantic_errors_in_one_panel(tmp_path: Path) -> None:
    toml = tmp_path / "bad.toml"
    toml.write_text(
        "[disciplines.drag]\ninputs = ['h', 'hh']\noutputs = ['duty_cycle']\n"
        "[disciplines.idle]\noutputs = ['unused_out']\n" + _VARIABLES
    )
    con, out = _console()
    from gemseo_gantry.cli.validate import _run

    _run(toml, invocation=_inv(toml), watch=False, console=con, json_mode=False)
    text = out.getvalue()
    assert text.count("Semantic error") == 1
    assert text.count("•") == 3
    assert "bad.toml is invalid" in text


def test_json_missing_file(tmp_path: Path) -> None:
    result = runner.invoke(app, ["validate", str(tmp_path / "ghost.toml"), "--json"])
    assert result.exit_code != 0
    data = json.loads(result.output)
    assert data["success"] is False
    assert data["errors"][0]["code"] == "toml_not_found"


def test_json_resolve_error_no_toml(tmp_wd: Path) -> None:
    result = runner.invoke(app, ["validate", "--json"])
    assert result.exit_code != 0
    data = json.loads(result.output)
    assert data["success"] is False
    assert data["errors"][0]["code"] == "no_toml_found"


def test_json_and_quiet_are_mutually_exclusive(tmp_path: Path) -> None:
    toml = tmp_path / "problem.toml"
    toml.write_text(VALID_TOML)
    result = runner.invoke(app, ["validate", str(toml), "--json", "--quiet"])
    assert result.exit_code != 0


# -- watch mode ----------------------------------------------------------------


def test_watch_reruns_on_change(tmp_path: Path) -> None:
    toml = tmp_path / "problem.toml"
    toml.write_text(VALID_TOML)
    con, out = _console()
    from gemseo_gantry.cli.validate import _run

    fake_changes = [frozenset([(1, str(toml))])]
    with patch("watchfiles.watch", return_value=iter(fake_changes)):
        rc = _run(toml, invocation=_inv(toml), watch=True, console=con, json_mode=False)
    assert rc == 0
    assert out.getvalue().count("✓") == 2


def test_watch_ctrl_c_exits_cleanly(tmp_path: Path) -> None:
    toml = tmp_path / "problem.toml"
    toml.write_text(VALID_TOML)
    con, _ = _console()
    from gemseo_gantry.cli.validate import _run

    with patch("watchfiles.watch", side_effect=KeyboardInterrupt):
        rc = _run(toml, invocation=_inv(toml), watch=True, console=con, json_mode=False)
    assert rc == 0


def test_watch_starts_even_when_initial_validation_fails(tmp_path: Path) -> None:
    toml = tmp_path / "bad.toml"
    toml.write_text(
        "[disciplines.drag]\ninputs=['h']\noutputs=['duty_cycle']\n"
        "[disciplines.power]\ninputs=['h']\noutputs=['duty_cycle']\n" + _VARIABLES
    )
    con, out = _console()
    from gemseo_gantry.cli.validate import _run

    fake_changes = [frozenset([(1, str(toml))])]
    with patch("watchfiles.watch", return_value=iter(fake_changes)):
        rc = _run(toml, invocation=_inv(toml), watch=True, console=con, json_mode=False)
    assert rc == 0
    assert "duty_cycle" in out.getvalue()


def test_watch_monitors_parent_directory_not_file(tmp_path: Path) -> None:
    toml = tmp_path / "problem.toml"
    toml.write_text(
        '[disciplines.drag]\ninputs = ["h"]\noutputs = ["f"]\n\n'
        '[[variables]]\nname = "h"\nunit = "m"\ndata_type = "real"\ndimension = 1\n\n'
        '[[variables]]\nname = "f"\nunit = "-"\ndata_type = "real"\ndimension = 1\n'
    )
    con, _ = _console()
    watched_first_arg = None

    def capture_watch(*args, **_kwargs):
        nonlocal watched_first_arg
        watched_first_arg = args[0] if args else None
        return iter([])

    from gemseo_gantry.cli.validate import _run

    with patch("watchfiles.watch", side_effect=capture_watch):
        _run(toml, invocation=_inv(toml), watch=True, console=con, json_mode=False)

    assert watched_first_arg == tmp_path


def test_watch_json_emits_ndjson(tmp_path: Path) -> None:
    toml = tmp_path / "problem.toml"
    toml.write_text(VALID_TOML)
    fake_changes = [frozenset([(1, str(toml))])]
    con, _ = _console()
    import contextlib
    import io

    from gemseo_gantry.cli.validate import _run

    buf = io.StringIO()
    with (
        patch("watchfiles.watch", return_value=iter(fake_changes)),
        contextlib.redirect_stdout(buf),
    ):
        _run(toml, invocation=_inv(toml), watch=True, console=con, json_mode=True)
    lines = [ln for ln in buf.getvalue().splitlines() if ln.strip()]
    assert len(lines) == 2  # initial + 1 watch event
    for line in lines:
        data = json.loads(line)
        assert data["success"] is True


_WARNING_TOML = (
    '[disciplines.drag]\ninputs = ["h"]\noutputs = ["f"]\n\n'
    '[disciplines.sink]\ninputs = ["f"]\noutputs = []\n\n'
    '[[variables]]\nname = "h"\nunit = "m"\ndata_type = "real"\ndimension = 1\n\n'
    '[[variables]]\nname = "f"\nunit = "-"\ndata_type = "real"\ndimension = 1\n'
)


def test_warnings_displayed_in_validate_output(tmp_path: Path) -> None:
    """A discipline with no outputs triggers a warning shown in validate output."""
    toml = tmp_path / "problem.toml"
    toml.write_text(_WARNING_TOML)
    con, out = _console()
    from gemseo_gantry.cli.validate import _run

    rc = _run(toml, invocation=_inv(toml), watch=False, console=con, json_mode=False)
    assert rc == 0
    assert "sink" in out.getvalue()
    assert "warning" in out.getvalue().lower() or "Warning" in out.getvalue()


def test_validate_output_escapes_brackets_in_messages(tmp_path: Path) -> None:
    """Square brackets in messages (e.g. '[[variables]]') must render literally,
    not be swallowed as rich markup."""
    toml = tmp_path / "problem.toml"
    toml.write_text(
        '[disciplines.drag]\ninputs = ["h"]\noutputs = ["f"]\n\n'
        '[[variables]]\nname = "h"\nunit = "m"\ndata_type = "real"\ndimension = 1\n\n'
        '[[variables]]\nname = "f"\nunit = "-"\ndata_type = "real"\ndimension = 1\n\n'
        '[[variables]]\nname = "orphan"\nunit = "-"\ndata_type = "real"\ndimension = 1\n'
    )
    con, out = _console()
    from gemseo_gantry.cli.validate import _run

    rc = _run(toml, invocation=_inv(toml), watch=False, console=con, json_mode=False)
    assert rc == 1
    assert "[[variables]]" in out.getvalue()


def test_watch_passes_stop_event_to_watchfiles(tmp_path: Path) -> None:
    import threading

    toml = tmp_path / "problem.toml"
    toml.write_text(VALID_TOML)
    con, _ = _console()
    captured_kwargs = {}

    def capture_watch(*_args, **kwargs):
        captured_kwargs.update(kwargs)
        return iter([])

    from gemseo_gantry.cli.validate import _run

    with (
        patch("watchfiles.watch", side_effect=capture_watch),
        patch("gemseo_gantry.cli.validate._start_quit_key_listener", return_value=None),
    ):
        _run(toml, invocation=_inv(toml), watch=True, console=con, json_mode=False)

    assert isinstance(captured_kwargs.get("stop_event"), threading.Event)


def test_is_quit_key_matches_q_and_case_variant() -> None:
    from gemseo_gantry.cli.validate import _is_quit_key

    assert _is_quit_key("q")
    assert _is_quit_key("Q")


def test_is_quit_key_matches_esc() -> None:
    import readchar

    from gemseo_gantry.cli.validate import _is_quit_key

    assert _is_quit_key(readchar.key.ESC)


def test_is_quit_key_rejects_other_keys() -> None:
    from gemseo_gantry.cli.validate import _is_quit_key

    assert not _is_quit_key("a")
    assert not _is_quit_key("\r")


def test_watch_stops_listener_thread_via_stop_event(tmp_path: Path) -> None:
    """stop_event is set in `finally`, which the listener thread polls."""
    toml = tmp_path / "problem.toml"
    toml.write_text(VALID_TOML)
    con, _ = _console()
    captured_stop_event = {}

    def capture_watch(*_args, **kwargs):
        captured_stop_event["event"] = kwargs.get("stop_event")
        return iter([])

    from gemseo_gantry.cli.validate import _run

    with (
        patch("watchfiles.watch", side_effect=capture_watch),
        patch("gemseo_gantry.cli.validate._start_quit_key_listener", return_value=None),
    ):
        rc = _run(toml, invocation=_inv(toml), watch=True, console=con, json_mode=False)

    assert rc == 0
    assert captured_stop_event["event"].is_set()


def test_watch_continues_when_listener_unavailable(tmp_path: Path) -> None:
    """If stdin isn't a tty (e.g. headless CI), watch still works via Ctrl+C."""
    toml = tmp_path / "problem.toml"
    toml.write_text(VALID_TOML)
    con, _ = _console()

    from gemseo_gantry.cli.validate import _run

    with (
        patch("watchfiles.watch", side_effect=KeyboardInterrupt),
        patch("gemseo_gantry.cli.validate._start_quit_key_listener", return_value=None),
    ):
        rc = _run(toml, invocation=_inv(toml), watch=True, console=con, json_mode=False)

    assert rc == 0


def test_start_quit_key_listener_returns_none_when_stdin_not_a_tty(
    monkeypatch,
) -> None:
    """Non-interactive stdin (e.g. redirected input, headless CI) degrades to
    Ctrl+C only, instead of trying to read keys from a non-terminal stream."""
    import threading

    from gemseo_gantry.cli import validate

    monkeypatch.setattr(validate.sys.stdin, "isatty", lambda: False)

    assert validate._start_quit_key_listener(threading.Event()) is None


def test_quit_key_listener_sets_stop_event_on_q(monkeypatch) -> None:
    """The background thread sets stop_event once a quit key is read.

    Mocks os.read/termios/tty rather than readchar's read functions, since
    the listener deliberately bypasses readchar's I/O (it disables ISIG as a
    side effect - see _start_quit_key_listener's docstring) in favor of the
    stdlib's tty.setcbreak plus a raw os.read loop.
    """
    import threading

    from gemseo_gantry.cli import validate

    monkeypatch.setattr(validate.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(validate.sys.stdin, "fileno", lambda: 0)
    monkeypatch.setattr("termios.tcgetattr", lambda fd: [])
    monkeypatch.setattr("termios.tcsetattr", lambda fd, when, attrs: None)
    monkeypatch.setattr("tty.setcbreak", lambda fd: None)
    monkeypatch.setattr("os.read", lambda fd, n: b"q")

    stop_event = threading.Event()
    thread = validate._start_quit_key_listener(stop_event)
    assert thread is not None
    assert stop_event.wait(timeout=2)
    thread.join(timeout=2)


def test_validate_watch_filter_is_applied(tmp_path: Path) -> None:
    """The _only_this_file callback is invoked by watchfiles.watch (line 27)."""
    import watchfiles

    toml = tmp_path / "problem.toml"
    toml.write_text(VALID_TOML)

    def fake_watch(_, watch_filter, **_kwargs):
        # Call the filter exactly once to cover the callback body
        watch_filter(watchfiles.Change.modified, str(toml))
        raise KeyboardInterrupt

    con, _ = _console()
    from gemseo_gantry.cli.validate import _run

    with patch("watchfiles.watch", fake_watch):
        rc = _run(toml, invocation=_inv(toml), watch=True, console=con, json_mode=False)

    assert rc == 0


def test_json_output_includes_warnings(tmp_path: Path) -> None:
    """Warnings are emitted in the JSON output, not just rich mode."""
    toml = tmp_path / "problem.toml"
    toml.write_text(_WARNING_TOML)
    result = runner.invoke(app, ["validate", str(toml), "--json"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data["success"] is True
    assert len(data["warnings"]) == 1
    assert data["warnings"][0]["code"] == "discipline_without_outputs"
    assert data["warnings"][0]["loc"] == "disciplines.sink"
    assert "sink" in data["warnings"][0]["message"]


FIXTURES_DIR = Path(__file__).parents[2] / "fixtures"


def test_several_top_level_scenarios_are_named() -> None:
    toml = FIXTURES_DIR / "sellar_suite.toml"
    con, out = _console()
    from gemseo_gantry.cli.validate import _run

    assert (
        _run(toml, invocation=_inv(toml), watch=False, console=con, json_mode=False)
        == 0
    )
    assert "2 top-level scenarios, each with its own executor: sellar, " in (
        out.getvalue()
    )
    assert "sellar_z_only" in out.getvalue()


def test_a_single_top_level_scenario_is_not_named() -> None:
    toml = FIXTURES_DIR / "sellar.toml"
    con, out = _console()
    from gemseo_gantry.cli.validate import _run

    _run(toml, invocation=_inv(toml), watch=False, console=con, json_mode=False)
    assert "top-level" not in out.getvalue()


def test_validate_json_success(tmp_path):
    toml = tmp_path / "problem.toml"
    from gemseo_gantry.cli.init import _TEMPLATE

    toml.write_text(_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")
    result = runner.invoke(app, ["validate", str(toml), "-j"])
    assert result.exit_code == 0
    data = assert_valid_envelope(result.stdout)
    assert data["invocation"]["params"]["toml"] == "problem.toml"
    assert data == {
        "invocation": {
            "command": ["validate"],
            "params": {
                "toml": "problem.toml",
                "watch": False,
                "quiet": False,
                "json": True,
            },
        },
        "success": True,
        "artifacts": [],
        "warnings": [],
        "errors": [],
        "next_steps": [],
    }


def test_validate_json_missing_file(tmp_path):
    result = runner.invoke(app, ["validate", str(tmp_path / "nope.toml"), "-j"])
    assert result.exit_code == 1
    data = assert_valid_envelope(result.stdout)
    assert data["success"] is False
    assert data["errors"][0]["code"] == "toml_not_found"


def test_validate_json_resolve_error(tmp_wd):
    result = runner.invoke(app, ["validate", "-j"])
    assert result.exit_code == 1
    data = assert_valid_envelope(result.stdout)
    assert data["invocation"]["command"] == ["validate"]
    assert data["success"] is False
    assert data["errors"][0]["code"] == "no_toml_found"


def test_validate_json_reports_unsupported_features(tmp_path):
    from gemseo_gantry.cli.init import _TEMPLATE

    toml = tmp_path / "problem.toml"
    content = _TEMPLATE.read_text(encoding="utf-8").replace(
        "[scenarios.my_scenario]\n", '[scenarios.my_scenario]\nformulation = "IDF"\n'
    )
    toml.write_text(content, encoding="utf-8")
    result = runner.invoke(app, ["validate", str(toml), "-j"])
    assert result.exit_code == 1
    data = assert_valid_envelope(result.stdout)
    [error] = data["errors"]
    assert error["code"] == "unsupported"
    assert "IDF" in error["message"]
    assert error["loc"] == "scenarios.my_scenario.formulation"


FIXTURES_TOML = Path(__file__).parent.parent.parent / "fixtures" / "sellar.toml"


def test_validate_exits_zero():
    result = runner.invoke(app, ["validate", str(FIXTURES_TOML)])
    assert "not yet implemented" not in result.output
    assert result.exit_code == 0


def test_validate_watch_flag_exits_zero():
    with patch("watchfiles.watch", side_effect=KeyboardInterrupt):
        result = runner.invoke(app, ["validate", str(FIXTURES_TOML), "--watch"])
    assert "not yet implemented" not in result.output
    assert result.exit_code == 0


@pytest.mark.parametrize("command", ["validate", "build", "scaffold"])
def test_every_step_warns_about_a_missing_objective(command, tmp_path) -> None:
    import shutil

    toml = tmp_path / "problem.toml"
    shutil.copy(FIXTURES_DIR / "sampling_only.toml", toml)
    if command == "scaffold":
        assert runner.invoke(app, ["build", str(toml)]).exit_code == 0
    result = runner.invoke(app, [command, str(toml)])
    assert result.exit_code == 0, result.output
    assert "no_objective" in result.output
