from typing import TYPE_CHECKING

import anyio

from aican_assistant_claude_code.channel import (
    BoardTool,
    ChannelTools,
    EndSessionTool,
    PlayTool,
    ReplyTool,
    StopClipTool,
    channel_server,
    serve_over_stdio,
)
from aican_assistant_claude_code.listener import listen_to_claude

if TYPE_CHECKING:
    from pathlib import Path

    from aican_assistant.ports import Assistant, Bridge, Converse

    from aican_assistant_claude_code.settings import ClaudeCodeSettings


def instructions_of(path: Path, default: str) -> str:
    return path.read_text(encoding="utf-8").strip() if path.exists() else default


def tools_of(bridge: Bridge) -> ChannelTools:
    words = bridge.words
    return ChannelTools(
        reply=ReplyTool(description=words.reply, text_description=words.reply_text, voice_ready=bridge.voice_ready),
        end_session=EndSessionTool(description=words.end_session, text_description=words.end_session_text),
        board=BoardTool(description=words.board, read=bridge.board),
        play=PlayTool(
            description=words.play,
            path_description=words.play_path,
            label_description=words.play_label,
            check=bridge.check_clip,
        ),
        stop_clip=StopClipTool(description=words.stop_clip),
    )


async def served(
    settings: ClaudeCodeSettings,
    bridge: Bridge,
    converse: Converse,
    *,
    stdin: anyio.AsyncFile[str] | None,
    stdout: anyio.AsyncFile[str] | None,
) -> None:
    server = channel_server(
        instructions=instructions_of(settings.instructions_file, default=bridge.words.instructions),
        version=bridge.version,
        tools=tools_of(bridge),
        heard=bridge.heard,
    )

    async def listening(assistant: Assistant) -> None:
        async with anyio.create_task_group() as tasks:
            _ = tasks.start_soon(listen_to_claude, settings.activity_socket, bridge.heard)
            await converse(assistant)
            tasks.cancel_scope.cancel()

    await serve_over_stdio(server, listening, pid=settings.claude_pid, stdin=stdin, stdout=stdout)
