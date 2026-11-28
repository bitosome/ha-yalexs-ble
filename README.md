# Yale Access Bluetooth on yalexs-ble 10

Home Assistant's built-in `yalexs_ble` integration from core **2026.11.2**, moved onto
[bitosome/yalexs-ble](https://github.com/bitosome/yalexs-ble) (upstream 10.0.0 plus one fix). Core 2026.11.2 still
ships yalexs-ble 4.1.2. It keeps the `yalexs_ble` domain, so existing Yale Access Bluetooth entries, entity IDs and
HomeKit exposure carry over. Uninstalling it brings the built-in integration back.

## Why

With 4.1.2 a lock behind a Bluetooth proxy shows:

- every lock and unlock twice (`unlocking → unlocked → unlocking → unlocked`),
- `locking → unknown` loops and `jammed` flashes while it retries,
- the door sensor about ten seconds behind the lock.

yalexs-ble 10.0.0 fixes the first two. The fork adds a door read right after the lock settles at a new position, which fixes the third.

## Changes against core 2026.11.2

- The library is bundled in `custom_components/yalexs_ble/yalexs_ble/` and imported relatively. `script/vendor-lib` copies
  it from a checkout of the fork and writes the commit to `VENDORED`. Nothing is installed with pip, so an update needs
  one restart and no internet. Core's `yale` and `august` integrations pin `yalexs-ble==4.1.2` and import it at startup,
  before a custom integration's requirement installs; as a pip requirement the fork either lost to 4.1.2 or needed two
  restarts per update.
- `manifest.json`: no library requirement, `version` for HACS.
- `lock.py`:
  - The statuses 10.0.0 can report no longer fall through to *unlocked*. `INTERNAL_FORCED_LOCKED` is locked, `UNLATCHING`
    is unlocking, and `INTEGRATED_OTHER_SYSTEM`, `MASTER_CODE_NOT_SET`, `DEFAULT_MASTER_CODE_SET`, `LOCK_NOT_HANDED` and
    `SHABBAT_MODE` are unknown.
  - `OperationFailedError` and `OperationIncompleteError` from lock, unlock and secure-mode lock become translated Home
    Assistant errors.
- `strings.json`/`translations/en.json`: the two error messages.
- `strings.json`/`translations/en.json`: the two error messages and the service texts.
- `__init__.py`, `services.yaml`: the `yalexs_ble.probe` service (admin only, response only). It returns a lock's raw
  replies to GetStatus queries and, with `gatt: true`, its GATT table. It only reads.
- The integration's debug-logging switch covers the bundled library, whose loggers sit under the integration's.

## Linus L2 battery

Not read yet. Probed on two Nordic Linus L2 locks (firmware 3.2.7) on 2026-11-28:

- No GATT Battery Service; only Generic Access, Device Information and Yale's `fe24` service.
- GetStatus `0x0F` (battery on AA locks) is not answered. Types `0x00`-`0x7F` otherwise answer zeros, except: `0x02`,
  `0x2E`, `0x2F` (lock and door), `0x09` (unread log records), `0x0A` (clock), `0x29` and `0x2A` (the same constants on
  both locks), `0x32` (5 while locked) and `0x03`.
- `0x03` (Yale-Libs/yalexs-ble#297) is not the pack voltage: it read about 14180 on one lock and 624 on the other, both
  near full, and moves a few counts either way between reads.
- Untried: the activity log's `BatteryInfo` record (millivolts, state of charge). Reading the log removes the records.
## Install

1. HACS → Custom repositories → add this repository as an Integration.
2. Download it and restart Home Assistant.

## Tests

`tests/test_lock.py` covers the status mapping and the error handling. Run it next to core's
`tests/components/yalexs_ble` (tag 2026.11.2), in a venv with `pytest-homeassistant==2026.11.2`, with this
`custom_components/yalexs_ble` copied over `homeassistant/components/yalexs_ble` and core's test imports of `yalexs_ble` pointed at
`homeassistant.components.yalexs_ble.yalexs_ble`. Result on 2026-11-28: 54 passed (core's 28 and these 26), with the stock
yalexs-ble 4.1.2 installed beside it. Against the stock `lock.py`, 12 of the lock tests fail.

## License

Apache License 2.0; the vendored code is Home Assistant's (see LICENSE).
