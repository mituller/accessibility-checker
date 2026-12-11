"""Deploy access stack and synthesis rules (plan Test Plan I-14 to I-18, I-20)."""

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import aws_cdk as cdk
from aws_cdk.assertions import Template

from a11y_infra.app_builder import BOOTSTRAP_QUALIFIER, build_app
from cdk_support import placeholder_config, stack

ACCOUNT = "111111111111"
REGION = "us-east-1"
ZONE_ID = "Z0000000000000"
EMAIL = "alerts@example.com"
DOMAIN = "example.com"
OIDC = "token.actions.githubusercontent.com"
ARN = f"{REGION}:{ACCOUNT}"
Statement = dict[str, Any]


def as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else [value]  # pyright: ignore[reportUnknownVariableType]


def statements(template: Template) -> Iterator[tuple[str, Statement]]:
    """Every IAM statement in the template: identity policies, managed policies, inline role policies."""
    document = template.to_json()
    for logical_id, resource in document["Resources"].items():
        properties = resource.get("Properties", {})
        if resource["Type"] in ("AWS::IAM::Policy", "AWS::IAM::ManagedPolicy"):
            for statement in properties["PolicyDocument"]["Statement"]:
                yield logical_id, statement
        if resource["Type"] == "AWS::IAM::Role":
            for inline in properties.get("Policies", []):
                for statement in inline["PolicyDocument"]["Statement"]:
                    yield logical_id, statement


def github_role(access: Template) -> tuple[str, dict[str, Any]]:
    roles = access.find_resources("AWS::IAM::Role")
    [(role_id, role)] = [(k, v) for k, v in roles.items() if v["Properties"].get("RoleName") == "A11yAuditGitHubDeploy"]
    return role_id, role["Properties"]


# --- I-14: GitHub trust ------------------------------------------------------------------------------------------


def test_i14_github_trust(access: Template) -> None:
    _, role = github_role(access)
    [trust] = role["AssumeRolePolicyDocument"]["Statement"]
    assert trust["Action"] == "sts:AssumeRoleWithWebIdentity"
    assert trust["Effect"] == "Allow"
    [(provider_id, provider)] = access.find_resources("AWS::IAM::OIDCProvider").items()
    assert trust["Principal"]["Federated"] == {"Ref": provider_id}
    assert trust["Condition"] == {
        "StringEquals": {
            f"{OIDC}:aud": "sts.amazonaws.com",
            f"{OIDC}:sub": "repo:mituller@203721/accessibility-checker@1490325794:environment:production",
        }
    }
    assert provider["Properties"]["Url"] == f"https://{OIDC}"
    assert provider["Properties"]["ClientIdList"] == ["sts.amazonaws.com"]


def test_i14_existing_oidc_provider_is_reused() -> None:
    app = build_app(placeholder_config(), create_oidc_provider=False)
    access = Template.from_stack(stack(app, "A11yAuditDeployAccess"))
    assert not access.find_resources("AWS::IAM::OIDCProvider")
    _, role = github_role(access)
    [trust] = role["AssumeRolePolicyDocument"]["Statement"]
    assert trust["Principal"]["Federated"] == f"arn:aws:iam::{ACCOUNT}:oidc-provider/{OIDC}"


# --- I-15: wildcard guard ----------------------------------------------------------------------------------------

# ADR-0005 "Permitted wildcards", as data: (actions, resources) of each statement allowed to contain `*`.
PERMITTED_WILDCARDS: list[tuple[set[str], list[str]]] = [
    ({"lambda:*"}, [f"arn:aws:lambda:{ARN}:function:a11y-audit*"]),
    ({"logs:*"}, [f"arn:aws:logs:{ARN}:log-group:/aws/lambda/a11y-audit*"]),
    ({"logs:DescribeLogGroups"}, ["*"]),
    ({"iam:*Role*"}, [f"arn:aws:iam::{ACCOUNT}:role/A11yAuditService*"]),
    ({"sns:*"}, [f"arn:aws:sns:{ARN}:a11y-audit*"]),
    (
        {"cloudwatch:*Alarm*", "cloudwatch:TagResource", "cloudwatch:UntagResource", "cloudwatch:ListTagsForResource"},
        [f"arn:aws:cloudwatch:{ARN}:alarm:a11y-audit*"],
    ),
    (
        {
            "apigateway:GET",
            "apigateway:POST",
            "apigateway:PUT",
            "apigateway:PATCH",
            "apigateway:DELETE",
            "apigateway:TagResource",
            "apigateway:UntagResource",
        },
        [f"arn:aws:apigateway:{REGION}::/*"],
    ),
    ({"acm:RequestCertificate", "acm:DescribeCertificate", "acm:ListCertificates"}, ["*"]),
    (
        {
            "acm:DeleteCertificate",
            "acm:AddTagsToCertificate",
            "acm:RemoveTagsFromCertificate",
            "acm:ListTagsForCertificate",
        },
        [f"arn:aws:acm:{ARN}:certificate/*"],
    ),
    ({"route53:GetChange"}, ["arn:aws:route53:::change/*"]),
    (
        {
            "budgets:ModifyBudget",
            "budgets:ViewBudget",
            "budgets:TagResource",
            "budgets:UntagResource",
            "budgets:ListTagsForResource",
        },
        [f"arn:aws:budgets::{ACCOUNT}:budget/a11y-audit*"],
    ),
    (
        {"cloudformation:DescribeStacks"},
        [
            f"arn:aws:cloudformation:{ARN}:stack/A11yAuditService/*",
            f"arn:aws:cloudformation:{ARN}:stack/A11yAuditDeployAccess/*",
        ],
    ),
]


