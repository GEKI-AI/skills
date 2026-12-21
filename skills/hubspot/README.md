# hubspot

HubSpot CRM from your agent. Search and read contacts, companies and deals, create and update them, link them, and log meetings and notes on records. It does not send email and does not delete records.

<!-- generated:geki -->
**On GEKI Companybots** this skill is in the skill catalog of every organization. Skill page (in German): [geki.ai/skills/hubspot-mit-ki-automatisieren](https://geki.ai/skills/hubspot-mit-ki-automatisieren/). [Register](https://console.geki.ai/register?landing=skill-hubspot-mit-ki-automatisieren&utm_source=github&utm_medium=readme&utm_campaign=skills&utm_content=hubspot) and get free starting credits.
<!-- /generated:geki -->

## Example requests

- "Look up Anna Berger in HubSpot and tell me which deals her company has."
- "Create a contact for carla@example.com."
- "Move the Berger renewal deal to closed won."
- "Who owns the Berger renewal deal, and which other deals does that person have?"
- "Log a note on contact 301: called, wants a quote."
- "I just had a call with Anna Berger about the quote. Log it as a meeting on her contact and on the renewal deal."
- "Create a deal for Berger GmbH over 12000 in the first stage of the sales pipeline, with Anna Berger as the contact."

## Install

<!-- generated:install -->
All skills of the repo as a Pi package (`-l` installs for the current project only):

```sh
pi install git:github.com/GEKI-AI/skills
```

Only this skill. Copy its folder to `~/.agents/skills/` (all projects) or `.agents/skills/` (one project):

```sh
git clone --depth 1 https://github.com/GEKI-AI/skills.git /tmp/geki-skills
mkdir -p ~/.agents/skills && cp -r /tmp/geki-skills/skills/hubspot ~/.agents/skills/
```

Or tell Pi in one sentence:

```text
Install the skill hubspot from https://github.com/GEKI-AI/skills into ~/.agents/skills, install what its SKILL.md needs, and tell me which environment variables to set.
```

The skill needs Python 3.11+ and nothing else. It uses the standard library only.
<!-- /generated:install -->

## Variables

<!-- generated:variables -->
| Name | Kind |
| --- | --- |
| `HUBSPOT_TOKEN` | secret |

Hosts the skill talks to: `api.hubapi.com`.
<!-- /generated:variables -->

## Setup

<!-- generated:setup -->
Connect HubSpot with a service key in three steps.

1. In HubSpot, open Development, Keys, Service keys, and create a service key. You need to be a super admin or have the permission Developer tools access. Choose Add new scope and add `crm.objects.contacts.read`, `crm.objects.companies.read`, `crm.objects.deals.read` and `crm.objects.owners.read`. The owners scope lets the agent show who owns a record by name. For writing, also add `crm.objects.contacts.write`, `crm.objects.companies.write` and `crm.objects.deals.write`. Notes and meetings need `crm.objects.contacts.write` (or the write scope of the record you attach them to), and `crm.objects.contacts.read` to read meetings. The deal stages come with `crm.objects.deals.read`. When HubSpot answers 403, its message names the scope that is missing. Leave out the write scopes if the agent should only read.
2. Open the service key, choose Show, copy it and set it as `HUBSPOT_TOKEN`. The access token of an existing private app works too. HubSpot does not allow new private apps since 26 October 2026.
3. Check the connection: `python scripts/hubspot.py search contacts --limit 1`.

The skill talks to `https://api.hubapi.com`. HubSpot developer test accounts use the same address.

In a GEKI bot, `HUBSPOT_TOKEN` is a shared credential of the company (an environment variable secret in a vault). A service key belongs to the company, not to a person, so there is no "each person" sign-in for this skill. When each person should work with their own HubSpot account and rights, use HubSpot's MCP server as an MCP connector instead of this skill.
<!-- /generated:setup -->

## Tests

<!-- generated:tests -->
- 18 script tests (pytest) run against a Prism mock built from the vendor OpenAPI spec, which also rejects requests that do not match the spec, on Python 3.11 with only the declared packages.
- 6 agent tasks: a vanilla Pi with a model runs each task against the mock, up to three times. A task passes with two passing runs, judged by the requests the mock saw.
- An optional read-only run against a real account can be started by hand. It is not part of the checks.
<!-- /generated:tests -->

<!-- generated:tested -->
No test result is recorded yet.
<!-- /generated:tested -->

See [CHANGELOG.md](CHANGELOG.md) for versions.
