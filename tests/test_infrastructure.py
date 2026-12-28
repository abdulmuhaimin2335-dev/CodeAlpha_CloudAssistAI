"""Check public CloudFormation invariants locally without creating resources."""
import json
from pathlib import Path
from unittest import TestCase

TEMPLATE = json.loads((Path(__file__).resolve().parents[1] / "infra/foldwell.json").read_bytes())
RESOURCES = TEMPLATE["Resources"]


def props(name):
    return RESOURCES[name]["Properties"]


class Infrastructure(TestCase):
    def test_private_by_default(self):
        self.assertEqual(TEMPLATE["Parameters"]["Mode"]["Default"], "Prepared")
        self.assertEqual(TEMPLATE["Conditions"]["IsLive"], {"Fn::Equals": [{"Ref": "Mode"}, "Live"]})
        for key in ("Stage", "Snapshot"):
            self.assertEqual(RESOURCES[key]["Condition"], "IsLive")
        site = props("Website")["DistributionConfig"]
        self.assertEqual(site["Enabled"], {"Fn::If": ["IsLive", True, False]})
        self.assertEqual(site["Origins"][0]["OriginPath"], "/site")
        self.assertEqual(props("Access")["OriginAccessControlConfig"]["SigningBehavior"], "always")
        allow, deny = props("SiteRead")["PolicyDocument"]["Statement"]
        self.assertEqual(allow["Principal"], {"Service": "cloudfront.amazonaws.com"})
        self.assertEqual(allow["Resource"]["Fn::Sub"], "arn:aws:s3:::${SiteBucket}/site/*")
        self.assertIn("/${Website}", allow["Condition"]["StringEquals"]["AWS:SourceArn"]["Fn::Sub"])
        self.assertEqual(deny["Condition"]["Bool"]["aws:SecureTransport"], "false")

    def test_runtime_and_storage(self):
        fn = props("Support")
        self.assertEqual((fn["Runtime"], fn["MemorySize"], fn["Timeout"]), ("python3.14", 256, 10))
        self.assertEqual(fn["Code"], {"S3Bucket": {"Ref": "SiteBucket"}, "S3Key": {"Ref": "CodeKey"}})
        self.assertEqual(props("Release")["CodeSha256"], {"Ref": "CodeDigest"})
        self.assertEqual(props("Integration")["IntegrationUri"], {"Ref": "Release"})
        self.assertEqual(props("Integration")["TimeoutInMillis"], 15000)
        self.assertEqual(props("Integration")["PayloadFormatVersion"], "2.0")
        self.assertEqual(props("Logs")["RetentionInDays"], 3)
        self.assertTrue(props("Receipts")["DeletionProtectionEnabled"])
        self.assertEqual(props("Receipts")["TimeToLiveSpecification"],
                         {"AttributeName":"expiresAt", "Enabled":True})
        table, logs = props("Execution")["Policies"][0]["PolicyDocument"]["Statement"]
        self.assertEqual(set(table["Action"]), {"dynamodb:PutItem", "dynamodb:UpdateItem"})
        self.assertEqual(table["Resource"], {"Fn::GetAtt": ["Receipts", "Arn"]})
        self.assertEqual(set(logs["Action"]), {"logs:CreateLogStream", "logs:PutLogEvents"})
        self.assertEqual(logs["Resource"], {"Fn::GetAtt": ["Logs", "Arn"]})

    def test_routes_and_grants(self):
        routes = {r["Properties"]["RouteKey"] for r in RESOURCES.values()
                  if r["Type"] == "AWS::ApiGatewayV2::Route"}
        self.assertEqual(routes, {"GET /health", "POST /chat", "POST /feedback"})
        self.assertEqual(sum(r["Type"] == "AWS::Lambda::Permission" for r in RESOURCES.values()), 3)
        for key in routes:
            verb, path = key.split()
            grant = props(path[1:].title()+"Grant")
            self.assertEqual(grant["Principal"], "apigateway.amazonaws.com")
            self.assertEqual(grant["FunctionName"], {"Ref":"Release"})
            self.assertEqual(grant["SourceArn"]["Fn::Sub"],
                             "arn:aws:execute-api:ap-southeast-2:${AWS::AccountId}:${Api}/$default/"+verb+path)
        cors = props("Api")["CorsConfiguration"]["Fn::If"][1]
        self.assertFalse(cors["AllowCredentials"])
        self.assertEqual(cors["AllowOrigins"], [{"Fn::Sub":"https://${SiteHost}"}])
        stage = props("Stage")
        self.assertFalse(stage["AutoDeploy"])
        self.assertEqual(stage["DefaultRouteSettings"]["ThrottlingRateLimit"], 1)
        self.assertEqual(stage["RouteSettings"]["POST /chat"]["ThrottlingRateLimit"], 2)
