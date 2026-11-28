"""Lock entity checks for the yalexs-ble 10.0.0 statuses and operation errors."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.components.yalexs_ble.yalexs_ble import (
    ConnectionInfo,
    DoorStatus,
    LockInfo,
    LockState,
    LockStatus,
    OperationError,
    OperationFailedError,
    OperationIncompleteError,
)

from homeassistant.components.yalexs_ble.lock import (
    YaleXSBLELock,
    YaleXSBLESecureModeLock,
)
from homeassistant.components.yalexs_ble.models import YaleXSBLEData
from homeassistant.exceptions import HomeAssistantError

LOCK_INFO = LockInfo("Yale", "Yale Linus L2", "SERIAL0001", "1.0.0")
CONNECTION_INFO = ConnectionInfo(-50)


def _state(status: LockStatus) -> LockState:
    return LockState(status, DoorStatus.CLOSED, None, None, None, None)


def _data(status: LockStatus = LockStatus.LOCKED) -> YaleXSBLEData:
    device = MagicMock()
    device.address = "AA:BB:CC:DD:EE:FF"
    device.lock_state = _state(status)
    device.lock_info = LOCK_INFO
    device.connection_info = CONNECTION_INFO
    return YaleXSBLEData("Front door", device, False)


def _entity_state(entity_cls: type, status: LockStatus) -> tuple:
    entity = entity_cls(_data(status))
    return (
        entity.is_locked,
        entity.is_locking,
        entity.is_unlocking,
        entity.is_jammed,
    )


STATUS_CASES = [
        (LockStatus.LOCKED, (True, False, False, False)),
        (LockStatus.UNLOCKED, (False, False, False, False)),
        (LockStatus.LOCKING, (False, True, False, False)),
        (LockStatus.UNLOCKING, (False, False, True, False)),
        (LockStatus.SECUREMODE, (True, False, False, False)),
        (LockStatus.INTERNAL_FORCED_LOCKED, (True, False, False, False)),
        (LockStatus.UNLATCHING, (False, False, True, False)),
        (LockStatus.UNLATCHED, (False, False, False, False)),
        (LockStatus.JAMMED, (False, False, False, True)),
        (LockStatus.UNKNOWN_01, (False, False, False, True)),
        (LockStatus.UNKNOWN_06, (False, False, False, True)),
        (LockStatus.UNKNOWN, (None, False, False, False)),
        (LockStatus.INTEGRATED_OTHER_SYSTEM, (None, False, False, False)),
        (LockStatus.MASTER_CODE_NOT_SET, (None, False, False, False)),
        (LockStatus.DEFAULT_MASTER_CODE_SET, (None, False, False, False)),
        (LockStatus.LOCK_NOT_HANDED, (None, False, False, False)),
        (LockStatus.SHABBAT_MODE, (None, False, False, False)),
    ]


@pytest.mark.parametrize(("status", "expected"), STATUS_CASES)
def test_main_lock_status_mapping(status: LockStatus, expected: tuple) -> None:
    """Every status the library can report maps to a lock state, none to a guess."""
    assert _entity_state(YaleXSBLELock, status) == expected


def test_every_status_is_mapped_by_the_test() -> None:
    """A status added to the library must be added to the mapping test."""
    assert {status for status, _ in STATUS_CASES} == set(LockStatus)


def test_secure_lock_shows_locked_only_in_secure_mode() -> None:
    """The secure-mode entity is locked for SECUREMODE, not for a plain lock."""
    assert _entity_state(YaleXSBLESecureModeLock, LockStatus.SECUREMODE)[0] is True
    assert _entity_state(YaleXSBLESecureModeLock, LockStatus.LOCKED)[0] is False


@pytest.mark.parametrize(
    ("method", "device_call"),
    [
        ("async_lock", "lock"),
        ("async_unlock", "unlock"),
    ],
)
@pytest.mark.parametrize(
    ("error", "key"),
    [
        (OperationFailedError("lock", next(iter(OperationError))), "operation_failed"),
        (OperationIncompleteError(), "operation_incomplete"),
    ],
)
async def test_operation_errors_become_home_assistant_errors(
    method: str, device_call: str, error: Exception, key: str
) -> None:
    """A failed or unconfirmed operation surfaces as a translated HA error."""
    data = _data()
    setattr(data.lock, device_call, AsyncMock(side_effect=error))
    entity = YaleXSBLELock(data)
    with pytest.raises(HomeAssistantError) as exc_info:
        await getattr(entity, method)()
    assert exc_info.value.translation_key == key
    assert exc_info.value.__cause__ is error


async def test_secure_mode_lock_wraps_errors() -> None:
    """Locking in secure mode surfaces the same translated error."""
    data = _data()
    data.lock.securemode = AsyncMock(side_effect=OperationIncompleteError())
    entity = YaleXSBLESecureModeLock(data)
    with pytest.raises(HomeAssistantError) as exc_info:
        await entity.async_lock()
    assert exc_info.value.translation_key == "operation_incomplete"


async def test_successful_operations_reach_the_lock() -> None:
    """A successful call goes straight through to the library."""
    data = _data()
    data.lock.lock = AsyncMock()
    data.lock.unlock = AsyncMock()
    entity = YaleXSBLELock(data)
    await entity.async_lock()
    await entity.async_unlock()
    data.lock.lock.assert_awaited_once()
    data.lock.unlock.assert_awaited_once()


async def test_probe_service_returns_the_locks_raw_replies(hass) -> None:
    """The probe service finds the lock by address and returns its probe result."""
    from homeassistant.components.yalexs_ble import async_setup
    from homeassistant.components.yalexs_ble.const import DOMAIN
    from homeassistant.config_entries import ConfigEntryState

    from pytest_homeassistant.common import MockConfigEntry

    assert await async_setup(hass, {})
    entry = MockConfigEntry(domain=DOMAIN, unique_id="AA:BB:CC:DD:EE:FF")
    entry.add_to_hass(hass)
    entry.mock_state(hass, ConfigEntryState.LOADED)
    data = _data()
    data.lock.probe = AsyncMock(return_value={"status": {"0x03": "bb02"}})
    entry.runtime_data = data

    result = await hass.services.async_call(
        DOMAIN,
        "probe",
        {"address": "aa:bb:cc:dd:ee:ff", "status_types": [3]},
        blocking=True,
        return_response=True,
    )

    assert result == {"status": {"0x03": "bb02"}}
    data.lock.probe.assert_awaited_once_with(
        [3], gatt=False, timeout=3.0, log_records=0
    )


async def test_battery_is_read_from_the_log_every_six_hours(hass) -> None:
    """A lock that only logs its battery gets a log consumer and a periodic read."""
    from datetime import timedelta

    from homeassistant.components.yalexs_ble import _async_read_battery_from_log
    from homeassistant.util import dt as dt_util

    from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

    entry = MockConfigEntry(domain="yalexs_ble")
    push_lock = MagicMock()
    _async_read_battery_from_log(hass, entry, push_lock)

    push_lock.register_log_record_callback.assert_called_once()
    push_lock.request_activity_drain.assert_not_called()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(hours=6, seconds=1))
    await hass.async_block_till_done()
    push_lock.request_activity_drain.assert_called_once()
