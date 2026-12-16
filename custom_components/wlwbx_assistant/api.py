"""Async REST client for the WLWBX API v2."""
import logging
from json import loads as json_loads
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)


def _build_base_url(host: str) -> str:
    """Scheme ergänzen, falls nur IP/Hostname eingegeben wurde.

    Standard ist https:// (Wallbox nutzt selbstsigniertes Zertifikat,
    verify_ssl ist im Setup standardmäßig aus). http:// muss explizit
    angegeben werden.
    """
    if not host.startswith(("http://", "https://")):
        host = "https://" + host
    return host.rstrip("/") + "/api/v2"


class WlwbxApiError(Exception):
    """Base exception."""


class WlwbxAuthError(WlwbxApiError):
    """Anmeldung fehlgeschlagen (401 beim Login) -> Reauth ist die Lösung."""


class WlwbxForbiddenError(WlwbxApiError):
    """Auth ok, aber Endpoint verweigert (403: Rolle/Firmware/Backend-Sperre).

    NICHT als Auth-Fehler behandeln: Ein Reauth mit korrektem Passwort
    ändert daran nichts (siehe Reboot-403 auf realer Hardware). Optional
    endpunkt -> Entity einfach ausblenden.
    """


class WlwbxApiClient:
    """Wraps the wallbox REST API with automatic JWT login/refresh."""

    def __init__(
        self, host: str, username: str, password: str, verify_ssl: bool = True
    ) -> None:
        self._base = _build_base_url(host)
        self._username = username
        self._password = password
        self._verify_ssl = verify_ssl
        self._token: str | None = None
        self._session: aiohttp.ClientSession | None = None
        self._locales: dict[str, dict[str, Any]] = {}

    async def _ensure_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            connector = aiohttp.TCPConnector(ssl=self._verify_ssl)
            self._session = aiohttp.ClientSession(
                connector=connector,
                timeout=aiohttp.ClientTimeout(total=10),
            )
        return self._session

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()
        self._token = None

    # --- für SSE-Subscriber zugängliche Interna ----------------------
    @property
    def base_url(self) -> str:
        """Basis-URL inkl. /api/v2 (für z.B. /events-Stream)."""
        return self._base

    @property
    def token(self) -> str | None:
        """Aktueller Bearer-Token (None = nicht eingeloggt)."""
        return self._token

    @property
    def verify_ssl(self) -> bool:
        return self._verify_ssl

    @property
    def _origin(self) -> str:
        """URL ohne /api/v2 (für statische WebUI-Dateien wie /locales/...)."""
        return self._base.removesuffix("/api/v2")

    async def async_get_locale(self, lang: str = "de") -> dict[str, Any] | None:
        """Lädt (und cached) die WebUI-Übersetzungsdatei locales/default/<lang>.json.

        Nicht Teil der OpenAPI-Spec; enthält u.a. faultManagement.errorCause
        mit den DTC-Beschreibungen. Liefert None, wenn die Datei fehlt oder
        kein JSON ist (je nach Modell/Firmware verfügbar).
        """
        cached = self._locales.get(lang)
        if cached is not None:
            return cached
        # Manche Firmware leitet unauthentifizierte Anfragen auf die
        # WebUI-Startseite um -> Token mitgeben, falls schon eingeloggt.
        if self._token is None:
            try:
                await self.async_login()
            except WlwbxApiError:
                pass  # Locale laden ist optional
        headers = {}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        session = await self._ensure_session()
        url = f"{self._origin}/locales/default/{lang}.json"
        async with session.get(url, headers=headers) as resp:
            if resp.status != 200:
                _LOGGER.debug("Locale %s nicht verfügbar: HTTP %s", lang, resp.status)
                return None
            try:
                # content_type=None: manche Firmware liefert die Datei
                # mit text/html aus -> trotzdem parsen, nur echtes
                # ungültiges JSON führt zum Abbruch.
                data = await resp.json(content_type=None)
            except ValueError:
                _LOGGER.debug("Locale %s ist kein gültiges JSON", lang)
                return None
            if not isinstance(data, dict):
                return None
            self._locales[lang] = data
            return data

    async def async_login(self) -> str:
        """POST /jwt/login (form-urlencoded), token from Authorization header."""
        session = await self._ensure_session()
        async with session.post(
            f"{self._base}/jwt/login",
            data={"user": self._username, "pass": self._password},
        ) as resp:
            if resp.status in (400, 401):
                # Body enthält AuthenticationFail: attempt/maxAttempts/
                # remainingPenaltyTime -> dem User etwas Handfestes zeigen
                detail = ""
                try:
                    info = await resp.json(content_type=None)
                except ValueError:
                    info = {}
                if isinstance(info, dict):
                    extras = []
                    attempt = info.get("attempt")
                    if attempt is not None:
                        extras.append(
                            f"Versuch {attempt}/{info.get('maxAttempts', '?')}"
                        )
                    penalty = info.get("remainingPenaltyTime")
                    if penalty not in (None, 0):
                        extras.append(f"Sperre noch {int(penalty)} Sekunden")
                    if extras:
                        detail = " (" + ", ".join(extras) + ")"
                raise WlwbxAuthError(
                    f"Login fehlgeschlagen ({resp.status}) – "
                    f"Passwort und Rolle prüfen{detail}"
                )
            resp.raise_for_status()
            auth = resp.headers.get("Authorization")
            if not auth:
                raise WlwbxAuthError("Kein Bearer-Token in der Login-Antwort")
            self._token = auth.removeprefix("Bearer ").strip()
            return self._token

    async def _attempt(
        self, method: str, path: str, json: dict[str, Any] | None = None
    ) -> tuple[int, bytes]:
        """Führt einen Request aus und liefert (status, roher Body)."""
        session = await self._ensure_session()
        async with session.request(
            method,
            f"{self._base}{path}",
            json=json,
            headers={"Authorization": f"Bearer {self._token}"},
        ) as resp:
            return resp.status, await resp.read()

    async def _request(
        self, method: str, path: str, json: dict[str, Any] | None = None
    ) -> Any:
        if self._token is None:
            await self.async_login()

        status, raw = await self._attempt(method, path, json)

        # Token abgelaufen -> einmal neu einloggen und wiederholen
        if status == 401:
            await self.async_login()
            status, raw = await self._attempt(method, path, json)
            if status == 401:
                # Auch nach frischem Login 401 -> Credentials gelten nicht
                raise WlwbxAuthError(
                    f"{method} {path}: 401 trotz frischem Login – "
                    "Zugangsdaten prüfen"
                )

        if status == 403:
            # Bewusst NICHT WlwbxAuthError: Login ist ok, nur die
            # Berechtigung für diesen Endpoint fehlt (Rolle/Firmware).
            raise WlwbxForbiddenError(
                f"{method} {path}: 403 – Rolle '{self._username}' nicht berechtigt"
            )
        if status == 404:
            detail = raw[:200].decode(errors="replace")
            raise WlwbxApiError(
                f"{method} {path}: 404 – "
                f"nicht implementiert? Body: {detail or '<leer>'}"
            )
        if status >= 400:
            detail = raw[:200].decode(errors="replace")
            raise WlwbxApiError(
                f"{method} {path}: HTTP {status} – Body: {detail or '<leer>'}"
            )

        if status == 204 or not raw:
            return None
        try:
            return json_loads(raw)
        except ValueError:
            return None

    # --- GET helpers -------------------------------------------------
    async def async_get(self, path: str) -> Any:
        return await self._request("GET", path)

    async def async_put(self, path: str, body: dict[str, Any]) -> None:
        await self._request("PUT", path, json=body)

    # --- convenience methods -----------------------------------------
    async def async_get_charging_state(self) -> str:
        return (await self.async_get("/charging/state")).get("value")

    async def async_get_last_session(self) -> dict[str, Any] | None:
        return await self.async_get("/charging/last-started-session")

    async def async_get_limits(self) -> dict[str, Any]:
        return await self.async_get("/charging/limits")

    async def async_get_user_limit_current(self) -> int:
        return (await self.async_get("/charging/user-limit-current")).get("value")

    async def async_set_user_limit_current(self, amps: int) -> None:
        await self.async_put("/charging/user-limit-current", {"value": int(amps)})

    async def async_get_direct_authorization(self) -> str:
        return (await self.async_get("/charging/direct-authorization")).get("value")

    async def async_set_direct_authorization(self, allow: bool) -> None:
        await self.async_put(
            "/charging/direct-authorization",
            {"value": "allow" if allow else "deny"},
        )

    async def async_get_relais_state(self) -> dict[str, Any]:
        """Relais-/Phasenumschalt-Status (GET /system/relais-switch/state).

        RelaisSwitchStateRead: value (onePhase/threePhase/notAvailable/
        switchInProgress/notPossible), mode (manual/automatic),
        limitationReason, currentState.
        """
        return await self.async_get("/system/relais-switch/state") or {}

    async def async_set_relais_state(self, value: str) -> None:
        """Phasenmodus setzen (PUT /system/relais-switch/state).

        value: "onePhase" (1-phasig), "threePhase" (3-phasig) oder
        "automatic" (Box entscheidet selbst). Wichtig für
        PV-Überschuss-Ladung: 1-phasig lädt ab ~1,4 kW effizient,
        3-phasig braucht ~4 kW Startleistung.
        """
        await self.async_put("/system/relais-switch/state", {"value": value})

    async def async_get_relais_enabled(self) -> dict[str, Any]:
        """Phasenumschaltungsfunktion aktiv? (GET /system/relais-switch/enabled)."""
        return await self.async_get("/system/relais-switch/enabled") or {}

    async def async_set_relais_enabled(self, enabled: bool) -> None:
        """Phasenumschaltung aktivieren/deaktivieren (PUT, technician).

        Deaktiviert/aktiviert die Funktion selbst; erst bei enabled=true
        nimmt die Box state-PUTs an.
        """
        await self.async_put("/system/relais-switch/enabled", {"enabled": bool(enabled)})

    async def async_get_free_charging(self) -> bool:
        return (await self.async_get("/charging/free-charging")).get("enabled") is True

    async def async_set_free_charging(self, enabled: bool) -> None:
        # Achtung: Feld heißt "enabled", nicht "value" (OpenAPI-Schema "Enabled")
        await self.async_put("/charging/free-charging", {"enabled": bool(enabled)})

    async def async_get_update_info(self) -> dict[str, Any] | None:
        return await self.async_get("/system/update/info")

    async def async_delete_errors(self) -> None:
        """DELETE /system/errors – Fehlerliste löschen (passive Fehler)."""
        await self._request("DELETE", "/system/errors")

    async def async_reboot(self) -> None:
        """Löst einen Neustart der Wallbox aus (POST /system/reboot/exec).

        Die Box ist während des Neustarts nicht erreichbar; im Notlauf
        deaktiviert die WebUI ggf. den Button (/system/reboot/enabled).
        """
        await self._request("POST", "/system/reboot/exec")

    async def async_get_socket_outlet(self) -> dict[str, Any]:
        """Steckdoseninformationen abrufen (GET /system/socket-outlet)."""
        return await self.async_get("/system/socket-outlet") or {}

    async def async_get_reboot_enabled(self) -> dict[str, Any]:
        """Reboot-Freigabe abrufen (GET /system/reboot/enabled).

        Lock der WebUI: {"enabled": false} = Neustart derzeit verboten
        (z.B. in kritischen Situationen vom Backend gesetzt).
        """
        return await self.async_get("/system/reboot/enabled") or {}

    async def async_set_socket_outlet(self, lock_activation: str) -> None:
        """Verriegelungsmodus setzen (PUT /system/socket-outlet).

        lock_activation: "whenCableDetected" ("bei Kabelerkennung") oder
        "duringCharging" ("während des Ladens"), Rolle: technician.
        """
        await self._request(
            "PUT",
            "/system/socket-outlet",
            json={"lockActivation": lock_activation},
        )

    async def async_get_update_progress(self) -> dict[str, Any] | None:
        return await self.async_get("/system/update/progress")

    async def async_download_update(self) -> None:
        """POST /system/update/download – Update-Datei vom Backend laden."""
        await self._request("POST", "/system/update/download")

    async def async_exec_update(self) -> None:
        """POST /system/update/exec – installiert eine vorhandene Update-Datei."""
        await self._request("POST", "/system/update/exec")