def has_wildcard(statement: Statement) -> bool:
    texts = as_list(statement["Action"]) + [r for r in as_list(statement["Resource"]) if isinstance(r, str)]
    return any("*" in text for text in texts)


def test_i15_only_permitted_wildcards(service: Template, access: Template) -> None:
    used = 0
    for template in (service, access):
        for logical_id, statement in statements(template):
            assert statement["Effect"] == "Allow"
            assert "NotAction" not in statement and "NotResource" not in statement
            if not has_wildcard(statement):
                continue
            used += 1
            entry = (set(as_list(statement["Action"])), as_list(statement["Resource"]))
            assert entry in PERMITTED_WILDCARDS, f"{logical_id} {statement.get('Sid')}: wildcard not in ADR-0005"
    assert used == len(PERMITTED_WILDCARDS)  # every ADR-0005 entry is still needed


def test_i15_execution_policy(access: Template) -> None:
    [policy] = access.find_resources("AWS::IAM::ManagedPolicy").values()
    assert policy["Properties"]["ManagedPolicyName"] == "A11yAuditCfnExecution"
    resources = [r for s in policy["Properties"]["PolicyDocument"]["Statement"] for r in as_list(s["Resource"])]
    assert f"arn:aws:route53:::hostedzone/{ZONE_ID}" in resources  # record changes only in the given zone
    assert "arn:aws:route53:::hostedzone/*" not in resources


def test_i15_scan_limit_table_only(access: Template) -> None:
    """Feature 004 (ADR-0008): CloudFormation may manage the one scan-limit table, by exact name, and read no data."""
    [policy] = access.find_resources("AWS::IAM::ManagedPolicy").values()
    [statement] = [s for s in policy["Properties"]["PolicyDocument"]["Statement"] if s.get("Sid") == "ScanLimitTable"]
    assert as_list(statement["Resource"]) == [f"arn:aws:dynamodb:{ARN}:table/a11y-audit-scan-limit"]
    actions = set(as_list(statement["Action"]))
    assert all(a.startswith("dynamodb:") and "*" not in a for a in actions)
    assert actions.isdisjoint({"dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:Query", "dynamodb:Scan"})


def test_i15_api_gateway_service_linked_role(access: Template) -> None:
    [policy] = access.find_resources("AWS::IAM::ManagedPolicy").values()
    [statement] = [
        s
        for s in policy["Properties"]["PolicyDocument"]["Statement"]
        if "iam:CreateServiceLinkedRole" in as_list(s["Action"])
    ]
    assert as_list(statement["Resource"]) == [
        f"arn:aws:iam::{ACCOUNT}:role/aws-service-role/ops.apigateway.amazonaws.com/AWSServiceRoleForAPIGateway"
    ]
    assert statement["Condition"] == {"StringEquals": {"iam:AWSServiceName": "ops.apigateway.amazonaws.com"}}


# --- I-16: what the GitHub role may do ---------------------------------------------------------------------------


def test_i16_github_role_permissions(access: Template) -> None:
    role_id, role = github_role(access)
    assert role["MaxSessionDuration"] == 3600
    assert not role.get("ManagedPolicyArns")
    assert not role.get("Policies")
    granted: dict[str, list[str]] = {}
    for policy in access.find_resources("AWS::IAM::Policy").values():
        if {"Ref": role_id} in policy["Properties"]["Roles"]:
            for statement in policy["Properties"]["PolicyDocument"]["Statement"]:
                for action in as_list(statement["Action"]):
                    granted.setdefault(action, []).extend(as_list(statement["Resource"]))
    bootstrap = [
        f"arn:aws:iam::{ACCOUNT}:role/cdk-{BOOTSTRAP_QUALIFIER}-{name}-role-{ACCOUNT}-{REGION}"
        for name in ("deploy", "file-publishing", "image-publishing", "lookup")
    ]
    alias = f"arn:aws:lambda:{ARN}:function:a11y-audit"  # alias calls are authorized on the function
    assert granted == {
        "sts:AssumeRole": bootstrap,
        "lambda:GetAlias": [alias],
        "lambda:UpdateAlias": [alias],
        "cloudformation:DescribeStacks": [
            f"arn:aws:cloudformation:{ARN}:stack/A11yAuditService/*",
            f"arn:aws:cloudformation:{ARN}:stack/A11yAuditDeployAccess/*",
        ],
    }


