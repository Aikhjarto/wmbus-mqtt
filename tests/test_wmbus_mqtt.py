"""Tests for wmbus-mqtt without radio or broker: build an encrypted wM-Bus
telegram (security mode 5) with a made-up key and decode it.
Run: python3 -m unittest discover -s tests"""
import importlib.machinery
import importlib.util
import os
import unittest

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("wmbus_mqtt", os.path.join(HERE, "..", "wmbus-mqtt"))
spec = importlib.util.spec_from_loader("wmbus_mqtt", loader)
wm = importlib.util.module_from_spec(spec)
loader.exec_module(wm)

KEY = bytes(range(16))
METER = "12345678"


def telegram(records, key=KEY, meter=METER, acc=0x42, mode=5, ci=0x7A):
    """L C M(2) A(id LE, ver, type) CI acc status CW(2) + encrypted 2F2F+records."""
    plain = b"\x2f\x2f" + records
    plain += b"\x2f" * (-len(plain) % 16)
    head = bytes([0x44, 0x2D, 0x2C, 0x4E]) + bytes.fromhex(meter)[::-1] + bytes([0x01, 0x02])
    cw = (mode << 8) | ((len(plain) // 16) << 4)
    iv = head[2:10] + bytes([acc]) * 8
    enc = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    body = enc.update(plain) + enc.finalize()
    return head + bytes([ci, acc, 0x00]) + cw.to_bytes(2, "little") + body


RECORDS = (bytes([0x04, 0x03]) + (1234567).to_bytes(4, "little")           # energy import 1234.567 kWh
           + bytes([0x04, 0x83, 0x3C]) + (89012).to_bytes(4, "little")     # energy export 89.012 kWh
           + bytes([0x04, 0x2B]) + (1500).to_bytes(4, "little")            # power import 1500 W
           + bytes([0x04, 0xAB, 0x3C]) + (200).to_bytes(4, "little")       # power export 200 W
           + bytes([0x0C, 0x78, 0x78, 0x56, 0x34, 0x12])                   # serial 12345678 (BCD)
           + bytes([0x44, 0x03]) + (999).to_bytes(4, "little"))            # storage 1: ignored


class Decode(unittest.TestCase):
    def test_values(self):
        status, v = wm.decode(telegram(RECORDS), KEY, METER)
        self.assertEqual(status, "ok")
        self.assertAlmostEqual(v["energy_import"], 1234.567)
        self.assertAlmostEqual(v["energy_export"], 89.012)
        self.assertEqual(v["power_import"], 1500)
        self.assertEqual(v["power_export"], 200)
        self.assertEqual(v["power_net"], 1300)
        self.assertEqual(v["serial"], "12345678")
        self.assertEqual(v["access_number"], 0x42)
        self.assertNotIn(999 / 1000.0, v.values())

    def test_wrong_key(self):
        self.assertEqual(wm.decode(telegram(RECORDS), bytes(16), METER), ("badkey", None))

    def test_foreign_meter(self):
        self.assertEqual(wm.decode(telegram(RECORDS, meter="87654321"), KEY, METER), ("foreign", None))

    def test_other_mode_and_ci(self):
        self.assertEqual(wm.decode(telegram(RECORDS, mode=7), KEY, METER)[0], "mode 7")
        self.assertEqual(wm.decode(telegram(RECORDS, ci=0x72), KEY, METER)[0], "ci 0x72")

    def test_short(self):
        self.assertEqual(wm.decode(b"\x00" * 10, KEY, METER), ("short", None))
        self.assertEqual(wm.decode(telegram(RECORDS)[:-5], KEY, METER), ("short", None))


class Records(unittest.TestCase):
    def test_bcd(self):
        self.assertEqual(wm.bcd(bytes([0x78, 0x56, 0x34, 0x12])), 12345678)

    def test_datetime(self):
        # 2026-12-17 21:30:15: sec, min, hour, day | year low bits << 5, month | year high bits << 4
        y = 26
        b = bytes([15, 30, 21, 17 | ((y & 0x07) << 5), 12 | ((y & 0x78) << 1), 0])
        self.assertEqual(wm.type_i_datetime(b), "2026-12-17 21:30:15")
        self.assertEqual(wm.parse_records(bytes([0x06, 0x6D]) + b)["meter_time"], "2026-12-17 21:30:15")

    def test_manufacturer_data_stops(self):
        self.assertEqual(wm.parse_records(bytes([0x0F, 0x04, 0x03, 1, 2, 3, 4])), {})


if __name__ == "__main__":
    unittest.main()
