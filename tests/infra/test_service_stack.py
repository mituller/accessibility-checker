"""Service stack (feature 002 I-01 to I-13, I-17, I-19, I-21; feature 004 I-22 to I-25). Placeholder config."""

import json
from typing import Any

from aws_cdk.assertions import Match, Template

HOST = "a11y.example.com"
ZONE_ID = "Z0000000000000"
EMAIL = "alerts@example.com"
VERSION = "0" * 40


def resources(template: Template, kind: str) -> dict[str, dict[str, Any]]:
    return dict(template.find_resources(kind))  # pyright: ignore[reportReturnType]


def only(template: Template, kind: str) -> tuple[str, dict[str, Any]]:
    found = resources(template, kind)
    assert len(found) == 1, f"expected one {kind}, found {len(found)}"
    return next(iter(found.items()))


def props(template: Template, kind: str) -> dict[str, Any]:
    return only(template, kind)[1]["Properties"]


# --- US1 -------------------------------------------------------------------------------------------------------


def test_i01_function(service: Template) -> None:
    function = props(service, "AWS::Lambda::Function")
    assert function["PackageType"] == "Image"
    assert function["Architectures"] == ["arm64"]
    assert function["MemorySize"] == 2048  # Chromium (feature 004, ADR-0007)
    assert function["Timeout"] == 28
    assert function["FunctionName"] == "a11y-audit"
    assert function["ReservedConcurrentExecutions"] == 10  # equal to the burst limit (ADR-0002 as amended)
    env = function["Environment"]["Variables"]
    assert env["A11Y_ALLOWED_HOSTS"] == HOST
    assert env["A11Y_VERSION"] == VERSION
    table_id = only(service, "AWS::DynamoDB::Table")[0]
    assert env["A11Y_SCAN_LIMIT_TABLE"] == {"Ref": table_id}
    assert EMAIL not in str(env)
    assert "111111111111" not in str(env)


def test_i02_version_and_alias(service: Template) -> None:
    version_id, version = only(service, "AWS::Lambda::Version")
    assert version["Properties"]["Description"] == VERSION
    assert version["DeletionPolicy"] == "Retain"  # earlier versions stay available for rollback (research R5)
    alias = props(service, "AWS::Lambda::Alias")
    assert alias["Name"] == "live"
    assert alias["FunctionVersion"] == {"Fn::GetAtt": [version_id, "Version"]}


def route_props(service: Template) -> dict[str, dict[str, Any]]:
    """Each API route's properties, by route key."""
    return {
        r["Properties"]["RouteKey"]: r["Properties"] for r in resources(service, "AWS::ApiGatewayV2::Route").values()
    }


def test_i03_single_route_to_alias(service: Template) -> None:
    route = route_props(service)["ANY /mcp"]
    integration = props(service, "AWS::ApiGatewayV2::Integration")
    assert integration["IntegrationType"] == "AWS_PROXY"
    assert integration["TimeoutInMillis"] == 29000
    alias_id = only(service, "AWS::Lambda::Alias")[0]
    assert integration["IntegrationUri"] == {"Ref": alias_id}
    assert route.get("AuthorizationType", "NONE") == "NONE"  # FR-002: no sign-in


def test_i05_single_address(service: Template) -> None:
    api = props(service, "AWS::ApiGatewayV2::Api")
    assert api["DisableExecuteApiEndpoint"] is True
    assert api["ProtocolType"] == "HTTP"


def test_i06_custom_domain(service: Template) -> None:
    domain = props(service, "AWS::ApiGatewayV2::DomainName")
    assert domain["DomainName"] == HOST
    config = domain["DomainNameConfigurations"][0]
    assert config["EndpointType"] == "REGIONAL"
    assert config["SecurityPolicy"] == "TLS_1_2"
    cert_id, cert = only(service, "AWS::CertificateManager::Certificate")
    assert config["CertificateArn"] == {"Ref": cert_id}
    assert cert["Properties"]["DomainName"] == HOST
    assert cert["Properties"]["ValidationMethod"] == "DNS"
    assert cert["Properties"]["DomainValidationOptions"] == [{"DomainName": HOST, "HostedZoneId": ZONE_ID}]
    mapping = props(service, "AWS::ApiGatewayV2::ApiMapping")
    assert mapping["Stage"] == "$default"
    assert props(service, "AWS::ApiGatewayV2::Stage")["StageName"] == "$default"


def test_i07_only_our_dns_records(service: Template) -> None:
    records = resources(service, "AWS::Route53::RecordSet")
    kinds = sorted(r["Properties"]["Type"] for r in records.values())
    assert kinds == ["A", "AAAA"]
    for record in records.values():
        assert record["Properties"]["Name"] == f"{HOST}."
        assert record["Properties"]["HostedZoneId"] == ZONE_ID
        assert "AliasTarget" in record["Properties"]
    assert not resources(service, "AWS::Route53::HostedZone")


