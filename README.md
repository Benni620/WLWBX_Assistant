<p align="center">
  <img src="logo.svg" width="150" title="WLWBX Assistant Logo">
</p>

# WLWBX Assistant
[![Open your Home Assistant instance and open a repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Benni620&repository=WLWBX_Assistant&category=integration)

[![Community Testers Wanted](https://img.shields.io/badge/searching-for_testers-red?style=flat-square)](https://github.com/Benni620/WLWBX_Assistant/tree/main#community-testers-wanted)
[![No Cloud](https://img.shields.io/badge/runs-without%20cloud-brightgreen?style=flat-square)](https://github.com/Benni620/WLWBX_Assistant/tree/main#requirements)
[![Latest release](https://img.shields.io/github/v/release/Benni620/WLWBX_Assistant?style=flat-square&logo=github)](https://github.com/Benni620/WLWBX_Assistant/releases)
[![Free & open source](https://img.shields.io/github/license/Benni620/WLWBX_Assistant?style=flat-square)](https://github.com/Benni620/WLWBX_Assistant/blob/main/LICENSE)
[![Custom integration](https://img.shields.io/badge/Marketplace%20-%20integration%20-%20blue?style=flat-square&logo=homeassistant&logoColor=lightgrey&link=https%3A%2F%2Fwww.home-assistant.io%2Fintegrations%2Fmarketplace%2F)](https://www.home-assistant.io/integrations/marketplace/)


⚠️ **Still in progress!** ⚠️

**This project is neither developed nor supported by the wallbox manufacturer.**

WLWBX Assistant is an unofficial Home Assistant integration for
wallboxes based on the Kontron eSystems WLWBX platform.

It provides local monitoring and control through the wallbox's
REST API without requiring a cloud connection. It is based on the official API documentation of the Steca Charger:
[WLWBX REST API](https://public.evse-manuals.com/steca/de/specs/api.html#description/introduction)

The integration was developed and tested with the Steca Charger.
Compatibility with other wallboxes based on the same platform
is currently being investigated.

WLWBX Assistant is an unofficial Home Assistant integration.

This project was developed with the assistance of AI tools. The implementation is maintained and validated by the project author.

## Requirements

All you need is Home Assistant and a compatible wallbox with a network connection that Home Assistant can access.
You don't need an internet connection, a cloud account, or anything like that.

Everything runs locally via the REST API on your network.

## Features

| Feature | Steca Charger| 
|------------|:--------------:|
| Charging state |🟢|
| Direct charging authorization ​|🟢|
| Get Free charging mode |🟢|
| Set Free charging mode |🟢|
| Get user limit of charging current |🟢|
| Set user limit of charging current |🟢|
| Get charging curve data​ |🟢|
| Get lifetime statistics​ |🟢|
| Get relais switch state (1 or 3 Phase) |🟢|
| Set relais switch state (1 or 3 Phase) |🟢|
| Get info about software updates of the Wallbox |🟢|
| Start software updates of the Wallbox |🟢|
| Get system errors |🟢|
| Delete all errors |🟢|
| Get electronic typeplate |🟢|
| Get Energy Meter information​ |🟢¹|
| Get socket outlet information |🟢¹|
| Set socket outlet information |🟢¹|
| Get device temperatures |🟢|
| Server-sent event stream publishing events and value updates |🟢|
| Login |🟢|
| Refresh access token |🟢|
| performs the reboot action |🔵|
| Support for all languages available on the wallbox |🟣²|

🔵 Planned\
🟢 Implemented and tested\
🟡 Implemented, testing pending\
🟣 Partially implemented\
🔴 Not working\
¹ Availability depends on hardware and firmware.\ 
² German and English are supported. Other languages are partially supported and require community testing.

## Installation
### Marketplace Installation (formerly known as HACS) - recommended
* Open the Marketplace in your Home Assistant
* Search for "WLWBX Assistant"
* Click on "install"

### Marketplace - Add from link
* Follow the Link below
* https://my.home-assistant.io/redirect/hacs_repository/?owner=Benni620&repository=WLWBX_Assistant&category=integration

### Manual Installation
1. clone this repository
2. copy the files from `custom_components/wlwbx_assistant` in `/custom_components/wlwbx_assistant` in our Home Assistant
3. reboot Home Assistant
   
## Configuration
1. go to Settings
2. open "Devices & Services"
3. click on "Add integration" on the right side
4. search for "WLWBX Assistant"
5. write the the necessary information into the fields
     - Host: the IP-address or hostname of the box
     - Username: technician (don´t change that)
     - Password: Your technician password
     - Verify SSL certificate: Enable this option if the wallbox uses HTTPS with a certificate trusted by Home Assistant. Disable it for self-signed certificates that cannot be verified.

## Potentially Compatible Wallboxes

WLWBX Assistant was developed and tested with the Steca Charger.

Research suggests that other wallboxes based on the
Kontron eSystems ghostONE platform may also be compatible.

| Brand | Model | Compatibility Status |
|-------|-------|----------------------|
| Steca | Steca Charger | ✅ Tested |
| Elli | Charger Connect 2 | 🔍 Not tested |
| Elli | Charger Pro 2 | 🔍 Not tested |
| Elli | Charger Pro 2 Eichrecht | 🔍 Not tested |
| Volvo | Volvo Wallbox Plus | 🔍 Not tested |
| Porsche | Porsche Wallbox | 🔍 Not tested |

**Important:** Compatibility with WLWBX Assistant has not
been verified for any of the non-Steca models listed above.

Some REST API endpoints have already been confirmed to
match between Steca and Elli wallboxes.

### Community Testers Wanted!

Do you own one of these wallboxes?

Simply install WLWBX Assistant through HACS and try
connecting your wallbox.

No programming or additional tools are required.

Even unsuccessful connection attempts provide valuable
information.

Please share your results through a [GitHub issue](https://github.com/Benni620/WLWBX_Assistant/issues/1).

For technical background, sources and research findings,
see [Compatibility Research](docs/COMPATIBILITY_RESEARCH.md).

## Disclaimer

This project is an independent, community-developed Home Assistant integration.

It is not affiliated with, endorsed by, or sponsored by any related company.

All trademarks, product names and company names are the property of their respective owners.

This software is provided "as is" without warranty of any kind. Use at your own risk.
The authors assume no responsibility for damage, data loss, charging interruptions, configuration issues, or other consequences resulting from the use of this software.



