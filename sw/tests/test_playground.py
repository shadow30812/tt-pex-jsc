"""The playground checks the wire data and reports incomplete or wrong runs."""

import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "playground"))
import driver  # noqa: E402


def run(scene, data, cycles=None, firmware=None, source=None):
    sc = driver.SCENARIOS[scene]
    if source is None:
        source = driver.firmware_text(firmware) if firmware else driver.scenario_source(scene)
    return json.loads(driver.run(scene, source, data, sc["cycles"] if cycles is None else cycles))


@pytest.mark.parametrize("mode", range(4))
def test_uart_spi_bridge(mode):
    burst = "0x96 0x01 0x80 0xA5 0xFF 0x00 0x69 0x3C"
    r = run(f"uart_spi_m{mode}", burst, cycles=18_000)
    assert r["ok"] and r["match"]
    assert "96 01 80 A5 FF 00 69 3C" in r["decoded"]
    assert r["traces"]["G14 SCK"][-1][1] == mode >> 1
    assert r["markers"][0]["cycle"] < r["markers"][1]["cycle"]
    assert r["engine"] == 1
    assert r["clock_ns"] == 20


def test_uart_spi_bridge_rejects_wrong_polarity():
    r = run("uart_spi_m2", "PEX", firmware="spi_ctrl_m0")
    assert r["ok"] and not r["match"]


def test_usb_deadline():
    r = run("usb_deadline", "0xFF 0xFF 0x00")
    assert r["ok"] and r["match"] and r["clock_ns"] == 20.832
    assert "empty IN -> NAK: 5A" in r["decoded"]
    assert "queued IN -> DATA1: 4B FF FF 00" in r["decoded"]
    for end, deadline, reply in zip(r["markers"][::3], r["markers"][1::3], r["markers"][2::3]):
        period = 1e9 / (r["clock_ns"] * 1_500_000)
        assert end["cycle"] + 2 * period <= reply["cycle"] <= deadline["cycle"]
    assert len(r["markers"]) == 12
    assert "7.5-bit window" in r["traces"]
    edges = r["edges"]["G0 D+"]
    assert {"USB host", "engine 1 codec"} <= {e["origin"] for e in edges}
    assert all("pc" not in e for e in edges)


def test_usb_deadline_reports_no_reply_and_cycle_limit():
    r = run("usb_deadline", "0x42", firmware="logic_analyzer")
    assert r["ok"] and not r["match"]
    assert "no reply in the capture" in r["decoded"]
    r = run("usb_deadline", "0x42", cycles=50)
    assert not r["ok"] and "exceeded 50 cycles" in r["errors"][0]


def test_usb_one_tick_crosses_the_deadline():
    on_time, late = driver.usb_boundary_results().values()
    for r, delay, margin in ((on_time, 240, "+0.320"), (late, 241, "-20.512")):
        assert r["ok"] and r["match"] == (delay == 240)
        assert len(r["listing"]) == 59
        assert r["decoded"].count(f"deadline margin {margin} ns") == 4
        assert len(r["replies"]) == 4
        assert all(reply["on_time"] == r["match"] and reply["correct"]
                   and reply["ns"] == delay * r["clock_ns"]
                   for reply in r["replies"])
        assert "empty IN -> NAK: 5A" in r["decoded"]
        assert "queued IN -> DATA1: 4B 12 01 10 01 00 00 00 08 11 77" in r["decoded"]
        for end, deadline, reply in zip(r["markers"][::3], r["markers"][1::3], r["markers"][2::3]):
            assert deadline["cycle"] - end["cycle"] == 240
            assert reply["cycle"] - end["cycle"] == delay
            assert reply["late"] == (delay == 241)
    source = driver.turnaround_source(driver.firmware_text("usb_dev"), 80)
    custom = run("usb_deadline", "0x12", source=source)
    assert custom["match"]
    assert {reply["ns"] for reply in custom["replies"]} == {1854.048}


def test_ps2_fault_recovery():
    r = run("ps2_fault", "0x1C")
    assert r["ok"] and r["match"]
    assert r["decoded"] == "With timeout: 1C (valid)\nWithout timeout: C2 (invalid)"
    cut, drop, restart, plain, recovered = r["markers"]
    assert cut["cycle"] < drop["cycle"] < restart["cycle"] < plain["cycle"] < recovered["cycle"]
    assert r["traces"]["IRQ 0"] == [[0, 0], [drop["cycle"], 1]]
    assert all(e["origin"] == "PS/2 keyboard" and "pc" not in e for e in r["edges"]["G8 CLK"])


def test_ps2_fault_rejects_missing_timeout_and_short_capture():
    r = run("ps2_fault", "0x1C", firmware="ps2_rx")
    assert r["ok"] and not r["match"]
    assert r["traces"]["IRQ 0"] == [[0, 0]]
    r = run("ps2_fault", "0x1C", cycles=50)
    assert not r["ok"] and "capture needs" in r["errors"][0]


def test_uart_edge_tracks_a_source_edit():
    source = driver.firmware_text("uart_tx")
    edited = "\n" + source.replace("side 0 [3]", "side 0 [2]")
    baseline, change = (run("uart_edges", "0x55", source=s) for s in (source, edited))
    for r in (baseline, change):
        assert r["ok"] and r["match"]
        edges = r["edges"]["G13 TX"]
        assert [[e["cycle"], e["level"]] for e in edges] == r["traces"]["G13 TX"][1:]
        assert all(e["tick"] + 2 == e["cycle"] for e in edges)
    _, start, data = baseline["edges"]["G13 TX"][:3]
    _, edited_start, edited_data = change["edges"]["G13 TX"][:3]
    assert start["pc"] == edited_start["pc"] == 1 and start["retired"]
    assert edited_start["line"] == start["line"] + 1
    assert "[2]" in edited_start["source"]
    assert data["cycle"] - start["cycle"] == 12
    assert edited_data["cycle"] - edited_start["cycle"] == 9


def test_uart_side_set_on_a_blocked_pull_has_no_retirement():
    r = run("uart_edges", "")
    edge, = r["edges"]["G13 TX"]
    assert edge["pc"] == 0 and edge["level"] == 1 and not edge["retired"]
    assert edge["tick"] + 2 == edge["cycle"]
