"""Support for WLWBX wallboxes."""
import asyncio
import logging
from datetime import timedelta

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)

from .api import (
    WlwbxApiClient,
    WlwbxApiError,
    WlwbxAuthError,
    WlwbxForbiddenError,
)
from .const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME, CONF_VERIFY_SSL, DEFAULT_SCAN_INTERVAL, DOMAIN
from .sse import WlwbxEventSubscriber

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.NUMBER, Platform.SELECT, Platform.SENSOR, Platform.SWITCH, Platform.UPDATE]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up WLWBX from a config entry."""
    api = WlwbxApiClient(
        entry.data[CONF_HOST],
        entry.data[CONF_USERNAME],
        entry.data[CONF_PASSWORD],
        verify_ssl=entry.data.get(CONF_VERIFY_SSL, True),
    )

    # Mapping API-Endpoint -> Schlüssel im Coordinator-Dict.
    # Mit None markierte Calls schlagen optional fehl (z.B. 404 je nach Modell).
    POLL_PATHS = {
        "state": "/charging/state",
        "session": "/charging/last-started-session",
        "limits": "/charging/limits",
        "user_limit_current": "/charging/user-limit-current",
        "direct_authorization": "/charging/direct-authorization",
        "relais_state": "/system/relais-switch/state",
        "relais_enabled": "/system/relais-switch/enabled",
        "free_charging": "/charging/free-charging",
        "lifetime": "/charging/lifetime-stats",
        "energy_meter": "/system/energy-meter",
        "typeplate": "/system/electronic-typeplate",
        "temperatures": "/system/device-temperatures",
        "socket_outlet": "/system/socket-outlet",
        "errors": "/system/errors",
        "charging_curve": "/dashboard/charging-curve",
        "update_info": "/system/update/info",
        "update_progress": "/system/update/progress",
    }
    REQUIRED = {"state", "limits", "direct_authorization"}

    # DTC-Beschreibungen (WebUI-locales) einmalig laden und im
    # Coordinator bereitstellen. Optional, kein harter Fehler.
    # Die WebUI der Box unterstützt 23 Sprachen (locales/default/*.json:
    # bg, hr, cs, da, nl, en, et, fi, fr, de, el, hu, it, lv, lt, no, pl,
    # pt, ro, sk, sl, es, sv). Wir versuchen: HA-Sprache -> Primärsprach-
    # Anteil ("de-DE" -> "de") -> Alias-Mapping -> "en" als Fallback.
    # Erste erfolgreich geladene Datei gewinnt.
    #
    # HA-Codes, die die Box anders nennt: Norwegisch ist in HA "nb"/"nn",
    # die Box nutzt "no".
    BOX_LANGUAGE_ALIASES = {"nb": "no", "nn": "no"}
    ha_language = (hass.config.language or "en").lower()
    candidates = [ha_language]
    if "-" in ha_language:
        primary = ha_language.split("-")[0]
        if primary not in candidates:
            candidates.append(primary)
    candidates.extend(
        BOX_LANGUAGE_ALIASES[c]
        for c in list(candidates)
        if c in BOX_LANGUAGE_ALIASES and BOX_LANGUAGE_ALIASES[c] not in candidates
    )
    if "en" not in candidates:
        candidates.append("en")
    LOCALES: dict = {}
    for lang in candidates:
        try:
            data = await api.async_get_locale(lang)
        except (WlwbxApiError, aiohttp.ClientError, asyncio.TimeoutError) as err:
            # Locale-Datei ist optional: Verbindungsprobleme beim Setup
            # hier nicht hochreichen (sonst bricht das Setup komplett),
            # sondern ohne Übersetzungen weitermachen.
            _LOGGER.debug(
                "locales/default/%s.json nicht verfügbar: %s", lang, err
            )
            data = None
        if data is not None:
            LOCALES[lang] = data
            break
    if not LOCALES:
        _LOGGER.debug(
            "Keine WebUI-locales geladen – Werte werden roh (API-Werte) angezeigt"
        )

    async def async_update_data() -> dict:
        data: dict = {"locales": LOCALES}
        for key, path in POLL_PATHS.items():
            try:
                data[key] = await api.async_get(path)
            except WlwbxAuthError as err:
                # Zugangsdaten gelten nicht mehr -> Reauth-Flow starten
                # statt alle 30 s mit dem alten Passwort anzulaufen.
                # Wichtig: 403 (WlwbxForbiddenError) fällt hier NICHT rein.
                raise ConfigEntryAuthFailed(
                    "Anmeldung abgelehnt – Zugangsdaten geändert? Reauth nötig."
                ) from err
            except WlwbxForbiddenError as err:
                # Rollen-/Firmware-Sperre: Pfad existiert, darf aber (noch)
                # nicht beantwortet werden -> KEIN Reauth auslösen.
                # Required endpoints: wie 500 behandeln (nicht halbtot laufen)
                if key in REQUIRED:
                    raise UpdateFailed(
                        f"{path}: 403 – Rolle nicht berechtigt: {err}"
                    ) from err
                data[key] = None
                _LOGGER.debug(
                    "%s verweigert (403, Rolle/Firmware): %s", path, err
                )
            except WlwbxApiError as err:
                if key in REQUIRED:
                    raise UpdateFailed(str(err)) from err
                _LOGGER.debug("%s nicht verfügbar: %s", path, err)
                data[key] = None
        return data

    coordinator = DataUpdateCoordinator(
        hass,
        logger=_LOGGER,
        name=DOMAIN,
        update_method=async_update_data,
        update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL),
    )

    try:
        await coordinator.async_config_entry_first_refresh()
    except ConfigEntryAuthFailed:
        await api.close()
        raise
    except ConfigEntryNotReady:
        # async_config_entry_first_refresh verpackt UpdateFailed bereits
        # selbst in ConfigEntryNotReady -> hier nur noch den Client
        # schließen, sonst bleibt bei jedem Setup-Retry eine Session
        # zurück. Re-Raise: HA wiederholt das Setup automatisch.
        await api.close()
        raise

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = {
        "api": api,
        "coordinator": coordinator,
    }

    # SSE-Stream für Echtzeitwerte starten (Polling bleibt als Fallback)
    subscriber = WlwbxEventSubscriber(api, coordinator)
    hass.data[DOMAIN][entry.entry_id]["subscriber"] = subscriber
    entry.async_create_background_task(
        hass, subscriber.start(), f"{DOMAIN}-sse-{entry.entry_id}"
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(
        entry, PLATFORMS
    )
    if unload_ok:
        store = hass.data[DOMAIN].pop(entry.entry_id)
        await store["subscriber"].astop()
        await store["api"].close()
    return unload_ok
