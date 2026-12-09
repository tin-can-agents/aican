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


def serve_tool_options(arguments: list[str] | None) -> ServeToolOptions:
    parser = ArgumentParser(
        description="Serve over MCP on stdio the commands of an accepted tool that the bridge runs itself."
    )
    _ = parser.add_argument("--config", type=Path, help="the TOML settings file")
    _ = parser.add_argument("--alias", required=True, help="the declared tool whose accepted commands are served")
    return parser.parse_args(arguments, namespace=ServeToolOptions())