def test_i19_function_role_minimal(service: Template) -> None:
    allowed = {
        "logs:CreateLogStream",
        "logs:PutLogEvents",
        "dynamodb:GetItem",
        "dynamodb:PutItem",
        "ecr:BatchCheckLayerAvailability",
        "ecr:GetDownloadUrlForLayer",
        "ecr:BatchGetImage",
    }
    role_id = props(service, "AWS::Lambda::Function")["Role"]["Fn::GetAtt"][0]
    role = resources(service, "AWS::IAM::Role")[role_id]["Properties"]
    assert not role.get("ManagedPolicyArns")
    statements: list[dict[str, Any]] = []
    for policy in resources(service, "AWS::IAM::Policy").values():
        if {"Ref": role_id} in policy["Properties"]["Roles"]:
            statements.extend(policy["Properties"]["PolicyDocument"]["Statement"])
    for statement in role.get("Policies", []):
        statements.extend(statement["PolicyDocument"]["Statement"])
    assert statements
    for statement in statements:
        actions = statement["Action"] if isinstance(statement["Action"], list) else [statement["Action"]]
        assert set(actions) <= allowed, actions
        assert statement["Resource"] != "*"
        if any(action.startswith("logs:") for action in actions):
            log_group_id = only(service, "AWS::Logs::LogGroup")[0]
            assert statement["Resource"] == {"Fn::GetAtt": [log_group_id, "Arn"]}
        if any(action.startswith("dynamodb:") for action in actions):
            assert set(actions) == {"dynamodb:GetItem", "dynamodb:PutItem"}
            table_id = only(service, "AWS::DynamoDB::Table")[0]
            assert statement["Resource"] == {"Fn::GetAtt": [table_id, "Arn"]}


def test_public_url_output(service: Template) -> None:
    service.has_output("PublicUrl", {"Value": f"https://{HOST}/mcp"})
    service.has_output("FunctionName", Match.any_value())


# --- US2 -------------------------------------------------------------------------------------------------------

PROJECT_TAG = {"Key": "project", "Value": "a11y-audit"}


def topic_id(template: Template) -> str:
    return only(template, "AWS::SNS::Topic")[0]


def test_i04_throttling(service: Template) -> None:
    settings = props(service, "AWS::ApiGatewayV2::Stage")["DefaultRouteSettings"]
    assert settings["ThrottlingRateLimit"] == 1
    assert settings["ThrottlingBurstLimit"] == 10


def test_i09_budget(service: Template) -> None:
    budget = props(service, "AWS::Budgets::Budget")
    data = budget["Budget"]
    assert data["BudgetType"] == "COST"
    assert data["TimeUnit"] == "MONTHLY"
    assert data["BudgetLimit"] == {"Amount": 5, "Unit": "USD"}
    assert data["CostFilters"] == {"TagKeyValue": ["user:project$a11y-audit"]}
    notifications = budget["NotificationsWithSubscribers"]
    found = sorted((n["Notification"]["NotificationType"], n["Notification"]["Threshold"]) for n in notifications)
    assert found == [("ACTUAL", 20), ("ACTUAL", 100), ("FORECASTED", 100)]
    for notification in notifications:
        assert notification["Notification"]["ComparisonOperator"] == "GREATER_THAN"
        assert notification["Notification"]["ThresholdType"] == "PERCENTAGE"
        assert notification["Subscribers"] == [{"SubscriptionType": "SNS", "Address": {"Ref": topic_id(service)}}]


def test_i10_alert_topic(service: Template) -> None:
    topic = props(service, "AWS::SNS::Topic")
    assert topic["TopicName"] == "a11y-audit-alerts"
    assert "KmsMasterKeyId" not in topic
    subscription = props(service, "AWS::SNS::Subscription")
    assert subscription["Protocol"] == "email"
    assert subscription["Endpoint"] == EMAIL
    assert subscription["TopicArn"] == {"Ref": topic_id(service)}
    policy = props(service, "AWS::SNS::TopicPolicy")
    publishers: set[str] = set()
    for statement in policy["PolicyDocument"]["Statement"]:
        if statement["Action"] == "sns:Publish" and statement["Effect"] == "Allow":
            principal = statement["Principal"]["Service"]
            publishers.update(principal if isinstance(principal, list) else [principal])
            assert statement["Resource"] == {"Ref": topic_id(service)}
    assert publishers == {"budgets.amazonaws.com", "cloudwatch.amazonaws.com"}
    assert not resources(service, "AWS::KMS::Key")


