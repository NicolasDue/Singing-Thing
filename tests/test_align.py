import pytest

from singfit.karaoke.align import frames_needed


@pytest.mark.parametrize("tokens", [[5, 1, 2, 3, 5], [5, 1, 2, 2, 3, 5], [5, 2, 2, 2, 5]])
def test_frames_needed_is_the_shortest_window_ctc_accepts(tokens):
    torch = pytest.importorskip("torch")
    align = pytest.importorskip("torchaudio").functional.forced_align

    def fits(frames):
        em = torch.zeros(1, frames, 6).log_softmax(-1)
        align(em, torch.tensor([tokens], dtype=torch.int32), blank=0)

    fits(frames_needed(tokens))
    with pytest.raises(RuntimeError, match="too long for CTC"):
        fits(frames_needed(tokens) - 1)