def test_access_outputs(access: Template) -> None:
    assert {"DeployRoleArn", "ExecutionPolicyArn"} <= access.to_json()["Outputs"].keys()


def test_i17_access_stack_tags(access: Template) -> None:
    for logical_id, resource in access.to_json()["Resources"].items():
        if resource["Type"] in ("AWS::IAM::Role", "AWS::IAM::OIDCProvider"):
            assert {"Key": "project", "Value": "a11y-audit"} in resource["Properties"].get("Tags", []), logical_id


# --- I-18: no lookups, placeholders only where needed ------------------------------------------------------------


def occurrences(node: Any, path: str = "") -> Iterator[tuple[str, str]]:
    """(path, text) for every string in the template. Keys are reported with a `#key` suffix."""
    if isinstance(node, dict):
        for key, value in node.items():  # pyright: ignore[reportUnknownVariableType]
            yield f"{path}/{key}#key", str(key)  # pyright: ignore[reportUnknownArgumentType]
            yield from occurrences(value, f"{path}/{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
            yield from occurrences(value, f"{path}/{index}")
    elif isinstance(node, str):
        yield path, node


# Where each placeholder may appear (plan I-18). The account may also appear inside ARNs and the image URI.
HOST_PATHS = [
    r"/Properties/DomainName$",  # certificate and custom domain
    r"/Properties/DomainValidationOptions/\d+/DomainName$",
    r"/Properties/Name$",  # the A and AAAA records
    r"/Properties/Environment/Variables/A11Y_ALLOWED_HOSTS$",
    r"^/Outputs/PublicUrl/Value$",
]
ZONE_PATHS = [r"/Properties/HostedZoneId$", r"/Properties/DomainValidationOptions/\d+/HostedZoneId$"]


def allowed(needle: str, path: str, text: str, types: dict[str, str]) -> bool:
    if path.endswith("#key"):
        return False
    resource_type = types.get(path.split("/")[2], "") if path.startswith("/Resources/") else ""
    if needle == EMAIL:
        return resource_type == "AWS::SNS::Subscription" and path.endswith("/Properties/Endpoint")
    if needle in (ACCOUNT, ZONE_ID) and (text.startswith("arn:aws:") or "/SourceArn/" in path):
        return True
    if needle == ACCOUNT:
        return path.endswith("/Properties/Code/ImageUri/Fn::Sub")  # the stack environment's image repository
    rules = HOST_PATHS if needle == DOMAIN else ZONE_PATHS
    return any(re.search(rule, path) for rule in rules)


def test_i18_placeholders_only_where_needed(service: Template, access: Template) -> None:
    for template in (service, access):
        document = template.to_json()
        types = {logical_id: r["Type"] for logical_id, r in document["Resources"].items()}
        for path, text in occurrences(document):
            without_email = text.replace(EMAIL, "")
            for needle in (EMAIL, DOMAIN, ZONE_ID, ACCOUNT):
                if needle in (text if needle == EMAIL else without_email):
                    assert allowed(needle, path, text, types), f"{needle} found at {path}: {text[:80]}"
        # Logical IDs never carry an input either (EmailSubscription would embed the address).
        assert not any("examplecom" in logical_id.lower() for logical_id in types)


def test_i18_no_context_lookups(online_app: cdk.App) -> None:
    # A lookup would show up as missing context; the CDK CLI would then write cdk.context.json.
    manifest = json.loads((Path(online_app.synth().directory) / "manifest.json").read_text())
    assert not manifest.get("missing")
    infra = Path(__file__).resolve().parents[2] / "infra"
    assert not (infra / "cdk.context.json").exists()


# --- I-20: project bootstrap -------------------------------------------------------------------------------------


def test_i20_project_bootstrap_qualifier(online_app: cdk.App) -> None:
    assembly = online_app.synth()
    assert {artifact.stack_name for artifact in assembly.stacks} == {"A11yAuditService", "A11yAuditDeployAccess"}
    for artifact in assembly.stacks:
        assert artifact.assume_role_arn is not None
        assert f"cdk-{BOOTSTRAP_QUALIFIER}-deploy-role" in artifact.assume_role_arn
        assert artifact.cloud_formation_execution_role_arn is not None
        assert f"cdk-{BOOTSTRAP_QUALIFIER}-cfn-exec-role" in artifact.cloud_formation_execution_role_arn
