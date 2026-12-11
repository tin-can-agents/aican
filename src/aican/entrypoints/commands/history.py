import click

from aican.configuration.settings import history_directory
from aican.features.history.abilities.keep_history.implementation.history_files import cleared
from aican.libraries.console.console import console, said


def _counted(conversations: int) -> str:
    return "1 conversation" if conversations == 1 else f"{conversations} conversations"


@click.command(
    help=(
        "Delete every conversation the bridge keeps of what the agent says and does, without asking. A file that "
        "an output of the agent writes and the agent's own transcripts are left as they are."
    )
)
def clear() -> None:
    directory = history_directory()
    try:
        deleted = cleared(directory)
    except OSError as error:
        message = f"the history in {directory} cannot be deleted: {error.strerror}"
        raise click.ClickException(message) from error
    said([f"deleted {_counted(deleted)} from {directory}"], console())
