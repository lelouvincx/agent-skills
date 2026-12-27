import copy
import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("validate-agent-secrets.py")
SPEC = importlib.util.spec_from_file_location("validate_agent_secrets", SCRIPT)
validator = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(validator)
SOURCE = Path(__file__).resolve().parents[1] / "agent-secrets"


class AgentSecretPolicyValidationTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name) / "agent-secrets"
        shutil.copytree(SOURCE, self.root)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def read_manifest(self):
        return json.loads((self.root / "bundles.json").read_text())

    def write_manifest(self, manifest):
        (self.root / "bundles.json").write_text(json.dumps(manifest, indent=2) + "\n")

    def read_identity_policy(self):
        return json.loads((self.root / "github-identities.json").read_text())

    def write_identity_policy(self, policy):
        (self.root / "github-identities.json").write_text(
            json.dumps(policy, indent=2) + "\n"
        )

    def test_checked_in_policy_is_valid(self):
        self.assertEqual([], validator.validate_tree(SOURCE))

    def test_source_command_policy_is_machine_independent_and_rejects_unsafe_names(self):
        manifest = self.read_manifest()
        for command_class in manifest["command_classes"].values():
            self.assertEqual({"executableNames"}, set(command_class))
        for invalid in ("../gh", "/usr/bin/gh", "gh --version", "$(gh)", ""):
            with self.subTest(invalid=invalid):
                manifest["command_classes"]["github-cli"] = {"executableNames": [invalid]}
                self.write_manifest(manifest)
                self.assertTrue(validator.validate_tree(self.root))

    def test_source_reference_validation_rejects_missing_and_plaintext_files(self):
        path = self.root / "bundle-references/work.env"
        path.unlink()
        self.assertTrue(any("bundle references" in error for error in validator.validate_tree(self.root)))
        path.write_text("GH_TOKEN=plaintext-test-value\n")
        errors = validator.validate_tree(self.root)
        self.assertTrue(any("bundle references" in error for error in errors))
        self.assertNotIn("plaintext-test-value", "\n".join(errors))

    def test_bot_repository_inventory_is_shared_policy(self):
        policy = self.read_identity_policy()
        self.assertEqual(
            [
                "lelouvincx-bot/smartclass",
                "lelouvincx/agent-skills",
                "lelouvincx/dotfiles",
                "lelouvincx/duty-support",
                "lelouvincx/holistics-performance-review",
                "lelouvincx/learn-sql",
                "lelouvincx/lelouvincx.github.io",
                "lelouvincx/lms-leitner-material",
                "lelouvincx/lookup-vocab",
                "lelouvincx/mac-performance",
                "lelouvincx/nvim",
                "lelouvincx/personal-finance",
                "lelouvincx/second-brain-logseq",
                "lelouvincx/self-taught-amql",
                "lelouvincx/self-taught-design",
                "lelouvincx/self-taught-lsp",
                "lelouvincx/smartclass",
                "lelouvincx/template",
                "lelouvincx/wwi-data-platform",
                "lelouvincx/zero-dollar-data-stack",
            ],
            policy["identities"]["lelouvincx-bot"]["repositoryAllowlist"],
        )

    def test_identity_policy_rejects_unknown_fields_and_duplicate_repositories(self):
        policy = self.read_identity_policy()
        identity = policy["identities"]["lelouvincx-bot"]
        identity["unexpected"] = True
        identity["repositoryAllowlist"].append("lelouvincx/agent-skills")
        self.write_identity_policy(policy)
        errors = validator.validate_tree(self.root)
        self.assertTrue(any("Additional properties" in error for error in errors))
        self.assertTrue(any("non-unique" in error for error in errors))

    def test_identity_repository_allowlist_must_be_sorted(self):
        policy = self.read_identity_policy()
        repositories = policy["identities"]["lelouvincx-bot"]["repositoryAllowlist"]
        repositories[0], repositories[1] = repositories[1], repositories[0]
        self.write_identity_policy(policy)
        self.assertTrue(
            any(
                "repositoryAllowlist must be sorted" in error
                for error in validator.validate_tree(self.root)
            )
        )

    def test_identity_repository_allowlist_rejects_non_string_without_crashing(self):
        policy = self.read_identity_policy()
        policy["identities"]["lelouvincx-bot"]["repositoryAllowlist"] = [1]
        self.write_identity_policy(policy)
        self.assertTrue(
            any(
                "is not of type 'string'" in error
                for error in validator.validate_tree(self.root)
            )
        )

    def test_missing_identity_policy_fails_closed(self):
        (self.root / "github-identities.json").unlink()
        self.assertTrue(
            any(
                "github-identities.json" in error
                for error in validator.validate_tree(self.root)
            )
        )

    def test_existing_bundle_inventory_preserves_work_variables(self):
        manifest = self.read_manifest()
        self.assertEqual(
            {
                "amp-claude-selector",
                "amp-runtime",
                "work",
                "lelouvincx-bot",
                "amp-runner-r2",
                "smartclass-cohere",
                "openrouter",
                "toanthaythanh-teacher",
                "elevenlabs",
                "slb-databricks",
                "slb-snowflake",
                "braintrust-export",
                "anfra-discourse",
                "google-analytics",
                "holistics-data-cli",
                "holistics-data-dbt",
            },
            set(manifest["bundles"]),
        )
        self.assertEqual(
            manifest["bundles"]["amp-claude-selector"],
            {
                "audience": "agent",
                "owner": "lelouvincx/agent-skills",
                "variables": ["CLIPROXY_MANAGEMENT_KEY"],
                "compatibleBundles": [],
                "allowedCommandClasses": ["amp-claude-selector"],
            },
        )
        self.assertEqual(manifest["bundles"]["braintrust-export"]["variables"], ["BRAINTRUST_API_KEY"])
        self.assertEqual(manifest["bundles"]["braintrust-export"]["compatibleBundles"], [])
        self.assertEqual(manifest["bundles"]["braintrust-export"]["allowedCommandClasses"], ["braintrust-export"])
        self.assertEqual(manifest["command_classes"]["braintrust-export"]["executableNames"], ["braintrust-export"])
        for bundle, variable in (("slb-databricks", "DATABRICKS_TOKEN"), ("slb-snowflake", "SNOWFLAKE_PAT")):
            self.assertEqual(manifest["bundles"][bundle]["variables"], [variable])
            self.assertEqual(manifest["bundles"][bundle]["compatibleBundles"], [])
            self.assertEqual(manifest["bundles"][bundle]["allowedCommandClasses"], ["slb-harness"])
        self.assertEqual(
            {
                "audience": "agent",
                "owner": "lelouvincx/smartclass",
                "variables": [
                    "TOANTHAYTHANH_TEACHER_PHONE",
                    "TOANTHAYTHANH_TEACHER_PASSWORD",
                ],
                "compatibleBundles": [],
                "allowedCommandClasses": ["smartclass-teacher-api"],
            },
            manifest["bundles"]["toanthaythanh-teacher"],
        )
        self.assertEqual(
            {
                "audience": "agent",
                "owner": "holistics/anfra-remotion",
                "variables": ["ELEVENLABS_API_KEY"],
                "compatibleBundles": [],
                "allowedCommandClasses": ["elevenlabs-tts"],
            },
            manifest["bundles"]["elevenlabs"],
        )
        self.assertEqual(
            {
                "audience": "agent",
                "owner": "lelouvincx/smartclass",
                "variables": ["COHERE_API_KEY"],
                "compatibleBundles": ["openrouter"],
                "allowedCommandClasses": ["smartclass-wrangler-dev"],
            },
            manifest["bundles"]["smartclass-cohere"],
        )
        self.assertEqual(
            {
                "audience": "agent",
                "owner": "lelouvincx/smartclass",
                "variables": ["OPENROUTER_API_KEY"],
                "compatibleBundles": ["smartclass-cohere"],
                "allowedCommandClasses": [
                    "smartclass-openrouter-poc",
                    "smartclass-wrangler-dev",
                ],
            },
            manifest["bundles"]["openrouter"],
        )
        self.assertEqual(
            [
                "GH_TOKEN",
                "GITHUB_TOKEN",
                "HOLISTICS_DEMO4_USERNAME",
                "HOLISTICS_DEMO4_PASSWORD",
                "HOLISTICS_DEMO4_OTP",
                "HOLISTICS_TESTING4_USERNAME",
                "HOLISTICS_TESTING4_PASSWORD",
                "HOLISTICS_TESTING4_API_KEY",
            ],
            manifest["bundles"]["work"]["variables"],
        )
    def test_bot_publisher_can_use_github_cli_and_logseq_publisher(self):
        manifest = self.read_manifest()
        self.assertEqual(
            {
                "audience": "publisher",
                "owner": "lelouvincx/second-brain-logseq",
                "variables": ["GH_TOKEN"],
                "compatibleBundles": [],
                "allowedCommandClasses": ["github-cli", "logseq-publisher"],
            },
            manifest["bundles"]["lelouvincx-bot"],
        )
        self.assertEqual(
            ["gh"],
            manifest["command_classes"]["github-cli"]["executableNames"],
        )

    def test_schema_is_closed(self):
        manifest = self.read_manifest()
        manifest["unexpected"] = True
        self.write_manifest(manifest)
        self.assertTrue(
            any(
                "Additional properties" in error
                for error in validator.validate_tree(self.root)
            )
        )

    def test_duplicate_json_keys_fail_closed(self):
        manifest = (self.root / "bundles.json").read_text()
        (self.root / "bundles.json").write_text(
            manifest.replace(
                '  "version": 1,',
                '  "version": 1,\n  "version": 1,',
                1,
            )
        )
        self.assertTrue(
            any(
                "duplicate JSON key: version" in error
                for error in validator.validate_tree(self.root)
            )
        )

    def test_invalid_schema_fails_closed(self):
        schema_path = self.root / "bundles.schema.json"
        schema = json.loads(schema_path.read_text())
        schema["type"] = "invalid-type"
        schema_path.write_text(json.dumps(schema, indent=2) + "\n")
        errors = validator.validate_tree(self.root)
        self.assertEqual(1, len(errors))
        self.assertIn("invalid Draft 2020-12 schema", errors[0])

    def test_unknown_compatibility_and_command_class_fail(self):
        manifest = self.read_manifest()
        manifest["bundles"]["work"]["compatibleBundles"].append("unknown")
        manifest["bundles"]["work"]["allowedCommandClasses"].append("unknown")
        self.write_manifest(manifest)
        errors = validator.validate_tree(self.root)
        self.assertTrue(any("unknown compatible bundle" in error for error in errors))
        self.assertTrue(any("unknown command class" in error for error in errors))

    def test_compatibility_must_be_symmetric_and_share_an_audience(self):
        manifest = self.read_manifest()
        manifest["bundles"]["work"]["compatibleBundles"] = ["lelouvincx-bot"]
        manifest["bundles"]["lelouvincx-bot"]["compatibleBundles"] = []
        self.write_manifest(manifest)
        errors = validator.validate_tree(self.root)
        self.assertTrue(
            any("compatibility must be symmetric" in error for error in errors)
        )
        self.assertTrue(any("must have one audience" in error for error in errors))

    def test_duplicate_or_unnormalized_executable_paths_fail(self):
        manifest = self.read_manifest()
        manifest["command_classes"]["amp"] = {"executablePaths": ["/test/bin/amp"]}
        manifest["command_classes"]["pi"] = {"executablePaths": ["/test/bin/amp"]}
        manifest["command_classes"]["claude-code"] = {
            "executablePaths": ["/test/bin/../bin/claude"]
        }
        self.write_manifest(manifest)
        errors = validator.validate_tree(self.root)
        self.assertTrue(any("more than one command class" in error for error in errors))
        self.assertTrue(any("must be normalized" in error for error in errors))

    def test_secret_references_and_process_control_variables_fail(self):
        manifest = self.read_manifest()
        manifest["command_classes"]["amp"]["executablePaths"] = [
            "/op://Agent Secrets/item/field"
        ]
        manifest["bundles"]["work"]["variables"].append("GIT_CONFIG_KEY_0")
        self.write_manifest(manifest)
        errors = validator.validate_tree(self.root)
        self.assertTrue(
            any("1Password references are forbidden" in error for error in errors)
        )
        self.assertTrue(any("process-control variable" in error for error in errors))

    def test_bundle_owner_is_required_and_rejects_secret_references(self):
        manifest = self.read_manifest()
        del manifest["bundles"]["work"]["owner"]
        manifest["bundles"]["amp-runtime"]["owner"] = "op://Agent Secrets/item/field"
        self.write_manifest(manifest)
        errors = validator.validate_tree(self.root)
        self.assertTrue(
            any("owner" in error and "required" in error for error in errors)
        )
        self.assertTrue(
            any("1Password references are forbidden" in error for error in errors)
        )

    def test_invalid_names_and_duplicate_array_members_fail_schema(self):
        manifest = self.read_manifest()
        manifest["bundles"]["Bad Name"] = copy.deepcopy(manifest["bundles"]["work"])
        manifest["bundles"]["work"]["variables"].append("GH_TOKEN")
        self.write_manifest(manifest)
        errors = validator.validate_tree(self.root)
        self.assertTrue(
            any("Bad Name" in error and "does not match" in error for error in errors)
        )
        self.assertTrue(any("non-unique" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
