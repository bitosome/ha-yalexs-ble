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

- `manifest.json`: requires the fork at commit `f5f3ff87e0aa7022a39b669e82be735ab809df25` and adds `version` for HACS.
- `lock.py`:
  - The statuses 10.0.0 can report no longer fall through to *unlocked*. `INTERNAL_FORCED_LOCKED` is locked, `UNLATCHING`
    is unlocking, and `INTEGRATED_OTHER_SYSTEM`, `MASTER_CODE_NOT_SET`, `DEFAULT_MASTER_CODE_SET`, `LOCK_NOT_HANDED` and
    `SHABBAT_MODE` are unknown.
  - `OperationFailedError` and `OperationIncompleteError` from lock, unlock and secure-mode lock become translated Home
    Assistant errors.
- `strings.json`/`translations/en.json`: the two error messages.
- `manifest.json` names the `yalexs_ble` logger, so the integration's debug-logging switch also covers the library.

## Linus L2 battery

Still not read. Status `0x03` (Yale-Libs/yalexs-ble#297) was tried on two Nordic Linus L2 locks with firmware 3.2.7
and returned values that are not the pack voltage (14182 and 624 with both packs near full), so it was reverted.

## Install

1. HACS → Custom repositories → add this repository as an Integration.
2. Download it and restart Home Assistant.

## Tests

`tests/test_lock.py` covers the status mapping and the error handling. Run it next to core's
`tests/components/yalexs_ble` (tag 2026.11.2), in a venv with `pytest-homeassistant==2026.11.2`, with this
`custom_components/yalexs_ble` copied over `homeassistant/components/yalexs_ble` and the fork installed. Result on
2026-11-28: 53 passed (core's 28 and these 25). Against the stock `lock.py`, 12 of the 25 fail.

## License

Apache License 2.0; the vendored code is Home Assistant's (see LICENSE).
