# Nexus Mods (Community) for Home Assistant

> **Unofficial community project.** This integration is not made, endorsed or supported by Nexus Mods. "Nexus Mods" and its logo are trademarks of their owner and are used here only to identify the service the integration connects to.

Brings your [Nexus Mods](https://www.nexusmods.com) account into Home Assistant:

- **Mod author dashboard** – downloads, unique downloads, endorsements, views, comments and open bug reports for every mod you own or contribute to, with long-term history graphs.
- **Bug triage** – an event fires for every new bug report and reply. You can set a report's status or reply to it from an automation, or straight from a phone notification (blueprint included).
- **Milestones** – an event fires when a mod passes 1k, 10k, 100k… downloads or endorsements.
- **Game feeds** – trending and newest mods for the games you follow, including a picture of the #1 trending mod for wall dashboards and an event for each new upload.

> Uses the Nexus Mods API v3 (`https://api.nexusmods.com/v3`). Several endpoints it uses (`/team-mods`, `/mod-bugs`, `/mods/search`, `trending-mods`) are marked **Experimental** in the API docs and may change. v1 `users/validate` is used only to check the API key.

## API key use

The integration uses your own personal API key, on your own Home Assistant, and only calls the API on a schedule you control. It identifies itself with the `Application-Name` and `Application-Version` headers that the [Nexus Mods API Acceptable Use Policy](https://help.nexusmods.com/article/114-api-acceptable-use-policy) asks for. That policy expects public apps to be registered with Nexus Mods; registration is pending.

## Installation

### HACS (custom repository)
1. HACS → ⋮ → *Custom repositories* → add this repository's URL as an **Integration**.
2. Install **Nexus Mods (Community)**, then restart Home Assistant.

### Manual
Copy `custom_components/nexus_mods` into your Home Assistant `config/custom_components/` folder and restart.

## Setup
1. *Settings → Devices & services → Add integration → Nexus Mods (Community)*.
2. Paste your personal API key from <https://www.nexusmods.com/settings/api-keys>.
3. Optional: open the integration's **Configure** dialog to follow games (e.g. `skyrimspecialedition`, `cyberpunk2077`, or paste a game's nexusmods.com link) and to change how often it checks for updates (defaults: 15 min for your mods, 30 min for games).

## What you get

### Account device – `Nexus Mods (<username>)`
| Entity | Type | Notes |
|---|---|---|
| Total downloads / unique downloads / endorsements | sensor | Summed across your team mods |
| Total views | sensor | Disabled by default |
| Open bug reports | sensor | Attributes: `new`, `high_priority`, `latest` (10 newest with IDs and links) |
| Mods, Quarantined files, Media awaiting approval | sensor | |
| Untriaged bug reports | binary_sensor | On while any open report has status `new` |
| Files quarantined | binary_sensor (problem) | |
| Mods missing an AI declaration | binary_sensor (problem) | |
| Media awaiting approval | binary_sensor | |
| Bug reports | event | `new_bug`, `bug_activity` (new reply) |
| Milestones | event | `downloads_milestone`, `unique_downloads_milestone`, `endorsements_milestone` |

### One device per mod
Downloads, unique downloads, endorsements, views, open bug reports, comments, quarantined files and last updated. Files, media awaiting approval, articles and forum topics are disabled by default. Mods you publish later are added automatically.

### One device per followed game
| Entity | Type | Notes |
|---|---|---|
| Trending mod | sensor | State is the #1 trending mod's name. Attribute `mods` holds the top 5 |
| Newest mod | sensor | State is the newest mod's name. Attribute `mods` holds the latest 10 |
| Trending mod picture | image | The #1 trending mod's main picture |
| New mod | event | `new_mod`, with name, author, summary, category, thumbnail and link |

Events never fire for things that already existed when the integration was first set up. At most 10 events of each kind fire per check, so a long outage won't flood your automations.

### Actions
- `nexus_mods.update_bug` – `bug_id`, plus any of `status`, `priority`, `fixed_version`.
- `nexus_mods.reply_to_bug` – `bug_id`, `message` (BBCode supported). Your own replies don't trigger a `bug_activity` event.

`config_entry_id` is only needed if you've set up more than one Nexus Mods account.

## Examples

**Celebrate a milestone**
```yaml
triggers:
  - trigger: state
    entity_id: event.nexus_mods_yourname_milestones
conditions:
  - "{{ trigger.from_state.state not in ['unavailable', 'unknown'] }}"
actions:
  - action: notify.notify
    data:
      title: "🎉 {{ trigger.to_state.attributes.mod_name }}"
      message: >
        Passed {{ '{:,}'.format(trigger.to_state.attributes.milestone) }}
        {{ trigger.to_state.attributes.metric | replace('_', ' ') }}!
  - action: light.turn_on
    target: { entity_id: light.office }
    data: { effect: colorloop }
```

**Triage bugs from your phone** – import the blueprint from
`blueprints/automation/nexus_mods/bug_triage.yaml`. It sends a notification with *Investigating*, *Need more info* and *Reply* buttons. A reply typed into the notification is posted to the bug report.

**Mod of the day card**
```yaml
type: picture-entity
entity: image.skyrim_special_edition_mods_trending_mod_picture
name: Trending on Nexus Mods
```

## Not available yet
- **Donation Points** aren't exposed by any Nexus Mods API (v1 or v3). If an endpoint appears, a DP sensor would go on the account device.

## Brand images
`custom_components/nexus_mods/brand/` holds the icon and logo Home Assistant shows for the integration (Home Assistant 2026.3 or later). To rebuild them from the official logo files:

```sh
python3 scripts/make_brand_images.py --mark logo-mark.png --logo wordmark.png --dark-logo wordmark-inverted.png
```

## Diagnostics
*Settings → Devices & services → Nexus Mods → ⋮ → Download diagnostics.* Your API key is redacted.
