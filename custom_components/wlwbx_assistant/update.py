"""Update entity for WLWBX firmware updates."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

import aiohttp

from homeassistant.components.update import (
    UpdateEntity,
    UpdateEntityFeature,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import WlwbxEntity
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

# UpdateProgress.state -> HA in_progress
INSTALLING_STATES = {"installing", "rebooting"}
DOWNLOADING_STATES = {"downloadingFromBackend"}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    store = hass.data[DOMAIN][entry.entry_id]
    coordinator, api = store["coordinator"], store["api"]
    async_add_entities([WlwbxUpdateEntity(coordinator, entry, api)])


class WlwbxUpdateEntity(WlwbxEntity, UpdateEntity):
    """Firmware-Update der Wallbox via /system/update/*."""

    _attr_name = "Wallbox Firmware"
    _attr_title = "Wallbox Firmware"
    _attr_translation_key = "firmware"

    def __init__(self, coordinator, entry, api) -> None:
        super().__init__(coordinator, entry, "firmware")
        self._api = api
        # Install-Feature aktiviert (Test auf realer Hardware): Die Box
        # meldet availableUpdate -> HA zeigt "Update verfügbar", der
        # Install-Button löst Download + Installation aus. Ablauf siehe
        # async_install. Während der Installation rebootet die Box ->
        # HA reconnectet automatisch (ConfigEntryNotReady).
        self._attr_supported_features = (
            UpdateEntityFeature.INSTALL
            | UpdateEntityFeature.PROGRESS
            | UpdateEntityFeature.SPECIFIC_VERSION
            # RELEASE_NOTES bewusst NICHT: ohne async_release_notes würde
            # der Klick auf "Mehr erfahren" mit NotImplementedError
            # crashen. Der Changelog erscheint bereits als release_summary.
        )

    def _info(self) -> dict[str, Any]:
        return self.coordinator.data.get("update_info") or {}

    def _progress(self) -> dict[str, Any]:
        return self.coordinator.data.get("update_progress") or {}

    @property
    def installed_version(self) -> str | None:
        # Aktuell installierte Version: aus lastUpdate, sonst aus dem Typeplate
        last = self._info().get("lastUpdate")
        if last and last.get("version"):
            return last["version"]
        typeplate = self.coordinator.data.get("typeplate") or {}
        return typeplate.get("bundleVersion")

    @property
    def latest_version(self) -> str | None:
        # Laufendes Update hat Vorrang, dann verfügbares Update.
        # Ohne Update: installierte Version zeigen -> "auf dem neuesten Stand".
        progress_state = self._progress().get("state")
        if progress_state in ("pending", "installing", "rebooting"):
            running = self._info().get("runningUpdate") or {}
            return running.get("version") or self.installed_version
        available = (self._info().get("availableUpdate") or {}).get("version")
        if available:
            return available
        return self.installed_version

    @property
    def release_summary(self) -> str | None:
        info = self._info()
        source = (
            info.get("runningUpdate") or info.get("availableUpdate") or {}
        )
        changelog = source.get("changelog")
        # Sicherheitswarnung der Box (softwareUpdate.swWarningDesc, in den
        # WebUI-locales enthalten und damit in jeder Box-Sprache): "Um
        # eine Beschädigung der Wallbox zu vermeiden, darf während eines
        # Software Updates die Wallbox nicht ausgeschaltet oder von der
        # Stromquelle getrennt werden." ... wie beim Shelly-Update-Dialog.
        warning = self._locale("softwareUpdate", "swWarningDesc")
        parts = [p for p in (warning, changelog) if p]
        return "\n\n".join(parts) or None

    @property
    def in_progress(self) -> bool | int:
        state = self._progress().get("state")
        if state in DOWNLOADING_STATES or state in INSTALLING_STATES:
            # Balken 0-100 % in beiden Phasen (wie die WebUI). Das
            # Status-Label ("Wird installiert") ist eine feste HA-Kern-
            # Übersetzung und lässt sich von der Integration nicht
            # ändern - die Unterscheidung Download/Installation steht
            # als Attribut "phase" zur Verfügung.
            return self._progress().get("progress", 0)
        return False

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "phase": self._progress().get("state"),
            "progress_raw": self._progress().get("progress"),
        }

    # async_install: Install-Flow nach Spec. Die Box hat zwei Zustände:
    # "readyToDownload" (Update-Datei noch nicht auf der Box) -> erst
    # POST /system/update/download, dann POST /system/update/exec.
    # Die Installation selbst rebootet die Box; HA verbindet sich nach
    # dem Neustart automatisch wieder. Fortschritt kommt über das
    # SSE-Event updateProgressUpdate (state/progress) und das Polling.
    async def async_install(
        self, version: str | None, backup: bool, **kwargs: Any
    ) -> None:
        """Install-Flow gemäß UpdateProgress-State-Machine der Spec.

        POST /download liefert 200, sobald der Download GESTARTET ist -
        er läuft asynchron weiter (downloadingFromBackend). Exec
        installiert die AUF DER BOX LIEGENDE Datei; rufen wir exec zu
        früh auf, nimmt die Box das alte Image -> "Downgrade angefordert"
        (DTC 0x403006) / "Image ungültig" (0x403003). Deshalb: download
        -> auf state "pending" warten -> exec.
        """
        progress = await self._api.async_get_update_progress() or {}
        state = progress.get("state")

        if state == "readyToDownload":
            _LOGGER.info(
                "WLWBX: Update-Datei wird vom Backend geladen (download)..."
            )
            await self._api.async_download_update()
            # Asynchronen Download abwarten (max. 15 min)
            deadline = 15 * 60
            waited = 0
            while waited < deadline:
                await asyncio.sleep(5)
                waited += 5
                progress = await self._api.async_get_update_progress() or {}
                state = progress.get("state")
                _LOGGER.debug("WLWBX Update-Download: %s (%s s)", state, waited)
                if state == "pending":
                    break
                if state in ("downloadFromBackendFailed", "installFailed"):
                    raise HomeAssistantError(
                        f"Update-Download fehlgeschlagen: {state}"
                    )
            else:
                raise HomeAssistantError(
                    "Update-Download nach 15 Minuten nicht abgeschlossen "
                    f"(letzter Zustand: {state})"
                )
        elif state in ("downloadingFromBackend",):
            # Läuft schon (z.B. zweiter Klick) -> ebenfalls abwarten
            deadline = 15 * 60
            waited = 0
            while waited < deadline:
                await asyncio.sleep(5)
                waited += 5
                progress = await self._api.async_get_update_progress() or {}
                state = progress.get("state")
                if state in ("pending", "installFailed", "downloadFromBackendFailed"):
                    break
            if state != "pending":
                raise HomeAssistantError(
                    f"Update-Download nicht abgeschlossen: {state}"
                )

        _LOGGER.info("WLWBX: Update-Installation wird gestartet (exec)...")
        try:
            await self._api.async_exec_update()
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            # ERWARTETER Fall: Die Box beginnt sofort mit der Installation
            # bzw. dem Reboot und kappt die Verbindung, noch während die
            # exec-Antwort unterwegs ist. Das ist KEIN Fehler - ohne diesen
            # Catch zeigt HA irreführend "Update konnte nicht gestartet
            # werden: cannot connect to the host".
            _LOGGER.info(
                "WLWBX: Verbindung beim Starten der Installation abgebrochen "
                "- die Box installiert/rebootet bereits (%s)", err
            )
        # Ab hier übernimmt die Box: pending -> installing -> rebooting,
        # Fortschritt per SSE-Event updateProgressUpdate und Polling.