def alarms(template: Template) -> list[dict[str, Any]]:
    return [r["Properties"] for r in resources(template, "AWS::CloudWatch::Alarm").values()]


def test_i21_traffic_alarm(service: Template) -> None:
    api_id = only(service, "AWS::ApiGatewayV2::Api")[0]
    [alarm] = [a for a in alarms(service) if a.get("MetricName") == "Count"]
    assert alarm["Namespace"] == "AWS/ApiGateway"
    assert alarm["Statistic"] == "Sum"
    assert alarm["Period"] == 3600
    assert alarm["EvaluationPeriods"] == 1
    assert alarm["ComparisonOperator"] == "GreaterThanThreshold"
    assert alarm["Threshold"] == 1000
    assert alarm["TreatMissingData"] == "notBreaching"
    assert alarm["AlarmActions"] == [{"Ref": topic_id(service)}]
    dimensions = {d["Name"]: d["Value"] for d in alarm["Dimensions"]}
    assert dimensions == {"ApiId": {"Ref": api_id}, "Stage": "$default"}


def _without_limits(template: Template) -> dict[str, Any]:
    document = dict(template.to_json())
    for resource in document["Resources"].values():
        properties = resource.get("Properties", {})
        properties.pop("ReservedConcurrentExecutions", None)
        properties.pop("DefaultRouteSettings", None)
    return document


def test_i13_offline(service: Template, service_offline: Template) -> None:
    settings = props(service_offline, "AWS::ApiGatewayV2::Stage")["DefaultRouteSettings"]
    assert settings["ThrottlingRateLimit"] == 0
    assert settings["ThrottlingBurstLimit"] == 0
    assert props(service_offline, "AWS::Lambda::Function")["ReservedConcurrentExecutions"] == 0
    assert _without_limits(service_offline) == _without_limits(service)


# Resource types that accept tags in this stack. Each must carry project=a11y-audit (cost filter, SC-006).
TAGGED_TYPES = {
    "AWS::Lambda::Function",
    "AWS::IAM::Role",
    "AWS::Logs::LogGroup",
    "AWS::ApiGatewayV2::Api",
    "AWS::ApiGatewayV2::Stage",
    "AWS::ApiGatewayV2::DomainName",
    "AWS::CertificateManager::Certificate",
    "AWS::SNS::Topic",
    "AWS::CloudWatch::Alarm",
    "AWS::DynamoDB::Table",
}


def has_project_tag(properties: dict[str, Any]) -> bool:
    tags = properties.get("Tags")
    if isinstance(tags, dict):  # API Gateway v2 uses a map
        return tags.get("project") == "a11y-audit"
    return isinstance(tags, list) and PROJECT_TAG in tags


def test_i17_tags(service: Template) -> None:
    document = service.to_json()
    seen: set[str] = set()
    for logical_id, resource in document["Resources"].items():
        kind = resource["Type"]
        properties = resource.get("Properties", {})
        if kind in TAGGED_TYPES or "Tags" in properties:
            assert has_project_tag(properties), f"{logical_id} ({kind}) has no project tag"
            seen.add(kind)
    assert seen >= TAGGED_TYPES


# --- US3 -------------------------------------------------------------------------------------------------------


def test_i08_logs(service: Template) -> None:
    [(log_id, log_group)] = resources(service, "AWS::Logs::LogGroup").items()
    assert log_group["Properties"]["LogGroupName"] == "/aws/lambda/a11y-audit"
    assert log_group["Properties"]["RetentionInDays"] == 30
    assert log_group["DeletionPolicy"] == "Delete"
    assert props(service, "AWS::Lambda::Function")["LoggingConfig"]["LogGroup"] == {"Ref": log_id}
    stage = props(service, "AWS::ApiGatewayV2::Stage")
    assert "AccessLogSettings" not in stage  # no access log: a flood of refused requests costs nothing to log


