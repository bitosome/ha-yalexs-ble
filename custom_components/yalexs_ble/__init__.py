"""The Yale Access Bluetooth integration."""

from datetime import datetime, timedelta

from .yalexs_ble import (
    AuthError,
    ConnectionInfo,
    LockInfo,
    LockState,
    LogRecord,
    PushLock,
    YaleXSBLEError,
    close_stale_connections_by_address,
    local_name_is_unique,
)

from bleak import BleakError
import probatio

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothReachabilityIntent
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import (
    CALLBACK_TYPE,
    CoreState,
    Event,
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryNotReady,
    HomeAssistantError,
    ServiceValidationError,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.typing import ConfigType

from .config_cache import async_get_validated_config
from .const import (
    CONF_ALWAYS_CONNECTED,
    CONF_KEY,
    CONF_LOCAL_NAME,
    CONF_SLOT,
    DEVICE_TIMEOUT,
    DOMAIN,
)
from .models import YaleXSBLEData
from .util import async_find_existing_service_info, bluetooth_callback_matcher

type YALEXSBLEConfigEntry = ConfigEntry[YaleXSBLEData]


PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.LOCK,
    Platform.SENSOR,
]


CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

# A lock logs a battery record about every three hours.
BATTERY_LOG_READ_INTERVAL = timedelta(hours=6)

SERVICE_PROBE = "probe"
ATTR_STATUS_TYPES = "status_types"
ATTR_GATT = "gatt"
ATTR_TIMEOUT = "timeout"
ATTR_LOG_RECORDS = "log_records"
PROBE_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_ADDRESS): str,
        probatio.Optional(ATTR_STATUS_TYPES, default=list): [
            probatio.All(int, probatio.Range(min=0, max=255))
        ],
        probatio.Optional(ATTR_GATT, default=False): bool,
        probatio.Optional(ATTR_TIMEOUT, default=3.0): probatio.All(
            probatio.Coerce(float), probatio.Range(min=0.5, max=4.5)
        ),
        probatio.Optional(ATTR_LOG_RECORDS, default=0): probatio.All(
            int, probatio.Range(min=0, max=200)
        ),
    }
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the diagnostic probe service."""

    async def _async_probe(call: ServiceCall) -> ServiceResponse:
        """Return one lock's raw GetStatus replies, GATT table and log records."""
        address = call.data[CONF_ADDRESS].upper()
        for entry in hass.config_entries.async_entries(DOMAIN):
            if (
                entry.state is ConfigEntryState.LOADED
                and entry.runtime_data.lock.address.upper() == address
            ):
                break
        else:
            raise ServiceValidationError(f"No loaded lock with address {address}")
        try:
            return await entry.runtime_data.lock.probe(
                call.data[ATTR_STATUS_TYPES],
                gatt=call.data[ATTR_GATT],
                timeout=call.data[ATTR_TIMEOUT],
                log_records=call.data[ATTR_LOG_RECORDS],
            )
        except (YaleXSBLEError, TimeoutError, BleakError) as err:
            raise HomeAssistantError(f"Probe failed: {err!r}") from err

    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_PROBE,
        _async_probe,
        schema=PROBE_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    return True


@callback
def _async_read_battery_from_log(
    hass: HomeAssistant, entry: YALEXSBLEConfigEntry, push_lock: PushLock
) -> None:
    """Read the battery of a lock that answers no battery query but logs it.

    The library takes it from the BatteryInfo records of the activity log,
    which it only reads for a registered consumer. Reading empties the log.
    """

    async def _async_log_record(record: LogRecord, backlog: bool) -> None:
        """Consume a record; the library applies the battery ones."""

    entry.async_on_unload(push_lock.register_log_record_callback(_async_log_record))

    @callback
    def _async_request_read(now: datetime) -> None:
        push_lock.request_activity_drain()

    entry.async_on_unload(
        async_track_time_interval(hass, _async_request_read, BATTERY_LOG_READ_INTERVAL)
    )


