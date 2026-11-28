"""Support for Yale Access Bluetooth locks."""

from collections.abc import Awaitable
from typing import Any, override

from .yalexs_ble import (
    ConnectionInfo,
    LockInfo,
    LockState,
    LockStatus,
    OperationFailedError,
    OperationIncompleteError,
)

from homeassistant.components.lock import LockEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import YALEXSBLEConfigEntry
from .entity import YALEXSBLEEntity
from .const import DOMAIN
from .models import YaleXSBLEData

# Statuses the lock reports without saying where the bolt is.
UNKNOWN_POSITION_STATUSES = frozenset(
    {
        LockStatus.UNKNOWN,
        LockStatus.INTEGRATED_OTHER_SYSTEM,
        LockStatus.MASTER_CODE_NOT_SET,
        LockStatus.DEFAULT_MASTER_CODE_SET,
        LockStatus.LOCK_NOT_HANDED,
        LockStatus.SHABBAT_MODE,
    }
)


async def _run_operation(name: str, operation: Awaitable[None]) -> None:
    """Run a lock operation, raising a Home Assistant error when it fails."""
    try:
        await operation
    except OperationFailedError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="operation_failed",
            translation_placeholders={"operation": name, "error": str(err)},
        ) from err
    except OperationIncompleteError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="operation_incomplete",
            translation_placeholders={"operation": name},
        ) from err


async def async_setup_entry(
    hass: HomeAssistant,
    entry: YALEXSBLEConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up locks."""
    async_add_entities(
        [YaleXSBLELock(entry.runtime_data), YaleXSBLESecureModeLock(entry.runtime_data)]
    )


class YaleXSBLEBaseLock(YALEXSBLEEntity, LockEntity):
    """A yale xs ble lock."""

    _secure_mode: bool = False

    @callback
    @override
    def _async_update_state(
        self, new_state: LockState, lock_info: LockInfo, connection_info: ConnectionInfo
    ) -> None:
        """Update the state."""
        self._attr_is_locked = False
        self._attr_is_locking = False
        self._attr_is_unlocking = False
        self._attr_is_jammed = False
        lock_state = new_state.lock
        if lock_state is LockStatus.LOCKED:
            self._attr_is_locked = not self._secure_mode
        elif lock_state is LockStatus.LOCKING:
            self._attr_is_locking = True
        elif lock_state is LockStatus.UNLOCKING:
            self._attr_is_unlocking = True
        elif lock_state in (LockStatus.SECUREMODE, LockStatus.INTERNAL_FORCED_LOCKED):
            self._attr_is_locked = True
        elif lock_state in (
            LockStatus.UNKNOWN_01,
            LockStatus.UNKNOWN_06,
            LockStatus.JAMMED,
        ):
            self._attr_is_jammed = True
        elif lock_state is LockStatus.UNLATCHING:
            self._attr_is_unlocking = True
        elif lock_state in UNKNOWN_POSITION_STATUSES:
            # Reported before 10.0.0 as UNKNOWN; must not read as unlocked.
            self._attr_is_locked = None
        super()._async_update_state(new_state, lock_info, connection_info)

    @override
    async def async_unlock(self, **kwargs: Any) -> None:
        """Unlock the lock."""
        await _run_operation("unlock", self._device.unlock())


class YaleXSBLELock(YaleXSBLEBaseLock, LockEntity):
    """A yale xs ble lock not in secure mode."""

    _attr_name = None

    @override
    async def async_lock(self, **kwargs: Any) -> None:
        """Lock the lock."""
        await _run_operation("lock", self._device.lock())


class YaleXSBLESecureModeLock(YaleXSBLEBaseLock):
    """A yale xs ble lock in secure mode."""

    _attr_entity_registry_enabled_default = False
    _attr_translation_key = "secure_mode"
    _secure_mode = True

    def __init__(self, data: YaleXSBLEData) -> None:
        """Initialize the entity."""
        super().__init__(data)
        self._attr_unique_id = f"{self._device.address}_secure_mode"

    @override
    async def async_lock(self, **kwargs: Any) -> None:
        """Lock the lock."""
        await _run_operation("lock in secure mode", self._device.securemode())
