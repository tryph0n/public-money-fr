import argparse
import re
from pathlib import Path

import pytest

import core
import core.cli
from core.cli import build_parser, commands_page

ROOT = Path(core.__file__).parents[1]


def options() -> list[pytest.ParameterSet]:
    parser = build_parser()
    commands = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    return [
        pytest.param(command, action, id=f"{name} {' '.join(action.option_strings) or action.dest}")
        for name, command in commands.choices.items()
        for action in command._actions
        if action.dest != "help"
    ]


def test_commands_page_gives_each_exit_code_of_the_docstring() -> None:
    items = re.findall(r"^- \d+: .*?(?=^- \d+: |\Z)", core.cli.__doc__ or "", re.M | re.S)
    assert items
    _, _, exit_codes = commands_page().partition("## Exit codes\n")
    for item in items:
        assert item.strip() in exit_codes


@pytest.mark.parametrize(("command", "action"), options())
def test_each_option_has_a_help_that_gives_a_path_default_from_the_repository(
    command: argparse.ArgumentParser, action: argparse.Action
) -> None:
    assert action.help
    text = command._get_formatter()._expand_help(action)
    assert str(ROOT) not in text
    if isinstance(action.default, Path):
        default = action.default
        slash = "" if default.suffix else "/"
        shown = f"{default.relative_to(ROOT)}{slash}" if default.is_absolute() else str(default)
        assert f"(default: {shown}" in text
