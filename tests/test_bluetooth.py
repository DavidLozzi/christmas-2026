from app.bluetooth import Bluetooth, parse_devices, parse_info

DEVICES = """Device 11:22:33:44:55:66 1V6 Light Show hub
Device AA:BB:CC:DD:EE:FF BCG JBL Flip 5
[CHG] Controller 00:00:00:00:00:00 Discovering: yes
"""

INFO_CONNECTED = """Device AA:BB:CC:DD:EE:FF (public)
\tName: BCG JBL Flip 5
\tAlias: BCG JBL Flip 5
\tClass: 0x00240414
\tPaired: yes
\tBonded: yes
\tTrusted: yes
\tBlocked: no
\tConnected: yes
\tUUID: Audio Sink                (0000110b-0000-1000-8000-00805f9b34fb)
"""

INFO_NEW = """Device 11:22:33:44:55:66 (public)
\tName: 1V6 Light Show hub
\tPaired: no
\tTrusted: no
\tConnected: no
"""


def test_parse_devices():
    assert parse_devices(DEVICES) == [
        ("11:22:33:44:55:66", "1V6 Light Show hub"),
        ("AA:BB:CC:DD:EE:FF", "BCG JBL Flip 5"),
    ]


def test_parse_info_connected():
    d = parse_info("AA:BB:CC:DD:EE:FF", INFO_CONNECTED)
    assert d.name == "BCG JBL Flip 5"
    assert d.paired and d.trusted and d.connected


def test_parse_info_missing():
    assert parse_info("AA:BB:CC:DD:EE:FF", "Device AA:BB:CC:DD:EE:FF not available") is None


async def test_connect_pairs_trusts_and_connects(fake_runner):
    runner = fake_runner({("bluetoothctl", "info"): INFO_NEW})
    bt = Bluetooth(runner)
    ok, _ = await bt.connect("11:22:33:44:55:66")
    verbs = [c[1] for c in runner.calls if c[0] == "bluetoothctl"]
    assert verbs.index("pair") < verbs.index("trust") < verbs.index("connect")
    assert not ok  # fake info still says not connected


async def test_connect_skips_when_already_connected(fake_runner):
    runner = fake_runner({("bluetoothctl", "info"): INFO_CONNECTED})
    ok, msg = await Bluetooth(runner).connect("AA:BB:CC:DD:EE:FF")
    assert ok and "already" in msg
    assert not any(c[1] == "pair" for c in runner.calls)


async def test_connect_all_scans_for_unknown(fake_runner):
    runner = fake_runner({
        ("bluetoothctl", "devices"): "Device AA:BB:CC:DD:EE:FF BCG JBL Flip 5\n",
        ("bluetoothctl", "info"): INFO_CONNECTED,
    })
    log = await Bluetooth(runner).connect_all(["BCG JBL Flip 5", "1V6 Light Show hub"], scan_seconds=1)
    assert any(c[:4] == ("bluetoothctl", "--timeout", "1", "scan") for c in runner.calls)
    assert any("not found" in m for m in log)
