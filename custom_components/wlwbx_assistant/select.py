"""Select for WLWBX (socket-outlet lock activation)."""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import WlwbxApiError
from .entity import WlwbxEntity
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

# API-Werte (SocketOutletLockActivation-Enum);
# Bezeichnungen kommen aus den WebUI-locales (socketOutlet.activate*),
# Fallbacks unten greifen nur, wenn keine Locale-Datei geladen ist.
_LOCK_ACTIVATION_FALLBACKS = {
    "whenCableDetected": "Bei verbundenem Ladekabel",
    "duringCharging": "Während des aktiven Ladevorgangs",
}
_LOCK_ACTIVATION_LOCALE_KEYS = {
    "whenCableDetected": "activateWhenCableDetected",
    "duringCharging": "activateDuringCharging",
}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    store = hass.data[DOMAIN][entry.entry_id]
    coordinator, api = store["coordinator"], store["api"]
    async_add_entities(
        [
            SocketOutletLockActivation(coordinator, entry, api),
            RelaisSwitchSelect(coordinator, entry, api),
        ]
    )


class SocketOutletLockActivation(WlwbxEntity, SelectEntity):
    """Verriegelungsmodus der Steckdose via PUT /system/socket-outlet.

    Steckdose mit Verriegelung (Typ 2 mit Aktor) verriegelt entweder,
    sobald ein Kabel erkannt wird, oder erst während des Ladens. Nur
    ausgestattet bei Boxen mit verriegelbarer Steckdose (sonst 404 bzw.
    lockStatus notEquipped) -> Entity wird ausgeblendet.
    """

    _attr_icon = "mdi:lock-cog"
    _attr_name = "Wallbox Steckdosenverriegelung"

    def __init__(self, coordinator, entry, api) -> None:
        super().__init__(coordinator, entry, "socket_outlet_lock")
        self._api = api
        self._attr_translation_key = "socket_outlet_lock"

    # _locale kommt aus der Basisklasse WlwbxEntity (entity.py)

    def _options_map(self) -> dict[str, str]:
        """Mapping API-Wert -> lokalisierte Bezeichnung."""
        return {
            raw: self._locale("socketOutlet", key)
            or _LOCK_ACTIVATION_FALLBACKS[raw]
            for raw, key in _LOCK_ACTIVATION_LOCALE_KEYS.items()
        }

    @property
    def available(self) -> bool:
        # Kabel-Variante ohne verriegelbare Steckdose ausblenden
        outlet = self.coordinator.data.get("socket_outlet") or {}
        return outlet.get("lockStatus") not in (None, "notEquipped")

    @property
    def options(self) -> list[str]:
        return list(self._options_map().values())

    @property
    def current_option(self) -> str | None:
        raw = (self.coordinator.data.get("socket_outlet") or {}).get(
            "lockActivation"
        )
        return self._options_map().get(raw)

    async def async_select_option(self, option: str) -> None:
        raw = next(
            (k for k, v in self._options_map().items() if v == option), None
        )
        if raw is None:
            return
        try:
            await self._api.async_set_socket_outlet(raw)
        except WlwbxApiError as err:
            _LOGGER.warning("Speichern des Verriegelungsmodus fehlgeschlagen: %s", err)
            return
        await self.coordinator.async_request_refresh()


class RelaisSwitchSelect(WlwbxEntity, SelectEntity):
    """Phasenumschaltung 1-/3-phasig via /system/relais-switch/state.

    Zentraler Hebel für PV-Überschuss-Ladung: 1-phasig lädt das Fahrzeug
    schon ab ~1,4 kW effizient (knapper Überschuss-Bereich), 3-phasig
    braucht ~4 kW Startleistung, lädt dafür 3x so schnell. Option
    "Automatisch" überlässt der Box die Entscheidung.

    Der Endpoint meldet neben dem gewünschten Wert (value) auch den
    tatsächlichen Zustand (currentState), Umschaltvorgänge
    (switchInProgress) und Sperrgründe (limitationReason) – alles als
    Attribute an der Entität. Voraussetzung: Funktion ist aktiviert
    (/system/relais-switch/enabled, siehe Switch-Entität).

    Nicht implementiert (404) oder deaktiviert -> Entity ausblenden.
    """

    _attr_icon = "mdi:sine-wave"
    _attr_name = "Wallbox Phasenumschaltung"

    def __init__(self, coordinator, entry, api) -> None:
        super().__init__(coordinator, entry, "relais_switch")
        self._api = api
        self._attr_translation_key = "relais_switch"

    # Schreibbare Werte (RelaisSwitchStateWrite-Enum); Bezeichnungen aus
    # den WebUI-locales (relaisSwitch.*)
    _WRITE_VALUES = ["onePhase", "threePhase", "automatic"]
    _LOCALE_KEYS = {
        "onePhase": "onePhase",
        "threePhase": "threePhase",
        "automatic": "modeAutomatic",
    }
    _FALLBACKS = {"onePhase": "1-phasig", "threePhase": "3-phasig", "automatic": "Automatisch"}

    def _state(self) -> dict:
        return self.coordinator.data.get("relais_state") or {}

    @property
    def available(self) -> bool:
        # 404 -> ausblenden; Funktion deaktiviert -> auch ausblenden
        # (PUT würde sonst fehlschlagen). Fehlender enabled-Endpoint
        # (404 auf alter Firmware) ist harmlos: State entscheidet.
        if self.coordinator.data.get("relais_state") is None:
            return False
        enabled = self.coordinator.data.get("relais_enabled")
        if isinstance(enabled, dict) and enabled.get("enabled") is not True:
            return False
        return True

    @property
    def options(self) -> list[str]:
        return list(self._options_map().values())

    @property
    def current_option(self) -> str | None:
        # Wertebesonderheit der Box: value enthält nach dem Umschalten auf
        # "automatic" nur die aktuell gefahrene Phase (onePhase/threePhase),
        # der Automatik-Modus steht im Feld "mode". Wir zeigen dann
        # "Automatisch" an (wie die WebUI); die aktiven Phasen stehen im
        # Attribut current_state. Ohne Automatik: der gewünschte Wert.
        if self._state().get("mode") == "automatic":
            return self._options_map().get("automatic")
        return self._options_map().get(self._state().get("value"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        state = self._state()
        return {
            "value_raw": state.get("value"),
            "current_state": state.get("currentState"),
            "mode": state.get("mode"),
            "limitation_reason": state.get("limitationReason"),
        }

    async def async_select_option(self, option: str) -> None:
        raw = next(
            (k for k, v in self._options_map().items() if v == option), None
        )
        if raw is None:
            return
        try:
            await self._api.async_set_relais_state(raw)
        except WlwbxApiError as err:
            _LOGGER.warning("Speichern des Phasenmodus fehlgeschlagen: %s", err)
            return
        await self.coordinator.async_request_refresh()

    def _options_map(self) -> dict[str, str]:
        """Mapping API-Wert -> lokalisierte Bezeichnung (relaisSwitch.*)."""
        return {
            raw: self._locale("relaisSwitch", key) or self._FALLBACKS[raw]
            for raw, key in self._LOCALE_KEYS.items()
        }