async def async_setup_entry(hass: HomeAssistant, entry: YALEXSBLEConfigEntry) -> None:
    """Set up Yale Access Bluetooth from a config entry."""
    local_name = entry.data[CONF_LOCAL_NAME]
    address = entry.data[CONF_ADDRESS]
    key = entry.data[CONF_KEY]
    slot = entry.data[CONF_SLOT]
    has_unique_local_name = local_name_is_unique(local_name)
    always_connected = entry.options.get(CONF_ALWAYS_CONNECTED, False)
    push_lock = PushLock(
        local_name, address, None, key, slot, always_connected=always_connected
    )
    id_ = local_name if has_unique_local_name else address
    push_lock.set_name(f"{entry.title} ({id_})")

    # Ensure any lingering connections are closed since the device may not be
    # advertising when its connected to another client which will prevent us
    # from setting the device and setup will fail.
    await close_stale_connections_by_address(address)

    @callback
    def _async_update_ble(
        service_info: bluetooth.BluetoothServiceInfoBleak,
        change: bluetooth.BluetoothChange,
    ) -> None:
        """Update from a ble callback."""
        push_lock.update_advertisement(service_info.device, service_info.advertisement)

    shutdown_callback: CALLBACK_TYPE | None = await push_lock.start()

    @callback
    def _async_shutdown(event: Event | None = None) -> None:
        nonlocal shutdown_callback
        if shutdown_callback:
            shutdown_callback()
            shutdown_callback = None

    entry.async_on_unload(_async_shutdown)

    # We may already have the advertisement, so check for it.
    if service_info := async_find_existing_service_info(hass, local_name, address):
        push_lock.update_advertisement(service_info.device, service_info.advertisement)
    elif hass.state is CoreState.starting:
        # If we are starting and the advertisement is not found, do not delay
        # the setup. We will wait for the advertisement to be found and then
        # discovery will trigger setup retry.
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="device_not_advertising",
            translation_placeholders={
                "local_name": local_name,
                "address": address,
                "reason": bluetooth.async_address_reachability_diagnostics(
                    hass,
                    address.upper(),
                    BluetoothReachabilityIntent.CONNECTION,
                ),
            },
        )

    entry.async_on_unload(
        bluetooth.async_register_callback(
            hass,
            _async_update_ble,
            bluetooth_callback_matcher(local_name, push_lock.address),
            bluetooth.BluetoothScanningMode.PASSIVE,
        )
    )

    try:
        await _async_wait_for_first_update(push_lock, local_name)
    except ConfigEntryAuthFailed:
        # If key has rotated, try to fetch it from the cache
        # and update
        if (validated_config := async_get_validated_config(hass, address)) and (
            validated_config.key != entry.data[CONF_KEY]
            or validated_config.slot != entry.data[CONF_SLOT]
        ):
            assert shutdown_callback is not None
            shutdown_callback()
            push_lock.set_lock_key(validated_config.key, validated_config.slot)
            shutdown_callback = await push_lock.start()
            await _async_wait_for_first_update(push_lock, local_name)
            # If we can use the cached key and slot, update the entry.
            hass.config_entries.async_update_entry(
                entry,
                data={
                    **entry.data,
                    CONF_KEY: validated_config.key,
                    CONF_SLOT: validated_config.slot,
                },
            )
        else:
            raise

    entry.runtime_data = YaleXSBLEData(entry.title, push_lock, always_connected)

    if (lock_info := push_lock.lock_info) and not lock_info.battery_reporting:
        _async_read_battery_from_log(hass, entry, push_lock)

    @callback
    def _async_device_unavailable(
        _service_info: bluetooth.BluetoothServiceInfoBleak,
    ) -> None:
        """Handle device not longer being seen by the bluetooth stack."""
        push_lock.reset_advertisement_state()

    entry.async_on_unload(
        bluetooth.async_track_unavailable(
            hass, _async_device_unavailable, push_lock.address
        )
    )

    @callback
    def _async_state_changed(
        new_state: LockState, lock_info: LockInfo, connection_info: ConnectionInfo
    ) -> None:
        """Handle state changed."""
        if new_state.auth and not new_state.auth.successful:
            entry.async_start_reauth(hass)

    entry.async_on_unload(push_lock.register_callback(_async_state_changed))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _async_shutdown)
    )


async def _async_wait_for_first_update(push_lock: PushLock, local_name: str) -> None:
    """Wait for the first update from the push lock."""
    try:
        await push_lock.wait_for_first_update(DEVICE_TIMEOUT)
    except AuthError as ex:
        raise ConfigEntryAuthFailed(str(ex)) from ex
    except (YaleXSBLEError, TimeoutError) as ex:
        raise ConfigEntryNotReady(
            f"{ex}; Try moving the Bluetooth adapter closer to {local_name}"
        ) from ex


async def async_unload_entry(hass: HomeAssistant, entry: YALEXSBLEConfigEntry) -> None:
    """Unload a config entry."""
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