def test_i11_server_error_alarm(service: Template) -> None:
    api_id = only(service, "AWS::ApiGatewayV2::Api")[0]
    [alarm] = [a for a in alarms(service) if "Metrics" in a]
    assert alarm["ComparisonOperator"] == "GreaterThanOrEqualToThreshold"
    assert alarm["Threshold"] == 1
    assert alarm["EvaluationPeriods"] == 1
    assert alarm["TreatMissingData"] == "notBreaching"
    assert alarm["AlarmActions"] == [{"Ref": topic_id(service)}]
    queries = {q["Id"]: q for q in alarm["Metrics"]}
    [expression] = [q for q in queries.values() if "Expression" in q]
    assert expression.get("ReturnData", True) is True
    inputs = [q for q in queries.values() if "MetricStat" in q]
    for query in inputs:
        assert query["ReturnData"] is False
        assert query["MetricStat"]["Period"] == 3600
        assert query["MetricStat"]["Stat"] == "Sum"
        assert query["Id"] in expression["Expression"]
    found = {
        (q["MetricStat"]["Metric"]["Namespace"], q["MetricStat"]["Metric"]["MetricName"]): q["MetricStat"]["Metric"]
        for q in inputs
    }
    assert set(found) == {("AWS/ApiGateway", "5xx"), ("A11yAudit", "Errors")}
    api_dims = {d["Name"]: d["Value"] for d in found["AWS/ApiGateway", "5xx"]["Dimensions"]}
    assert api_dims == {"ApiId": {"Ref": api_id}, "Stage": "$default"}
    assert "Dimensions" not in found["A11yAudit", "Errors"]  # the all-tools series (O-09)
    names = json.dumps(alarm["Metrics"])
    assert "4xx" not in names and "429" not in names  # refused requests are not errors


def test_i12_certificate_alarm(service: Template) -> None:
    cert_id = only(service, "AWS::CertificateManager::Certificate")[0]
    [alarm] = [a for a in alarms(service) if a.get("MetricName") == "DaysToExpiry"]
    assert alarm["Namespace"] == "AWS/CertificateManager"
    assert alarm["Dimensions"] == [{"Name": "CertificateArn", "Value": {"Ref": cert_id}}]
    assert alarm["ComparisonOperator"] == "LessThanThreshold"
    assert alarm["Threshold"] == 14
    assert alarm["Period"] == 86400
    assert alarm["Statistic"] == "Minimum"
    assert alarm["TreatMissingData"] == "notBreaching"
    assert alarm["AlarmActions"] == [{"Ref": topic_id(service)}]


def test_three_alarms_only(service: Template) -> None:
    assert len(alarms(service)) == 3


# --- Feature 004 -------------------------------------------------------------------------------------------------


def test_i22_page_route(service: Template) -> None:
    routes = route_props(service)
    # Nothing else: other paths and methods get API Gateway's 404.
    assert set(routes) == {"ANY /mcp", "GET /", "GET /robots.txt"}
    integration_id = only(service, "AWS::ApiGatewayV2::Integration")[0]  # one integration, to the live alias
    for route in routes.values():
        assert route["Target"] == {"Fn::Join": ["", ["integrations/", {"Ref": integration_id}]]}
        assert route.get("AuthorizationType", "NONE") == "NONE"
    permissions = resources(service, "AWS::Lambda::Permission")
    alias_id = only(service, "AWS::Lambda::Alias")[0]
    for permission in permissions.values():
        assert permission["Properties"]["FunctionName"] == {"Ref": alias_id}
        assert permission["Properties"]["Action"] == "lambda:InvokeFunction"
    assert len(permissions) == 3  # one per route, each scoped to its route's path


def test_i23_limits_unchanged(service: Template) -> None:
    settings = props(service, "AWS::ApiGatewayV2::Stage")["DefaultRouteSettings"]
    assert (settings["ThrottlingRateLimit"], settings["ThrottlingBurstLimit"]) == (1, 10)
    assert props(service, "AWS::Lambda::Function")["ReservedConcurrentExecutions"] == 10
    assert props(service, "AWS::Lambda::Function")["Timeout"] == 28
    assert len(alarms(service)) == 3
    assert "RouteSettings" not in props(service, "AWS::ApiGatewayV2::Stage")  # no per-route limits for the page


def test_i24_scan_limit_table(service: Template) -> None:
    """ADR-0008, research R6: one on-demand table with an expiry attribute."""
    _, table = only(service, "AWS::DynamoDB::Table")
    properties = table["Properties"]
    assert properties["TableName"] == "a11y-audit-scan-limit"
    assert properties["BillingMode"] == "PAY_PER_REQUEST"
    assert properties["KeySchema"] == [{"AttributeName": "pk", "KeyType": "HASH"}]
    assert properties["AttributeDefinitions"] == [{"AttributeName": "pk", "AttributeType": "S"}]
    assert properties["TimeToLiveSpecification"] == {"AttributeName": "expires", "Enabled": True}
    assert "ProvisionedThroughput" not in properties
    assert "StreamSpecification" not in properties
    assert table["DeletionPolicy"] == "Delete"


def test_i25_only_the_function_uses_the_table(service: Template) -> None:
    table_id = only(service, "AWS::DynamoDB::Table")[0]
    users = [
        logical_id
        for logical_id, policy in resources(service, "AWS::IAM::Policy").items()
        if table_id in json.dumps(policy["Properties"]["PolicyDocument"])
    ]
    assert len(users) == 1
