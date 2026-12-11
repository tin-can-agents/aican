from aican_tool_sound.audio import WIDTH


def whole(rest: bytes, chunk: bytes) -> tuple[bytes, bytes]:
    pcm = rest + chunk
    cut = len(pcm) - len(pcm) % WIDTH
    return pcm[:cut], pcm[cut:]
