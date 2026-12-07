from argparse import ArgumentParser, Namespace
from pathlib import Path

from aican.configuration.settings import default_config_file


class Options(Namespace):
    def __init__(self) -> None:
        super().__init__()
        self.config: Path = default_config_file()


class AssistantLaunchOptions(Options):
    def __init__(self) -> None:
        super().__init__()
        self.project: Path = Path()


class ToolsOptions(Options):
    def __init__(self) -> None:
        super().__init__()
        self.aliases: list[str] = []


class ServeToolOptions(Options):
    def __init__(self) -> None:
        super().__init__()
        self.alias: str = ""


def config_file(description: str, arguments: list[str]) -> Path:
    parser = ArgumentParser(description=description)
    _ = parser.add_argument("--config", type=Path, help="the TOML settings file")
    return parser.parse_args(arguments, namespace=Options()).config


def assistant_launch_options(arguments: list[str] | None) -> AssistantLaunchOptions:
    parser = ArgumentParser(
        description="Print what the bridge hands its assistant to launch it: its section and the session's tools."
    )
    _ = parser.add_argument("--config", type=Path, help="the TOML settings file")
    _ = parser.add_argument(
        "--project", type=Path, required=True, help="the checkout the assistant's commands run from"
    )
    return parser.parse_args(arguments, namespace=AssistantLaunchOptions())


def _tools_options(description: str, alias: str, arguments: list[str] | None) -> ToolsOptions:
    parser = ArgumentParser(description=description)
    _ = parser.add_argument("--config", type=Path, help="the TOML settings file")
    _ = parser.add_argument("--alias", action="append", dest="aliases", help=f"{alias}; may be repeated")
    return parser.parse_args(arguments, namespace=ToolsOptions())


def authorize_options(arguments: list[str] | None) -> ToolsOptions:
    return _tools_options(
        "Ask in the terminal about each declared tool neither accepted nor refused, before the voice session opens.",
        "ask about this declared tool again, whatever was chosen before",
        arguments,
    )


def sheets_options(arguments: list[str] | None) -> ToolsOptions:
    return _tools_options(
        "Draw up again the command sheet of each accepted tool from its standard sources, with no language model.",
        "draw up the sheet of this declared tool only",
        arguments,
    )


def serve_tool_options(arguments: list[str] | None) -> ServeToolOptions:
    parser = ArgumentParser(
        description="Serve over MCP on stdio the commands of an accepted tool that the bridge runs itself."
    )
    _ = parser.add_argument("--config", type=Path, help="the TOML settings file")
    _ = parser.add_argument("--alias", required=True, help="the declared tool whose accepted commands are served")
    return parser.parse_args(arguments, namespace=ServeToolOptions())
