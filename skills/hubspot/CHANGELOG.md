# Changelog

## 5

- The setup uses a service key. HubSpot does not allow new private apps since 26 October 2026. Tokens of existing private apps keep working.
- The setup names HubSpot's MCP server for a sign-in per person.

## 4

- `meeting` logs a meeting on contacts, companies and deals, with title, text, start, end and outcome. `search`, `get` and `update` take `meetings`.
- `create --to` links a new record to records that exist, so a new deal has its company and its contacts.
- `link` links two records that exist, and `linked` lists the records linked to a record.
- `pipelines` lists the deal pipelines with the ids of their stages.

## 3

- `owners` lists the owners with id, name and email. The default properties of contacts, companies and deals include `hubspot_owner_id`.
- The setup names the scope `crm.objects.owners.read`.

## 2

- Tags in `geki-tags`, the logo in `assets/logo.svg`.

## 1

- First version: search, read, create and update contacts, companies and deals, log notes on records.
