import pytest


def test_search_sends_query_filters_and_paging(cli, mock):
    result = cli(
        "search",
        "contacts",
        "--query",
        "anna",
        "--filter",
        "lifecyclestage=lead",
        "--filter",
        "createdate>2026-01-01",
        "--limit",
        "5",
    )
    assert result.code == 0, result.err
    data = result.json
    assert data["total"] == 2 and data["next"] == "2"
    assert data["results"][0]["id"] == "301"
    assert data["results"][0]["properties"]["email"] == "anna@example.com"
    assert "phone" not in data["results"][0]["properties"]
    sent = mock.requests[0]
    assert (sent["method"], sent["path"]) == ("POST", "/crm/v3/objects/contacts/search")
    body = sent["body"]
    assert body["query"] == "anna"
    assert body["limit"] == 5
    assert body["filterGroups"] == [
        {
            "filters": [
                {"propertyName": "lifecyclestage", "operator": "EQ", "value": "lead"},
                {"propertyName": "createdate", "operator": "GT", "value": "2026-01-01"},
            ]
        }
    ]
    assert "email" in body["properties"]


def test_search_deals_with_properties(cli, mock):
    result = cli("search", "deals", "--filter", "amount>10000", "--properties", "dealname,amount")
    assert result.json["results"][0]["properties"]["dealname"] == "Berger GmbH renewal"
    assert mock.requests[0]["body"]["properties"] == ["dealname", "amount"]


def test_get_asks_for_default_properties(cli, mock):
    result = cli("get", "companies", "5123")
    assert result.json["properties"]["name"] == "Berger GmbH"
    sent = mock.requests[0]
    assert sent["path"] == "/crm/v3/objects/companies/5123"
    assert "domain" in sent["query"]["properties"].split(",")


def test_create(cli, mock):
    result = cli(
        "create", "contacts", "--prop", "email=carla@example.com", "--prop", "firstname=Carla"
    )
    assert result.code == 0, result.err
    assert result.json["id"] == "303"
    sent = mock.requests[0]
    assert (sent["method"], sent["path"]) == ("POST", "/crm/v3/objects/contacts")
    assert sent["body"]["properties"] == {"email": "carla@example.com", "firstname": "Carla"}


def test_update(cli, mock):
    result = cli("update", "deals", "8801", "--prop", "dealstage=closedwon")
    assert result.json["properties"]["dealstage"] == "closedwon"
    sent = mock.requests[0]
    assert (sent["method"], sent["path"]) == ("PATCH", "/crm/v3/objects/deals/8801")
    assert sent["body"] == {"properties": {"dealstage": "closedwon"}}


def test_note_is_associated_with_records(cli, mock):
    result = cli(
        "note", "--to", "contacts:301", "--to", "companies:5123", "--body", "Called, wants a quote."
    )
    assert result.code == 0, result.err
    assert result.json["id"] == "9001"
    body = mock.requests[0]["body"]
    assert mock.requests[0]["path"] == "/crm/v3/objects/notes"
    assert body["properties"]["hs_note_body"] == "Called, wants a quote."
    assert body["properties"]["hs_timestamp"].endswith("Z")
    assert [(a["to"]["id"], a["types"][0]["associationTypeId"]) for a in body["associations"]] == [
        ("301", 202),
        ("5123", 190),
    ]
    assert body["associations"][0]["types"][0]["associationCategory"] == "HUBSPOT_DEFINED"


def test_bad_filter_and_prop_are_errors(cli):
    assert cli("search", "contacts", "--filter", "nonsense").code == 1
    result = cli("create", "contacts", "--prop", "novalue")
    assert result.code == 1 and "name=value" in result.error["error"]
    result = cli("note", "--to", "tickets:1", "--body", "x")
    assert result.code == 1 and "contacts:ID" in result.error["error"]


def test_token_is_only_in_the_authorization_header(cli, mock):
    cli("get", "contacts", "301")
    request = mock.requests[0]
    assert request["headers"]["authorization"] == "Bearer test-token"
    assert "test-token" not in request["path"] + str(request["query"])


def test_missing_token_is_a_json_error(cli):
    result = cli("get", "contacts", "1", extra={"HUBSPOT_TOKEN": ""})
    assert result.code == 1
    assert "HUBSPOT_TOKEN is not set" in result.error["error"]


