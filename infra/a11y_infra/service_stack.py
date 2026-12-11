"""The service stack: function, API, custom domain, alerts and budget (plan.md; research R3-R5, R8)."""

# jsii interfaces are Protocols that pyright cannot match against concrete classes, so arguments typed as
# an interface (IRole, IFunction, ...) carry a targeted `pyright: ignore[reportArgumentType]`.

from pathlib import Path
from typing import Any

from aws_cdk import CfnOutput, Duration, RemovalPolicy, Stack
from aws_cdk import aws_apigatewayv2 as apigw
from aws_cdk import aws_apigatewayv2_integrations as integrations
from aws_cdk import aws_budgets as budgets
from aws_cdk import aws_certificatemanager as acm
from aws_cdk import aws_cloudwatch as cloudwatch
from aws_cdk import aws_cloudwatch_actions as cw_actions
from aws_cdk import aws_dynamodb as dynamodb
from aws_cdk import aws_ecr_assets as ecr_assets
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from aws_cdk import aws_route53 as route53
from aws_cdk import aws_route53_targets as targets
from aws_cdk import aws_sns as sns
from constructs import Construct

from a11y_infra.config import DeployConfig
from a11y_infra.limits import ServiceLimits

SERVICE_STACK_NAME = "A11yAuditService"
FUNCTION_NAME = "a11y-audit"
ALIAS_NAME = "live"
ALERT_TOPIC_NAME = "a11y-audit-alerts"
# Feature 004 (ADR-0008): one item holding the start times of recent scans, for the shared limit.
SCAN_LIMIT_TABLE_NAME = "a11y-audit-scan-limit"
SCAN_LIMIT_TABLE_ENV = "A11Y_SCAN_LIMIT_TABLE"
PROJECT_COST_FILTER = "user:project$a11y-audit"  # cost allocation tag key:value (research R8)
REPO_ROOT = Path(__file__).resolve().parents[2]

_RETENTION = {30: logs.RetentionDays.ONE_MONTH}


class ServiceStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        config: DeployConfig,
        limits: ServiceLimits,
        **kwargs: Any,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)
        self.config = config
        self.limits = limits

        self.log_group = logs.LogGroup(
            self,
            "FunctionLogs",
            log_group_name=f"/aws/lambda/{FUNCTION_NAME}",
            retention=_RETENTION[limits.log_retention_days],
            removal_policy=RemovalPolicy.DESTROY,
        )
        self.scan_limit_table = self._scan_limit_table()
        self.function, self.alias = self._function()
        self.api, self.stage = self._api()
        self.domain = self._domain()
        self.topic = self._alert_topic()
        self._budget()
        self._traffic_alarm()
        self._error_alarm()
        self._certificate_alarm()

        CfnOutput(self, "PublicUrl", value=config.public_url)
        CfnOutput(self, "FunctionName", value=self.function.function_name)

    def _scan_limit_table(self) -> dynamodb.Table:
        # Feature 004 (ADR-0008, research R6): on-demand, with an expiry attribute so the one item cleans itself up.
        # It holds only recent start times, so nothing is lost if it is deleted with the stack.
        return dynamodb.Table(
            self,
            "ScanLimit",
            table_name=SCAN_LIMIT_TABLE_NAME,
            partition_key=dynamodb.Attribute(name="pk", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            time_to_live_attribute="expires",
            removal_policy=RemovalPolicy.DESTROY,
        )

    def _function(self) -> tuple[lambda_.DockerImageFunction, lambda_.Alias]:
        # Only what the function needs: write its own log group and read and write the scan-limit item
        # (Principle VI, tests I-19 and I-24). No managed policies.
        role = iam.Role(
            self,
            "FunctionRole",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),  # pyright: ignore[reportArgumentType]
            description="a11y-audit function: write its own logs and the scan limit",
        )
        role.add_to_policy(
            iam.PolicyStatement(
                actions=["logs:CreateLogStream", "logs:PutLogEvents"],
                resources=[self.log_group.log_group_arn],
            )
        )
        role.add_to_policy(
            iam.PolicyStatement(
                actions=["dynamodb:GetItem", "dynamodb:PutItem"],
                resources=[self.scan_limit_table.table_arn],
            )
        )
        function = lambda_.DockerImageFunction(
            self,
            "Function",
            function_name=FUNCTION_NAME,
            description="a11y-audit MCP server (WCAG lookup and page scans), Streamable HTTP behind API Gateway",
            code=lambda_.DockerImageCode.from_image_asset(
                str(REPO_ROOT),
                platform=ecr_assets.Platform.LINUX_ARM64,
                exclude=["infra/cdk.out", "infra/node_modules", ".git", ".venv", "node_modules"],
            ),
            architecture=lambda_.Architecture.ARM_64,
            memory_size=self.limits.memory_mb,
            # Equal to the burst limit, so Lambda never refuses what API Gateway lets through (ADR-0002, FR-004).
            reserved_concurrent_executions=self.limits.reserved_concurrency,
            timeout=Duration.seconds(self.limits.lambda_timeout_s),
            role=role,  # pyright: ignore[reportArgumentType]
            log_group=self.log_group,
            environment={
                "A11Y_ALLOWED_HOSTS": self.config.public_host,
                SCAN_LIMIT_TABLE_ENV: self.scan_limit_table.table_name,
                # A new commit changes the configuration, so every deployment publishes a new version (research R5).
                "A11Y_VERSION": self.config.version,
            },
            current_version_options=lambda_.VersionOptions(
                description=self.config.version,
                removal_policy=RemovalPolicy.RETAIN,
            ),
        )
        alias = lambda_.Alias(self, "Live", alias_name=ALIAS_NAME, version=function.current_version)  # pyright: ignore[reportArgumentType]
        return function, alias

    def _api(self) -> tuple[apigw.HttpApi, apigw.HttpStage]:
        api = apigw.HttpApi(
            self,
            "Api",
            api_name=FUNCTION_NAME,
            description="Public MCP endpoint for a11y-audit",
            create_default_stage=False,
            disable_execute_api_endpoint=True,
        )
        integration = integrations.HttpLambdaIntegration(
            "Lambda",
            self.alias,  # pyright: ignore[reportArgumentType]
            timeout=Duration.seconds(self.limits.integration_timeout_s),
        )
        api.add_routes(path="/mcp", methods=[apigw.HttpMethod.ANY], integration=integration)
        # Feature 004: the scanner page, served by the same function version (ADR-0006). GET only; every other path
        # and method still gets API Gateway's 404.
        api.add_routes(path="/", methods=[apigw.HttpMethod.GET], integration=integration)
        # Tells crawlers to stay out: it's a demo, and crawled `/?url=` links would use up the shared scan limits.
        api.add_routes(path="/robots.txt", methods=[apigw.HttpMethod.GET], integration=integration)
        stage = apigw.HttpStage(
            self,
            "Stage",
            http_api=api,
            stage_name="$default",
            auto_deploy=True,
            # Shared by all callers (ADR-0002, FR-003); 0/0 refuses every request when offline (FR-011, R11).
            throttle=apigw.ThrottleSettings(rate_limit=self.limits.rate_per_second, burst_limit=self.limits.burst),
        )
        return api, stage

    def _domain(self) -> apigw.DomainName:
        zone = route53.HostedZone.from_hosted_zone_attributes(
            self,
            "Zone",
            hosted_zone_id=self.config.hosted_zone_id,
            zone_name=self.config.domain_name,
        )
        certificate = acm.Certificate(
            self,
            "Certificate",
            domain_name=self.config.public_host,
            validation=acm.CertificateValidation.from_dns(zone),
        )
        domain = apigw.DomainName(
            self,
            "Domain",
            domain_name=self.config.public_host,
            certificate=certificate,
            endpoint_type=apigw.EndpointType.REGIONAL,
            security_policy=apigw.SecurityPolicy.TLS_1_2,
        )
        apigw.ApiMapping(self, "Mapping", api=self.api, domain_name=domain, stage=self.stage)
        target = route53.RecordTarget.from_alias(
            targets.ApiGatewayv2DomainProperties(domain.regional_domain_name, domain.regional_hosted_zone_id)  # pyright: ignore[reportArgumentType]
        )
        route53.ARecord(self, "AddressV4", zone=zone, record_name=self.config.subdomain, target=target)
        route53.AaaaRecord(self, "AddressV6", zone=zone, record_name=self.config.subdomain, target=target)
        self.certificate = certificate
        return domain

    def _alert_topic(self) -> sns.Topic:
        # No KMS key: the alerts carry no secrets, and a customer key would cost $1 a month (research R8).
        topic = sns.Topic(self, "Alerts", topic_name=ALERT_TOPIC_NAME, display_name="a11y-audit alerts")
        # A fixed construct ID: EmailSubscription would put the address into the logical ID (CR-007).
        sns.Subscription(
            self,
            "AlertEmail",
            topic=topic,  # pyright: ignore[reportArgumentType]
            protocol=sns.SubscriptionProtocol.EMAIL,
            endpoint=self.config.alert_email,
        )
        topic.add_to_resource_policy(
            iam.PolicyStatement(
                actions=["sns:Publish"],
                principals=[  # pyright: ignore[reportArgumentType]
                    iam.ServicePrincipal("budgets.amazonaws.com"),
                    iam.ServicePrincipal("cloudwatch.amazonaws.com"),
                ],
                resources=[topic.topic_arn],
            )
        )
        return topic

    def _budget(self) -> None:
        limits = self.limits

        def notify(kind: str, percent: float) -> budgets.CfnBudget.NotificationWithSubscribersProperty:
            return budgets.CfnBudget.NotificationWithSubscribersProperty(
                notification=budgets.CfnBudget.NotificationProperty(
                    notification_type=kind,
                    comparison_operator="GREATER_THAN",
                    threshold=percent,
                    threshold_type="PERCENTAGE",
                ),
                subscribers=[
                    budgets.CfnBudget.SubscriberProperty(subscription_type="SNS", address=self.topic.topic_arn)
                ],
            )

        early = round(100 * limits.budget_early_actual_usd / limits.budget_usd)
        budget = budgets.CfnBudget(
            self,
            "Budget",
            budget=budgets.CfnBudget.BudgetDataProperty(
                budget_name="a11y-audit-monthly",
                budget_type="COST",
                time_unit="MONTHLY",
                budget_limit=budgets.CfnBudget.SpendProperty(amount=limits.budget_usd, unit="USD"),
                cost_filters={"TagKeyValue": [PROJECT_COST_FILTER]},
            ),
            notifications_with_subscribers=[notify("ACTUAL", early), notify("FORECASTED", 100), notify("ACTUAL", 100)],
        )
        budget.node.add_dependency(self.topic)

    def _traffic_alarm(self) -> None:
        # Unusual traffic, so a flood is noticed long before the budget alert (FR-014, research R8).
        metric = self.stage.metric_count(statistic="Sum", period=Duration.hours(1))
        alarm = cloudwatch.Alarm(
            self,
            "TrafficAlarm",
            alarm_name="a11y-audit-traffic",
            alarm_description=(
                f"More than {self.limits.traffic_alarm_requests_per_hour} requests to the MCP endpoint in an hour"
            ),
            metric=metric,
            threshold=self.limits.traffic_alarm_requests_per_hour,
            evaluation_periods=1,
            comparison_operator=cloudwatch.ComparisonOperator.GREATER_THAN_THRESHOLD,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
        )
        alarm.add_alarm_action(cw_actions.SnsAction(self.topic))  # pyright: ignore[reportArgumentType]

    def _error_alarm(self) -> None:
        # Server errors only: API 5xx (timeouts, crashes) plus tool failures. Refused (429) and invalid requests are
        # the caller's side and never count (FR-014, SC-009, research R8).
        period = Duration.seconds(self.limits.error_alarm_period_s)
        api_errors = self.stage.metric_server_error(statistic="Sum", period=period)
        tool_errors = cloudwatch.Metric(namespace="A11yAudit", metric_name="Errors", statistic="Sum", period=period)
        expression = cloudwatch.MathExpression(
            expression="FILL(api, 0) + FILL(tool, 0)",
            using_metrics={"api": api_errors, "tool": tool_errors},
            label="Server errors",
            period=period,
        )
        alarm = cloudwatch.Alarm(
            self,
            "ServerErrorAlarm",
            alarm_name="a11y-audit-server-errors",
            alarm_description="The MCP server answered with a server error or a tool call failed",
            metric=expression,
            threshold=self.limits.error_alarm_threshold,
            evaluation_periods=1,
            comparison_operator=cloudwatch.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
        )
        alarm.add_alarm_action(cw_actions.SnsAction(self.topic))  # pyright: ignore[reportArgumentType]

    def _certificate_alarm(self) -> None:
        # ACM renews DNS-validated certificates itself; this fires only if renewal is stuck (FR-014).
        alarm = cloudwatch.Alarm(
            self,
            "CertificateAlarm",
            alarm_name="a11y-audit-certificate-expiry",
            alarm_description="The certificate for the public address expires in under "
            f"{self.limits.cert_expiry_alarm_days} days",
            metric=self.certificate.metric_days_to_expiry(period=Duration.days(1)),
            threshold=self.limits.cert_expiry_alarm_days,
            evaluation_periods=1,
            comparison_operator=cloudwatch.ComparisonOperator.LESS_THAN_THRESHOLD,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
        )
        alarm.add_alarm_action(cw_actions.SnsAction(self.topic))  # pyright: ignore[reportArgumentType]
