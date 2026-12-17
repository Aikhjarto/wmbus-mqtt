# wmbus-mqtt

Read an encrypted wireless M-Bus electricity meter (mode T1, 868.95 MHz, security
mode 5 / AES-128-CBC) with an RTL-SDR stick and publish its values to MQTT, with
Home Assistant MQTT discovery.

```
rtl_sdr -f 868.95M -s 1600000 -g 49.6 - | rtl_wmbus -f | wmbus-mqtt -> MQTT
```

`wmbus-mqtt` starts both programs itself, decrypts the telegrams of one meter and
publishes:

- `wmbus/<meter>/state`: JSON with `energy_import`, `energy_export` (kWh),
  `power_import`, `power_export`, `power_net` (W), `rssi`, `meter_time`,
  `access_number`, `serial` (as far as the meter sends them)
- `wmbus/<meter>/status`: `online` / `offline` (retained, last will)
- Home Assistant discovery configs under `homeassistant/sensor/wmbus_<meter>/...`
  (sensor names are German; `--no-discovery` turns this off)

A telegram received twice (by both decoders of rtl_wmbus) is published once.
Without a valid telegram for `--stall` seconds (default 300) it exits, so that
systemd restarts it together with the SDR pipeline. Telegram statistics are
logged once an hour.

Tested with an NES 83334 meter of an Austrian grid operator (one telegram every
5 s); other meters of this kind (CI 0x7A, mode 5) should work if their records use
the standard VIFs for energy and power.

## Requirements

- `rtl_sdr` (rtl-sdr) and `rtl_wmbus` from
  [xaelsouth/rtl-wmbus](https://github.com/xaelsouth/rtl-wmbus) (default path
  `/usr/local/bin/rtl_wmbus`, see `--rtl-wmbus`)
- Python 3 with paho-mqtt (2.x) and cryptography
- the meter's AES key from the grid operator (32 hex characters)

## Installation

```
install -m 755 wmbus-mqtt /usr/local/sbin/
install -m 644 wmbus-mqtt.service /etc/systemd/system/
install -d -m 700 /etc/wmbus-mqtt
install -m 600 /dev/null /etc/wmbus-mqtt/key        # then write the key into it
install -m 644 options.example /etc/wmbus-mqtt/options   # set meter and broker
systemctl daemon-reload && systemctl enable --now wmbus-mqtt
```

The meter address is the 8 hex digits rtl_wmbus prints for it. The unit runs with
`DynamicUser=yes` in the group `rtlsdr` (owner group of the stick's USB device,
e.g. from the rtl-sdr udev rules) and gets the key as systemd credential `key`;
outside systemd use `--key-file`. The key is never logged. Stop the service
before using the stick for anything else.

## CPU time

rtl_wmbus demodulates all 1.6 million samples per second and by default runs the
T1/C1 and the S1 chain side by side. For a T1 meter, `--rtl-wmbus-args=-pS`
switches the S1 chain off, and `-a` uses a faster, less exact atan for the FM
demodulator. Measured over 5 minutes each with the meter above (one telegram every
5 s): default 26.6 % of one core, `-pS` 16.3 %, `-apS` 12.8 %, no telegrams lost.

## Tests

`python3 -m unittest discover -s tests` decodes synthetic encrypted telegrams
(made-up key and meter); no radio or broker needed.

## License

GPL-2.0, see [LICENSE](LICENSE).
