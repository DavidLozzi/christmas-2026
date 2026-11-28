from app.audio import Audio, combine_args, parse_combine_modules, parse_sinks, parse_volume

SINKS = (
    "34\talsa_output.platform-bcm2835_audio.digital-stereo\tPipeWire\ts32le 2ch 48000Hz\tSUSPENDED\n"
    "80\tbluez_output.AA_BB_CC_DD_EE_FF.1\tPipeWire\ts16le 2ch 48000Hz\tRUNNING\n"
    "81\tbluez_output.11_22_33_44_55_66.a2dp-sink\tPipeWire\ts16le 2ch 48000Hz\tIDLE\n"
)
MODULES = (
    "536870912\tmodule-always-sink\t\n"
    "536870913\tmodule-combine-sink\tsink_name=xmas_all slaves=bluez_output.AA_BB_CC_DD_EE_FF.1\t\n"
    "536870914\tmodule-combine-sink\tsink_name=other\t\n"
)


def test_parse_sinks_and_macs():
    sinks = parse_sinks(SINKS)
    assert [s.mac for s in sinks] == [None, "AA:BB:CC:DD:EE:FF", "11:22:33:44:55:66"]
    assert sinks[1].state == "RUNNING"


def test_parse_combine_modules_only_ours():
    assert parse_combine_modules(MODULES, "xmas_all") == ["536870913"]


def test_parse_volume():
    out = "Volume: front-left: 52429 /  80% / -5.81 dB,   front-right: 52429 /  80% / -5.81 dB"
    assert parse_volume(out) == 80


def test_combine_args():
    args = combine_args("xmas_all", ["a", "b"])
    assert args[:3] == ["pactl", "load-module", "module-combine-sink"]
    assert "slaves=a,b" in args and "sink_name=xmas_all" in args


async def test_rebuild_unloads_then_loads_and_sets_default(fake_runner):
    runner = fake_runner({
        ("pactl", "list", "short", "modules"): MODULES,
        ("pactl", "list", "short", "sinks"): SINKS,
    })
    slaves = await Audio("xmas_all", runner).rebuild()
    assert slaves == ["bluez_output.AA_BB_CC_DD_EE_FF.1", "bluez_output.11_22_33_44_55_66.a2dp-sink"]
    cmds = [c[1] for c in runner.calls]
    assert cmds.index("unload-module") < cmds.index("load-module") < cmds.index("set-default-sink")
    assert ("pactl", "unload-module", "536870913") in runner.calls


async def test_rebuild_with_no_speakers_loads_nothing(fake_runner):
    runner = fake_runner({("pactl", "list", "short", "sinks"): SINKS.splitlines()[0] + "\n"})
    assert await Audio("xmas_all", runner).rebuild() == []
    assert not any(c[1] == "load-module" for c in runner.calls)


async def test_set_volume_clamps(fake_runner):
    runner = fake_runner()
    assert await Audio("xmas_all", runner).set_volume(150) == 100
    assert runner.calls[-1] == ("pactl", "set-sink-volume", "xmas_all", "100%")
