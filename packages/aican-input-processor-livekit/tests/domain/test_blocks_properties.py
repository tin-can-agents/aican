from aican_input_processor_livekit.domain.blocks import blocks, filled
from hypothesis import given
from hypothesis import strategies as st

sizes = st.integers(min_value=1, max_value=64)


@given(st.binary(), sizes)
def test_the_blocks_make_what_was_heard_again(heard: bytes, size: int) -> None:
    assert b"".join(block for block, _ in blocks(heard, heard, size)) == heard


@given(st.binary(), sizes)
def test_every_block_filled_has_the_same_size(heard: bytes, size: int) -> None:
    assert {len(filled(block, size)) for block, _ in blocks(heard, heard, size)} <= {size}
