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

- `manifest.json`: requires the fork at commit `0ca8a981f2f2e1ddd5735e9235611e8d906d9cb7` and adds `version` for HACS.
- `lock.py`:
  - The statuses 10.0.0 can report no longer fall through to *unlocked*. `INTERNAL_FORCED_LOCKED` is locked, `UNLATCHING`
    is unlocking, and `INTEGRATED_OTHER_SYSTEM`, `MASTER_CODE_NOT_SET`, `DEFAULT_MASTER_CODE_SET`, `LOCK_NOT_HANDED` and
    `SHABBAT_MODE` are unknown.
  - `OperationFailedError` and `OperationIncompleteError` from lock, unlock and secure-mode lock become translated Home
    Assistant errors.
- `strings.json`/`translations/en.json`: the two error messages.
- `manifest.json` names the `yalexs_ble` logger, so the integration's debug-logging switch also covers the library.

## Linus L2 battery

The fork reads the Nordic Linus L2 (`Yale Linus L2`) battery pack: GetStatus `0x03` returns the pack voltage, and the
charge comes from a Li-ion cell curve for the 2 × 18650 pack (7.2 V nominal, 2950 mAh; 8.40 V full, 6.54 V empty).
The existing `Battery` and `Battery voltage` sensors fill in. See [Yale-Libs/yalexs-ble#297](https://github.com/Yale-Libs/yalexs-ble/issues/297).

The first commit is the unchanged core copy, so `git diff ef1994e` shows everything above.

The fork's package version is `4.1.2+yalexsble10.0.0.bitosome.1` (its `__version__` says `10.0.0+bitosome.1`). Core's
`yale` and `august` integrations pin `yalexs-ble==4.1.2`, and a 4.1.2 local version satisfies that pin. With any other
version installed, core reinstalls 4.1.2 when one of them is set up and imports it before this integration loads, so
the locks fail with `cannot import name 'OperationFailedError'`. `yale` only imports the `YaleXSBLEDiscovery` type, which
10.0.0 still has.

Home Assistant cannot check the version of a URL requirement, so it asks the package manager on every start. The
package manager sees the installed commit and does nothing.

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
