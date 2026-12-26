"""A fan or an AC already on when the microphone opens: he still hears where your sentence ends."""

import random
import struct

import pytest

from skipper.speech.vad import EnergyVAD


def frame(rng, amp):
    return struct.pack("<480h", *[int(max(-32000, min(32000, rng.gauss(0, amp)))) for _ in range(480)])


def listen(room, talk=(60, 130), frames=300):
    """Events, as (kind, seconds). Your voice rises and falls, as speech does; the room doesn't."""
    rng, vad, events = random.Random(1), EnergyVAD(), []
    for i in range(frames):
        amp = 3000 * (0.3 + abs((i % 14) - 7) / 7) if talk and talk[0] <= i < talk[1] else room
        events += [(kind, i * 0.03) for kind, _ in vad.push(frame(rng, amp))]
    return events


@pytest.mark.parametrize("room", [10, 130, 200, 350, 500])
def test_your_sentence_ends_when_you_do(room):
    ends = [at for kind, at in listen(room) if kind == "end"]
    assert len(ends) == 1 and 4.4 < ends[0] < 5.6  # you stop at 3.9 s


@pytest.mark.parametrize("room", [200, 500])
def test_talking_at_once_over_a_fan(room):
    ends = [at for kind, at in listen(room, talk=(0, 80)) if kind == "end"]
    assert len(ends) == 1 and 2.9 < ends[0] < 4.1  # you stop at 2.4 s


@pytest.mark.parametrize("before", [0, 60])
def test_a_pause_in_a_loud_room_doesnt_lose_the_rest(before):
    """On the Mac, at -38 dB: "Open Notes and", 1.2 s of pause, "write buy milk" was cut at the pause."""
    rng, vad, ends = random.Random(1), EnergyVAD(), []
    for i in range(before + 250):
        n = i - before
        talking = 0 <= n < 40 or 80 <= n < 130
        amp = 3000 * (0.3 + abs((i % 14) - 7) / 7) if talking else 412
        ends += [n * 0.03 for kind, _ in vad.push(frame(rng, amp)) if kind == "end"]
    assert len(ends) == 1 and ends[0] > 3.9


def test_a_fan_alone_is_never_a_sentence():
    assert [e for e in listen(300, talk=None) if e[0] == "end"] == []


def test_a_long_sentence_isnt_cut():
    ends = [at for kind, at in listen(200, talk=(60, 260), frames=330) if kind == "end"]
    assert len(ends) == 1 and ends[0] > 7.8
