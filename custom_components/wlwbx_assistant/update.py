"""Update entity for WLWBX firmware updates."""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.update import (
    UpdateEntity,
    UpdateEntityFeature,
)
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
        return changelog

    @property
    def in_progress(self) -> bool | int:
        state = self._progress().get("state")
        if state in INSTALLING_STATES or state in DOWNLOADING_STATES:
            return self._progress().get("progress", 0)
        return False

    # async_install: Install-Flow nach Spec. Die Box hat zwei Zustände:
    # "readyToDownload" (Update-Datei noch nicht auf der Box) -> erst
    # POST /system/update/download, dann POST /system/update/exec.
    # Die Installation selbst rebootet die Box; HA verbindet sich nach
    # dem Neustart automatisch wieder. Fortschritt kommt über das
    # SSE-Event updateProgressUpdate (state/progress) und das Polling.
    async def async_install(
        self, version: str | None, backup: bool, **kwargs: Any
    ) -> None:
        progress_state = self._progress().get("state")
        if progress_state == "readyToDownload":
            _LOGGER.info(
                "WLWBX: Update-Datei wird vom Backend geladen (download)..."
            )
            await self._api.async_download_update()
        _LOGGER.info("WLWBX: Update-Installation wird gestartet (exec)...")
        await self._api.async_exec_update()
        # Fortschritt über SSE/Polling; kein forciertes Refresh nötig,
        # die Box meldet den Übergang selbst.
