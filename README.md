# Yale Access Bluetooth on yalexs-ble 10

Home Assistant's built-in `yalexs_ble` integration from core **2026.11.2**, moved onto
[bitosome/yalexs-ble](https://github.com/bitosome/yalexs-ble) (upstream 10.0.0 plus a door fix, battery from the activity log and a probe). Core 2026.11.2 still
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

The Nordic Linus L2 (`Yale Linus L2`, 2 × 18650 Li-ion pack, 7.2 V nominal) answers no battery query, but writes a
`BatteryInfo` record to its activity log about every three hours: pack voltage, temperature and the state of charge
from its own fuel gauge. For locks the library marks as not answering the battery query, the integration registers a
log consumer and asks for a read every six hours, besides the reads that follow each lock or door change. The fork
shows the newest record on the existing `Battery` and `Battery voltage` sensors.

Reading the log removes the records from the lock, so the Yale app no longer receives the lock's history.

What was ruled out on two locks with firmware 3.2.7: there is no GATT Battery Service; GetStatus `0x0F` is not answered;
`0x03` (Yale-Libs/yalexs-ble#297) is not a voltage; no other status type from `0x00` to `0x7F` carries a battery value.

## Install

1. HACS → Custom repositories → add this repository as an Integration.
2. Download it and restart Home Assistant.

## Tests

`tests/test_lock.py` covers the status mapping and the error handling. Run it next to core's
`tests/components/yalexs_ble` (tag 2026.11.2), in a venv with `pytest-homeassistant==2026.11.2`, with this
`custom_components/yalexs_ble` copied over `homeassistant/components/yalexs_ble` and core's test imports of `yalexs_ble` pointed at
`homeassistant.components.yalexs_ble.yalexs_ble`. Result on 2026-11-28: 55 passed (core's 28 and these 27), with the stock
yalexs-ble 4.1.2 installed beside it. Against the stock `lock.py`, 12 of the lock tests fail.

## License

Apache License 2.0; the vendored code is Home Assistant's (see LICENSE).
