#!/usr/bin/env python3
"""HubSpot CRM: contacts, companies, deals, meetings, notes, links between records, pipelines, owners.

Needs HUBSPOT_TOKEN (a service key or a private app access token). The API address comes from
HUBSPOT_BASE_URL and defaults to https://api.hubapi.com. Output is JSON on
stdout. An error is JSON on stderr with exit code 1.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta

OBJECTS = ("contacts", "companies", "deals")
READABLE = (*OBJECTS, "meetings")
DEFAULT_PROPERTIES = {
    "contacts": [
        "firstname",
        "lastname",
        "email",
        "phone",
        "company",
        "lifecyclestage",
        "hs_lead_status",
        "hubspot_owner_id",
    ],
    "companies": [
        "name",
        "domain",
        "industry",
        "phone",
        "city",
        "numberofemployees",
        "hubspot_owner_id",
    ],
    "deals": ["dealname", "amount", "dealstage", "pipeline", "closedate", "hubspot_owner_id"],
    "meetings": [
        "hs_meeting_title",
        "hs_meeting_start_time",
        "hs_meeting_end_time",
        "hs_meeting_outcome",
        "hubspot_owner_id",
    ],
}
ASSOCIATION_TYPE = {
    "notes": {"contacts": 202, "companies": 190, "deals": 214},
    "meetings": {"contacts": 200, "companies": 188, "deals": 212},
    "contacts": {"companies": 279, "deals": 4},
    "companies": {"contacts": 280, "deals": 342},
    "deals": {"contacts": 3, "companies": 341},
}
PRIMARY_ASSOCIATION_TYPE = {("contacts", "companies"): 1, ("deals", "companies"): 5}
SINGULAR = {"contacts": "contact", "companies": "company", "deals": "deal", "meetings": "meeting"}
MEETING_OUTCOMES = ("scheduled", "completed", "rescheduled", "no_show", "canceled")
OPERATORS = (
    ("!=", "NEQ"),
    (">=", "GTE"),
    ("<=", "LTE"),
    (">", "GT"),
    ("<", "LT"),
    ("~", "CONTAINS_TOKEN"),
    ("=", "EQ"),
)


def fail(message: str, status: int | None = None, detail: object = None) -> None:
    print(json.dumps({"error": message, "status": status, "detail": detail}), file=sys.stderr)
    sys.exit(1)


def token() -> str:
    value = os.environ.get("HUBSPOT_TOKEN", "").strip()
    if not value:
        fail("HUBSPOT_TOKEN is not set. See references/setup.md.")
    return value


def call(method: str, path: str, params: dict | None = None, body: dict | None = None):
    base = os.environ.get("HUBSPOT_BASE_URL", "").strip() or "https://api.hubapi.com"
    query = urllib.parse.urlencode({k: v for k, v in (params or {}).items() if v is not None})
    url = base.rstrip("/") + path + (f"?{query}" if query else "")
    headers = {"Authorization": f"Bearer {token()}", "Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read() or b"null")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        fail(f"HubSpot answered {exc.code}", exc.code, detail)
    except urllib.error.URLError as exc:
        fail(f"cannot reach HubSpot: {exc.reason}")


def props_arg(kind: str, value: str | None) -> list[str]:
    if value:
        return [p.strip() for p in value.split(",") if p.strip()]
    return DEFAULT_PROPERTIES[kind]


def record(item: dict) -> dict:
    return {
        "id": item.get("id"),
        "properties": {k: v for k, v in (item.get("properties") or {}).items() if v is not None},
        "updated_at": item.get("updatedAt"),
        "archived": item.get("archived", False),
    }


def parse_filter(text: str) -> dict:
    for symbol, operator in OPERATORS:
        name, sep, value = text.partition(symbol)
        if sep and name.strip():
            return {"propertyName": name.strip(), "operator": operator, "value": value.strip()}
    fail(f"cannot read the filter {text!r}: use name=value, name~word, name>5")
    return {}


def parse_props(pairs: list[str]) -> dict:
    found = {}
    for pair in pairs or []:
        name, sep, value = pair.partition("=")
        if not sep or not name.strip():
            fail(f"cannot read {pair!r}: use name=value")
        found[name.strip()] = value
    if not found:
        fail("give at least one --prop name=value")
    return found


def target(text: str, kinds: tuple[str, ...]) -> tuple[str, str]:
    kind, _, record_id = text.partition(":")
    if kind not in kinds or not re.fullmatch(r"\d+", record_id):
        names = [f"{name}:ID" for name in kinds]
        fail(f"cannot read {text!r}: use {', '.join(names[:-1])} or {names[-1]}")
    return kind, record_id


def associations(kind: str, targets: list[str] | None) -> list[dict]:
    """The records a new record is linked to. The first company of a deal or a contact is primary."""
    found = []
    primary_used: set[str] = set()
    for text in targets or []:
        other, record_id = target(text, tuple(ASSOCIATION_TYPE[kind]))
        type_id = ASSOCIATION_TYPE[kind][other]
        if (kind, other) in PRIMARY_ASSOCIATION_TYPE and other not in primary_used:
            type_id = PRIMARY_ASSOCIATION_TYPE[(kind, other)]
            primary_used.add(other)
        found.append(
            {
                "to": {"id": record_id},
                "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": type_id}],
            }
        )
    return found


def moment(text: str, flag: str) -> datetime:
    try:
        value = datetime.fromisoformat(text.strip())
    except ValueError:
        fail(f"cannot read {flag} {text!r}: use 2026-03-02T14:00+01:00")
    if value.tzinfo is None:
        fail(f"{flag} needs a time zone: 2026-03-02T14:00+01:00, or Z for UTC")
    return value.astimezone(UTC)


def stamp(value: datetime) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def body_text(args: argparse.Namespace) -> str:
    return (sys.stdin.read() if args.body_file == "-" else args.body) or ""


def cmd_search(args: argparse.Namespace) -> None:
    body: dict = {
        "limit": max(1, min(args.limit, 100)),
        "after": args.after or "0",
        "properties": props_arg(args.object, args.properties),
        "sorts": [],
        "filterGroups": [{"filters": [parse_filter(f) for f in args.filter]}]
        if args.filter
        else [],
    }
    if args.query:
        body["query"] = args.query
    data = call("POST", f"/crm/v3/objects/{args.object}/search", body=body)
    after = ((data.get("paging") or {}).get("next") or {}).get("after")
    print(
        json.dumps(
            {
                "total": data.get("total"),
                "results": [record(i) for i in data.get("results") or []],
                "next": after,
            }
        )
    )


def cmd_get(args: argparse.Namespace) -> None:
    data = call(
        "GET",
        f"/crm/v3/objects/{args.object}/{urllib.parse.quote(args.id)}",
        {"properties": ",".join(props_arg(args.object, args.properties))},
    )
    print(json.dumps(record(data)))


def cmd_create(args: argparse.Namespace) -> None:
    data = call(
        "POST",
        f"/crm/v3/objects/{args.object}",
        body={
            "properties": parse_props(args.prop),
            "associations": associations(args.object, args.to),
        },
    )
    print(json.dumps(record(data)))


def cmd_update(args: argparse.Namespace) -> None:
    data = call(
        "PATCH",
        f"/crm/v3/objects/{args.object}/{urllib.parse.quote(args.id)}",
        body={"properties": parse_props(args.prop)},
    )
    print(json.dumps(record(data)))


def cmd_note(args: argparse.Namespace) -> None:
    linked = associations("notes", args.to)
    text = body_text(args)
    if not text:
        fail("give the text with --body or --body-file -")
    body = {
        "properties": {"hs_note_body": text, "hs_timestamp": stamp(datetime.now(UTC))},
        "associations": linked,
    }
    print(json.dumps(record(call("POST", "/crm/v3/objects/notes", body=body))))


def cmd_meeting(args: argparse.Namespace) -> None:
    now = datetime.now(UTC)
    start = moment(args.start, "--start") if args.start else now
    end = None
    if args.end:
        end = moment(args.end, "--end")
    elif args.minutes:
        end = start + timedelta(minutes=args.minutes)
    if end is not None and end <= start:
        fail("the end of the meeting must be after its start")
    outcome = args.outcome or ("completed" if start <= now else "scheduled")
    properties = {
        "hs_timestamp": stamp(start),
        "hs_meeting_start_time": stamp(start),
        "hs_meeting_title": args.title,
        "hs_meeting_outcome": outcome.upper(),
    }
    if end is not None:
        properties["hs_meeting_end_time"] = stamp(end)
    text = body_text(args)
    if text:
        properties["hs_meeting_body"] = text
    if args.location:
        properties["hs_meeting_location"] = args.location
    if args.owner:
        properties["hubspot_owner_id"] = args.owner
    body = {"properties": properties, "associations": associations("meetings", args.to)}
    print(json.dumps(record(call("POST", "/crm/v3/objects/meetings", body=body))))


def cmd_link(args: argparse.Namespace) -> None:
    source, source_id = target(args.source, tuple(SINGULAR))
    other, other_id = target(args.target, tuple(SINGULAR))
    if source == other:
        fail("link two records of different kinds, for example deals:ID contacts:ID")
    call(
        "PUT",
        f"/crm/v4/objects/{SINGULAR[source]}/{source_id}"
        f"/associations/default/{SINGULAR[other]}/{other_id}",
    )
    print(
        json.dumps(
            {
                "linked": True,
                "from": {"object": source, "id": source_id},
                "to": {"object": other, "id": other_id},
            }
        )
    )


def cmd_linked(args: argparse.Namespace) -> None:
    source, source_id = target(args.record, tuple(SINGULAR))
    if source == args.object:
        fail("ask for records of another kind, for example companies:ID deals")
    data = call(
        "GET",
        f"/crm/v4/objects/{SINGULAR[source]}/{source_id}/associations/{SINGULAR[args.object]}",
        {"limit": max(1, min(args.limit, 100)), "after": args.after},
    )
    after = ((data.get("paging") or {}).get("next") or {}).get("after")
    ids = [str(item.get("toObjectId")) for item in data.get("results") or []]
    results = []
    if ids:
        read = call(
            "POST",
            f"/crm/v3/objects/{args.object}/batch/read",
            body={
                "inputs": [{"id": found} for found in ids],
                "properties": props_arg(args.object, args.properties),
                "propertiesWithHistory": [],
            },
        )
        results = [record(item) for item in read.get("results") or []]
    print(json.dumps({"total": len(ids), "results": results, "next": after}))


def cmd_pipelines(args: argparse.Namespace) -> None:
    data = call("GET", "/crm/v3/pipelines/deals")
    pipelines = []
    for pipeline in sorted(data.get("results") or [], key=lambda p: p.get("displayOrder") or 0):
        stages = sorted(pipeline.get("stages") or [], key=lambda s: s.get("displayOrder") or 0)
        pipelines.append(
            {
                "id": pipeline.get("id"),
                "label": pipeline.get("label"),
                "stages": [
                    {
                        "id": stage.get("id"),
                        "label": stage.get("label"),
                        "probability": (stage.get("metadata") or {}).get("probability"),
                        "closed": (stage.get("metadata") or {}).get("isClosed") == "true",
                    }
                    for stage in stages
                    if not stage.get("archived")
                ],
            }
        )
    print(json.dumps({"results": pipelines}))


def cmd_owners(args: argparse.Namespace) -> None:
    data = call(
        "GET",
        "/crm/v3/owners",
        {"limit": max(1, min(args.limit, 100)), "after": args.after, "email": args.email},
    )
    after = ((data.get("paging") or {}).get("next") or {}).get("after")
    owners = [
        {
            "id": item.get("id"),
            "name": " ".join(p for p in (item.get("firstName"), item.get("lastName")) if p),
            "email": item.get("email"),
            "archived": item.get("archived", False),
        }
        for item in data.get("results") or []
    ]
    print(json.dumps({"results": owners, "next": after}))


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description="HubSpot CRM. JSON output.")
    sub = root.add_subparsers(dest="command", required=True)

    def add(name: str, run, help_text: str):
        p = sub.add_parser(name, help=help_text)
        p.set_defaults(run=run)
        return p

    p = add("search", cmd_search, "search records")
    p.add_argument("object", choices=READABLE)
    p.add_argument("--query", help="words to find")
    p.add_argument(
        "--filter",
        action="append",
        default=[],
        help="name=value, name~word, name>5; repeat for AND",
    )
    p.add_argument("--properties", help="comma-separated property names")
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--after", help="the `next` value of the previous result")
    p = add("get", cmd_get, "read one record")
    p.add_argument("object", choices=READABLE)
    p.add_argument("id")
    p.add_argument("--properties", help="comma-separated property names")
    p = add("create", cmd_create, "create a record")
    p.add_argument("object", choices=OBJECTS)
    p.add_argument("--prop", action="append", default=[], help="name=value, repeat")
    p.add_argument(
        "--to", action="append", default=[], help="link the new record: contacts:ID; repeat"
    )
    p = add("update", cmd_update, "change a record")
    p.add_argument("object", choices=READABLE)
    p.add_argument("id")
    p.add_argument("--prop", action="append", default=[], help="name=value, repeat")
    p = add("note", cmd_note, "add a note to contacts, companies or deals")
    p.add_argument(
        "--to", action="append", required=True, help="contacts:ID, companies:ID or deals:ID; repeat"
    )
    p.add_argument("--body", help="text of the note")
    p.add_argument("--body-file", help="- to read the text from standard input")
    p = add("meeting", cmd_meeting, "log a meeting on contacts, companies or deals")
    p.add_argument(
        "--to", action="append", required=True, help="contacts:ID, companies:ID or deals:ID; repeat"
    )
    p.add_argument("--title", required=True)
    p.add_argument("--body", help="what was discussed")
    p.add_argument("--body-file", help="- to read the text from standard input")
    p.add_argument("--start", help="2026-03-02T14:00+01:00; default: now")
    p.add_argument("--end", help="2026-03-02T14:45+01:00")
    p.add_argument("--minutes", type=int, help="length, instead of --end")
    p.add_argument("--outcome", choices=MEETING_OUTCOMES, help="default: completed, or scheduled")
    p.add_argument("--location")
    p.add_argument("--owner", help="owner id, see owners")
    p = add("link", cmd_link, "link two records that exist")
    p.add_argument("source", help="deals:ID")
    p.add_argument("target", help="contacts:ID")
    p = add("linked", cmd_linked, "list the records linked to a record")
    p.add_argument("record", help="companies:ID")
    p.add_argument("object", choices=READABLE)
    p.add_argument("--properties", help="comma-separated property names")
    p.add_argument("--limit", type=int, default=100)
    p.add_argument("--after", help="the `next` value of the previous result")
    p = add("pipelines", cmd_pipelines, "list the deal pipelines with their stages")
    p = add("owners", cmd_owners, "list the owners (users) with id, name and email")
    p.add_argument("--email", help="only the owner with this email address")
    p.add_argument("--limit", type=int, default=100)
    p.add_argument("--after", help="the `next` value of the previous result")
    return root


def main() -> None:
    args = parser().parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
