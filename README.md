# APS Usage — Home Assistant Integration

[![GitHub Release](https://img.shields.io/github/release/conexocasa/aps-csv-ha.svg)](https://github.com/Conexo-Casa/aps-csv-ha/releases)
[![Home Assistant Marketplace](https://img.shields.io/badge/HA%20Marketplace-custom%20repository-41BDF5.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Conexo-Casa&repository=aps-csv-ha&category=integration)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A custom Home Assistant integration for **Arizona Public Service (APS)** customers that provides real-time energy usage and billing sensors — no APS mobile app or CSV download required.

---

## Sensors

| Sensor | Entity ID | Unit | Description |
|--------|-----------|------|-------------|
| Yesterday kWh | `sensor.aps_yesterday_kwh` | kWh | Prior day's total electricity usage |
| Yesterday On-Peak kWh | `sensor.aps_yesterday_on_peak_kwh` | kWh | Prior day's on-peak (4–7 PM weekdays) usage |
| Yesterday Off-Peak kWh | `sensor.aps_yesterday_off_peak_kwh` | kWh | Prior day's off-peak usage |
| Current Billing Cycle kWh | `sensor.aps_current_billing_cycle_kwh` | kWh | Total kWh since current billing cycle started |
| 30-Day kWh | `sensor.aps_30_day_kwh` | kWh | Rolling 30-day energy total |
| Current Balance | `sensor.aps_current_balance` | USD | Outstanding bill amount |
| Bill Due Date | `sensor.aps_bill_due_date` | date | Next payment due date |
| Last Payment | `sensor.aps_last_payment` | USD | Most recent payment amount |

All sensors update **every hour**. For the [Energy dashboard](https://www.home-assistant.io/docs/energy/), use the daily statistics described under [Energy Dashboard](#energy-dashboard) rather than these sensors.

---

## Requirements

- Home Assistant **2025.10** or newer
- An active **APS.com account** (aps.com login credentials)
- Nothing extra to install: the `cryptography` package it uses ships with Home Assistant

---

## Installation

### Marketplace (Home Assistant 2026.11 and newer)

[![Open your Home Assistant instance and show this repository in the Marketplace.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Conexo-Casa&repository=aps-csv-ha&category=integration)

Or by hand:

1. Go to **Settings → Marketplace**.
2. Select **Add from link** (top right) and enter `Conexo-Casa/aps-csv-ha`.
   The first time, Home Assistant asks you to connect GitHub. That is a one-time,
   read-only sign-in on github.com.
3. Open **APS Usage** and select **Install**. The setup screen opens right away; a first
   install doesn't need a restart.

Updates show up under **Settings → Updates**. After an update, Home Assistant shows a
repair that offers to restart.

### HACS (Home Assistant 2026.10 and older)

1. HACS → **Integrations** → **⋮** → **Custom repositories**.
2. Add `https://github.com/Conexo-Casa/aps-csv-ha`, category **Integration**.
3. Download **APS Usage**, then restart Home Assistant.

An existing HACS install moves to the Marketplace by itself when you upgrade to 2026.11.


### Manual installation

1. Download the latest release from the [Releases page](https://github.com/Conexo-Casa/aps-csv-ha/releases) or clone this repository.
2. Copy the `custom_components/aps_usage/` folder into your Home Assistant config directory:
   ```
   config/
   └── custom_components/
       └── aps_usage/
           ├── __init__.py
           ├── api.py
           ├── config_flow.py
           ├── const.py
           ├── manifest.json
           └── sensor.py
   ```
3. **Restart Home Assistant.**
4. Follow [Configuration](#configuration) below.

> **Tip:** If you have SSH or terminal access to your HA host, you can install with two commands:
> ```bash
> mkdir -p /config/custom_components/aps_usage
> for f in __init__.py api.py config_flow.py const.py manifest.json sensor.py; do
>   curl -sL "https://raw.githubusercontent.com/Conexo-Casa/aps-csv-ha/main/custom_components/aps_usage/$f" \
>     -o "/config/custom_components/aps_usage/$f"
> done
> ```
> Then restart HA.

---

## Configuration

1. Go to **Settings → Devices & Services → Add Integration**.
2. Search for **APS Usage** and click it.
3. Enter your **APS.com username** and **password** (the same credentials you use at [aps.com](https://www.aps.com) or the APS mobile app).
4. Click **Submit**.

The integration will authenticate, auto-detect your active service agreement, and create all sensors. No account ID or meter number is needed — these are discovered automatically from your account.

> **Multiple service addresses:** If you have more than one APS service address under a single account, the integration automatically selects the **currently active** service (the one with no end date). All sensors reflect that address. The `premise_address` attribute on each sensor shows which address is being used.

---

## Energy Dashboard

APS publishes each day's usage the following day. A sensor can't place that on the right
date, so from version 0.3.0 the integration writes every complete day into Home
Assistant's long-term statistics, dated at that day's midnight (the same way the core
Opower integration does). The first poll back-fills the last 60 days.

| Statistic | What it holds |
|-----------|---------------|
| `aps_usage:<account>_energy_consumption` | Total kWh per day |
| `aps_usage:<account>_energy_consumption_on_peak` | On-peak kWh per day |
| `aps_usage:<account>_energy_consumption_off_peak` | Off-peak kWh per day |
| `aps_usage:<account>_energy_consumption_super_off_peak` | Super off-peak kWh per day (plans with a super off-peak period) |

To use them:
1. Go to **Settings → Dashboards → Energy**.
2. Under **Electricity grid → Grid consumption**, click **Add consumption**.
3. Pick **APS consumption**, or add **APS on-peak**, **APS off-peak** and **APS super
   off-peak consumption** separately (all three, so nothing is missed) if you want to
   price them at different rates.

APS does not send per-day energy charges (those fields are blank in its data), so set
prices in the Energy dashboard yourself.

The newest day appears once APS has posted it, usually the next morning. Don't add the
`sensor.aps_*` kWh sensors as grid consumption as well, or usage is counted twice.

---

## Sensor Attributes

### Energy Sensors (kWh)
All energy sensors carry these extra attributes:

| Attribute | Example | Description |
|-----------|---------|-------------|
| `account_id` | `0539389128` | APS account number |
| `premise_address` | `1049 N VILLA NUEVA DR...` | Service address |
| `latest_data_date` | `2026-05-13` | Date of most recent data |
| `bill_cycle_start` | `2026-04-09` | Start of current billing cycle |

`sensor.aps_current_billing_cycle_kwh` also includes:

| Attribute | Example | Description |
|-----------|---------|-------------|
| `rate_plan` | `R3-47` | APS rate plan code |

### Balance Sensor (`sensor.aps_current_balance`)

| Attribute | Example | Description |
|-----------|---------|-------------|
| `due_date` | `06-01-2026` | Payment due date |
| `new_charges` | `0` | New charges this period |
| `auto_pay` | `true` | AutoPay enrolled |
| `budget_billing` | `true` | Budget Billing enrolled |
| `last_payment_amount` | `303.52` | Most recent payment |
| `last_payment_date` | `04-30-2026` | Date of last payment |

### Last Payment Sensor (`sensor.aps_last_payment`)

| Attribute | Example | Description |
|-----------|---------|-------------|
| `last_payment_date` | `04-30-2026` | Date of last payment |
| `account_id` | `0539389128` | APS account number |

---

## Lovelace Cards

Here is a minimal Lovelace configuration to display your APS data:

```yaml
type: entities
title: APS Energy
entities:
  - entity: sensor.aps_yesterday_kwh
    name: Yesterday
  - entity: sensor.aps_current_billing_cycle_kwh
    name: This Billing Cycle
  - entity: sensor.aps_30_day_kwh
    name: Last 30 Days
  - entity: sensor.aps_yesterday_on_peak_kwh
    name: On-Peak (Yesterday)
  - entity: sensor.aps_yesterday_off_peak_kwh
    name: Off-Peak (Yesterday)
  - entity: sensor.aps_current_balance
    name: Current Balance
  - entity: sensor.aps_bill_due_date
    name: Due Date
  - entity: sensor.aps_last_payment
    name: Last Payment
```

---

## Update Frequency

The integration polls APS **once per hour**. APS updates usage data daily (not real-time), so energy readings reflect usage through the **previous day**. Balance and billing data reflects your current APS.com account balance at the time of the last poll.

---

## Troubleshooting

### "Invalid Auth" error during setup
- Verify your credentials work at [aps.com](https://www.aps.com/en/Authorization/Login).
- APS rate-limits login attempts. Wait 5–10 minutes and try again.
- Ensure you're using your **APS.com username** (not your email address or account number).

### Integration in "Setup Retry" / sensors unavailable
Check **Settings → System → Logs** and filter for `aps_usage`. Common causes:

| Error | Cause | Fix |
|-------|-------|-----|
| `Authentication failed` | Wrong password / rate limited | Re-check credentials; wait 10 min |
| `Connection error` | HA can't reach aps.com | Check HA network / DNS |
| `No active service agreement` | All SAs have end dates | Open a GitHub issue with your account type |
| `Login request blocked` | Imperva WAF challenge | Retry in 15 minutes (auto-recovers) |

### Enable debug logging
Add to `configuration.yaml` and restart:
```yaml
logger:
  default: warning
  logs:
    custom_components.aps_usage: debug
```
Then check **Settings → System → Logs** and filter for `aps_usage`.

---

## How It Works

This integration was reverse-engineered from the APS website (`aps.com`) and the Android mobile app (`com.aps.apsconsumerapp` v4.0.10, decompiled with jadx + hermes-dec).

### Authentication Flow
1. **Password encryption:** The password is encrypted with an RSA-2048 public key using PKCS#1 v1.5 (replicating the `JSEncrypt` library used by the APS website login form, key extracted from `aps-apscom.js`).
2. **Login:** `POST https://www.aps.com/api/sitecore/SitecoreReactApi/UserAuthentication` — returns `{isLoginSuccess: true, redirectUrl: "..."}`.
3. **Session establishment:** `GET {redirectUrl}` — establishes ASP.NET session cookies.
4. **Token retrieval:** `GET https://www.aps.com/api/sitecore/sitecorereactapi/GetAllUserDetails` — returns the Azure AD B2C access token (`B2C_AccessToken`), account details, and `getSASPListByAccountID` containing all service agreements with meter numbers.

### Usage Data
- Endpoint discovered in `Accounts/Dashboard.js` (loaded by the APS account dashboard page):
  ```
  GET https://mobi.aps.com/ccb-billing/v1/getdailyusagecharges
  ```
  Query parameters: `action=read`, `accountNumber`, `userName`, `emailAddress`, `sAID` (Service Agreement ID), `spId` (Service Point ID), `startDate`, `endDate`, `cSSUser=APSCOM`

- The **active service agreement** is identified from `getSASPListByAccountID` as the entry with an empty `sAEndDate` field.

- The response contains a `series` array (one entry per day) with `totalUsage`, `onPeakUsage`, `offPeakUsage`, temperature, and charge amounts, plus `billCycleDates` marking billing cycle boundaries.

### Financial Data
- Extracted directly from the `GetAllUserDetails` response — `getAccountFinancialDetails` contains `currentBalance`, `dueDt`, `lastPayAmt`, `lastPayDt`, and `newCharges`. No additional API call is needed.

---

## Privacy & Security

- Credentials are stored in **Home Assistant's encrypted config entry storage**. They are never logged or transmitted to any third party.
- All network requests go directly to `www.aps.com` and `mobi.aps.com`.
- The integration is **read-only** — it makes no changes to your APS account.
- The integration uses `cryptography` (included with Home Assistant) for RSA password encryption.

---

## Contributing

Pull requests are welcome! When reporting a bug, please include:
1. Your Home Assistant version (`Settings → About`)
2. The integration version
3. Relevant log entries (with **all credentials and account numbers redacted**)

---

## Changelog

| Version | Highlights |
|---------|------------|
| 0.3.1 | Weekend/holiday days with no on-peak usage are recorded as 0 instead of skipped; new super off-peak daily statistic. |
| 0.3.0 | Daily usage written to long-term statistics on the correct dates for the Energy dashboard; sensor state classes fixed (no more startup warnings); hourly token refresh replaced by a clean login (no more "Refresh failed" warnings); debug log of one daily record. Requires HA 2025.10+. |
| 0.2.0 | Marketplace install docs; `cryptography` dropped from requirements. |

---

## License

[MIT License](LICENSE)

---

## Disclaimer

This integration is not affiliated with, endorsed by, or supported by Arizona Public Service Company (APS). It uses undocumented private APIs that APS may change at any time. Use at your own risk.