def test_http_error_is_a_json_error(cli, mock):
    mock.routes.insert(
        0,
        {
            "method": "GET",
            "path": "/crm/v3/objects/contacts/{id}",
            "status": 403,
            "body": {"message": "missing scope crm.objects.contacts.read"},
        },
    )
    result = cli("get", "contacts", "301")
    assert result.code == 1
    assert result.error["status"] == 403
    assert "crm.objects.contacts.read" in result.error["detail"]


@pytest.mark.real_api
def test_real_search(real_cli):
    result = real_cli("search", "contacts", "--limit", "1")
    assert result.code == 0, result.err
    assert "results" in result.json


def test_owners_lists_id_name_and_email(cli, mock):
    result = cli("owners", "--email", "mara@example.com")
    assert result.code == 0, result.err
    assert result.json["results"][0] == {
        "id": "71",
        "name": "Mara Lindner",
        "email": "mara@example.com",
        "archived": False,
    }
    sent = mock.requests[0]
    assert (sent["method"], sent["path"]) == ("GET", "/crm/v3/owners")
    assert sent["query"]["email"] == "mara@example.com"


def test_create_deal_links_company_and_contact(cli, mock):
    result = cli(
        "create",
        "deals",
        "--prop",
        "dealname=Berger GmbH expansion",
        "--prop",
        "dealstage=appointmentscheduled",
        "--to",
        "companies:5123",
        "--to",
        "contacts:301",
    )
    assert result.code == 0, result.err
    assert result.json["id"] == "8802"
    body = mock.requests[0]["body"]
    assert [(a["to"]["id"], a["types"][0]["associationTypeId"]) for a in body["associations"]] == [
        ("5123", 5),
        ("301", 3),
    ]


def test_meeting_sends_utc_times_and_links(cli, mock):
    result = cli(
        "meeting",
        "--to",
        "contacts:301",
        "--to",
        "deals:8801",
        "--title",
        "Quote review",
        "--body",
        "Went through the quote.",
        "--start",
        "2026-11-02T14:00+01:00",
        "--minutes",
        "45",
    )
    assert result.code == 0, result.err
    assert result.json["id"] == "7001"
    sent = mock.requests[0]
    assert (sent["method"], sent["path"]) == ("POST", "/crm/v3/objects/meetings")
    assert sent["body"]["properties"] == {
        "hs_timestamp": "2026-11-02T13:00:00.000Z",
        "hs_meeting_start_time": "2026-11-02T13:00:00.000Z",
        "hs_meeting_end_time": "2026-11-02T13:45:00.000Z",
        "hs_meeting_title": "Quote review",
        "hs_meeting_body": "Went through the quote.",
        "hs_meeting_outcome": "COMPLETED",
    }
    assert [
        (a["to"]["id"], a["types"][0]["associationTypeId"]) for a in sent["body"]["associations"]
    ] == [("301", 200), ("8801", 212)]


def test_meeting_start_needs_a_time_zone(cli, mock):
    result = cli("meeting", "--to", "contacts:301", "--title", "x", "--start", "2026-11-02T14:00")
    assert result.code == 1 and "time zone" in result.error["error"]
    assert mock.requests == []


def test_link_uses_the_default_association(cli, mock):
    result = cli("link", "deals:8801", "contacts:301")
    assert result.code == 0, result.err
    assert result.json["linked"] is True
    sent = mock.requests[0]
    assert (sent["method"], sent["path"]) == (
        "PUT",
        "/crm/v4/objects/deal/8801/associations/default/contact/301",
    )


def test_linked_reads_the_records(cli, mock):
    result = cli("linked", "companies:5123", "deals")
    assert result.code == 0, result.err
    assert result.json["total"] == 1
    assert result.json["results"][0]["properties"]["dealname"] == "Berger GmbH renewal"
    assert mock.requests[0]["path"] == "/crm/v4/objects/company/5123/associations/deal"
    read = mock.requests[1]
    assert read["path"] == "/crm/v3/objects/deals/batch/read"
    assert read["body"]["inputs"] == [{"id": "8801"}]
    assert "dealstage" in read["body"]["properties"]


def test_pipelines_lists_stages_in_order(cli, mock):
    result = cli("pipelines")
    assert result.code == 0, result.err
    pipeline = result.json["results"][0]
    assert (pipeline["id"], pipeline["label"]) == ("default", "Sales Pipeline")
    assert [stage["id"] for stage in pipeline["stages"]] == [
        "appointmentscheduled",
        "contractsent",
        "closedwon",
    ]
    assert pipeline["stages"][2] == {
        "id": "closedwon",
        "label": "Closed won",
        "probability": "1.0",
        "closed": True,
    }
    assert mock.requests[0]["path"] == "/crm/v3/pipelines/deals"
