# ghostONE platform: related wallboxes and compatibility research

> **Status: Research / unverified compatibility.** WLWBX Assistant is developed and tested for the Steca Charger. Compatibility with Elli, Porsche and Volvo wallboxes has **not** been verified with WLWBX Assistant. This page documents evidence and open questions, not an official support statement.
>
> Research snapshot: December 2026. Manufacturer relationships, software versions and available APIs may differ between models and firmware releases.

## Summary

There is substantial evidence that the Steca Charger and certain wallboxes marketed by other brands are related to the **Kontron eSystems / eSystems MTG ghostONE** technology. The strongest independently checkable API evidence currently concerns the **Elli Charger 2 family**: publicly documented Elli REST calls use the same `/api/v2/` paths, JWT login mechanism and phase-switching JSON values as the Steca REST API specification.

**This does not establish drop-in compatibility with WLWBX Assistant.** It establishes common API behavior for a limited subset of endpoints. The integration uses additional endpoints and expects particular response schemas and permissions.

## Evidence and interpretation

| Brand / model | Source | What it establishes | What it does **not** establish | Assessment |
|---|---|---|---|---|
| **Steca Charger** | [Kontron: Steca Charger](https://www.kontron.com/de/landingpages/stecacharger) and [official Steca REST API v2 documentation](https://public.evse-manuals.com/steca/de/specs/api.html) | Kontron identifies the Steca Charger as based on the ghostONE AC wallbox platform; Steca publishes a local REST API. | Whether other brands expose the full same API. | **Confirmed platform reference** |
| **Elli Charger Connect 2 / Pro 2 / Pro 2 Eichrecht** | [Elli Charger 2 user manual, DE (PDF)](https://www.elli.eco/media/pages/downloads/elli-user-manual/64a33c57bf-1791452229/charger_2_user_manual_elli_v1.3-de.pdf) | The manual identifies Kontron eSystems GmbH as manufacturer and Volkswagen Group Charging GmbH (Elli) as distributor. | Identical firmware or complete API compatibility. | **Confirmed manufacturer relationship** |
| **Elli Charger Pro 2** | [evcc discussion #28443](https://github.com/evcc-io/evcc/discussions/28443) | A device owner reports working local JWT login and REST phase switching. Paths and JSON values match the Steca API specification. | Whether all Steca monitoring, diagnostic and control endpoints exist or return the same data. | **Partial API compatibility demonstrated by third party** |
| **Elli Charger 2 family** | [evcc PR #28573](https://github.com/evcc-io/evcc/pull/28573), [evcc ghostone package](https://pkg.go.dev/github.com/evcc-io/evcc/charger/ghostone), [evcc Elli Charger Pro Eichrecht 2 documentation](https://docs.evcc.io/en/chargers/elli-charger-pro-eichrecht-2/) | evcc uses a `ghostone` REST implementation for features including phase switching and RFID; its documentation requires wallbox IP and technician password for these functions. | The precise behavior of every WLWBX Assistant endpoint; a fully audited line-by-line PR comparison. | **Strong implementation-level corroboration** |
| **Volvo: Wallbox selected by Volvo Cars** | [Volvo wallbox user manual, DE (PDF)](https://public.evse-manuals.com/volvo/User_Manual_de_A_Rev30.pdf) | The manual contains an eSystems MTG GmbH copyright attribution and documents local configuration and charging features. | Explicit confirmation of the ghostONE product designation, identical firmware or REST endpoint compatibility. | **Strong supplier/software-origin indication, API unverified** |
| **Porsche Wallbox (part no. 9J1068210)** | [Official Porsche product listing](https://shop.porsche.com/de/de-DE/p/porsche-wallbox-9J1068210-B/9J1068210) | Documents functions such as networking and charging interfaces that are compatible with the general product class. | A direct Kontron/ghostONE manufacturer link or a shared REST API. Similar features alone are not proof. | **Connection remains unconfirmed by this source** |
| **Elli, Porsche, Volvo (brands)** | [Kontron eSystems LinkedIn post about ICNC26](https://de.linkedin.com/posts/kontron-esystems-gmbh_icnc26-smartcharging-volvo-activity-7502965278700380161-xjjo) | Kontron describes presenting its Steca Charger together with charging products under the Volvo, Elli and Porsche brands, and refers to the ghostONE platform. | That each exhibited model uses identical hardware, firmware or API. | **Manufacturer-origin contextual evidence** |
| **Elli, Porsche, Volvo (brands)** | [evcc discussion #24109, comment](https://github.com/evcc-io/evcc/discussions/24109#discussioncomment-14595291) | A community member states that the wallbox is sold under these brands and supports ISO 15118-2 over AC. | Independent proof of exact model identities or API compatibility. | **Lead / unverified community statement** |

## Concrete REST API overlap: Steca vs Elli Charger Pro 2

The following comparison is based on the supplied **Steca OpenAPI specification** (`api-1.json`, REST API v2) and the [evcc Elli phase-switching discussion](https://github.com/evcc-io/evcc/discussions/28443):

| Operation | HTTP request | Observed / documented common behavior |
|---|---|---|
| Authenticate | `POST /api/v2/jwt/login` | JWT-based authentication; form fields `user` and `pass` are defined in the Steca specification. Elli's reported login uses these credentials. |
| Read phase state | `GET /api/v2/system/relais-switch/state` | Response includes `value` and `currentState`; documented values include `onePhase`, `threePhase`, `switchInProgress`. |
| Set phase state | `PUT /api/v2/system/relais-switch/state` | Request body uses `value: onePhase` or `value: threePhase`. **Not used by the read-only compatibility test.** |

The [evcc `ghostone` package documentation](https://pkg.go.dev/github.com/evcc-io/evcc/charger/ghostone) additionally describes response fields such as `mode` and `limitationReason`, and states including `notAvailable` and `notPossible`. These are useful schema-level clues, but not proof that every device and firmware returns every field.

### Important limitations

- **Same OEM is not the same as same API.** Brand-specific firmware, permissions and disabled features may differ.
- **Matching paths are not enough.** Response fields, types, authentication roles, token refresh, error behavior and API versions must also match.
- **evcc's hybrid integration is not a full REST compatibility test.** evcc uses EEBUS for other charging functions and REST for specific features on Elli devices.
- **A failed endpoint is not always an incompatible API.** HTTP `401`/`403` can indicate permissions or authentication; `404` can indicate missing functionality or firmware differences. See [evcc issue #33753](https://github.com/evcc-io/evcc/issues/33753) for a reported `401` on the phase-state endpoint.
- **ISO 15118-2, OCPP, EEBUS and Modbus support do not imply REST API equivalence.** These are distinct protocols/interfaces.

## Compatibility status for WLWBX Assistant

| Device | Integration tested? | Current status |
|---|---|---|
| Steca Charger | Yes | Supported development/test device |
| Elli Charger Connect 2 | No | Candidate: shared manufacturer and related REST evidence; test requested |
| Elli Charger Pro 2 / Pro 2 Eichrecht | No | Candidate: partial REST behavior independently demonstrated; test requested |
| Volvo Wallbox selected by Volvo Cars | No | Candidate: eSystems attribution; API unknown |
| Porsche Wallbox | No | Candidate only; exact platform/API not independently established |

**Please do not interpret “candidate” as “supported”.** No successful WLWBX Assistant installation or full sensor/control test has yet been reported for the non-Steca devices above.

## Community testing

**The easiest way to help is to try WLWBX Assistant directly in Home Assistant.** No programming, API tools or Python scripts are required.

1. Install **WLWBX Assistant** through HACS: [GitHub repository](https://github.com/Benni620/WLWBX_Assistant).
2. Restart Home Assistant if prompted, then go to **Settings → Devices & services → Add integration** and select **WLWBX Assistant**.
3. Enter your wallbox IP address or hostname and the **technician credentials** for your device, if available. Do not share your password. If your device has no technician account or the login is different, simply report that.
4. Try to complete setup. If it succeeds, check whether entities appear and whether values such as charging state, power and energy update correctly. **There is no need to operate charging controls or change settings for this initial test.**
5. Share the result in this [GitHub issue](https://github.com/Benni620/WLWBX_Assistant/issues/1), even if setup fails. A short report is enough:

```text
Brand / model:
Firmware version (if known):
WLWBX Assistant version:
Setup successful? Yes / No
Entities created and updating? Yes / No / Not applicable
Error message or unexpected behavior (if any):
```

**Privacy and safety:** Before sharing logs or screenshots, remove passwords, JWT tokens, serial numbers, MAC addresses, IP addresses and location details. Do not publish raw API responses without review. Only test a wallbox you own or are authorized to access. The integration may expose controls after successful setup; avoid using them until compatibility is understood. Plain HTTP does not encrypt credentials in transit, and repeated failed logins may trigger a lockout.

## Next verification milestones

1. Obtain a read-only endpoint report from an **Elli Charger Connect 2 or Pro 2** and compare HTTP statuses and JSON field names against a Steca baseline.
2. Verify JWT login and refresh behavior, permissions, and every endpoint actually used by WLWBX Assistant.
3. Check firmware and model identifiers (redacted in public reports), and document any brand-specific differences.
4. Only after successful real-device testing, mark a model as compatible and specify the tested firmware and integration versions.

## Project disclaimer

WLWBX Assistant is an independent community project, not affiliated with or endorsed by Kontron, Steca, Elli, Porsche, Volvo or evcc. Product names and trademarks belong to their respective owners. Sources above are cited for research and may change; please open the linked originals when evaluating compatibility.
