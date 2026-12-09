"""The comments on data-corrupting pitfalls are inside the regions the docs show, the regions hold no plumbing, the
view modules stand alone, and nothing but config/settings.py reads the environment."""

import re

from django.conf import settings
from django.test import SimpleTestCase

from demo.code_panel import regions_in
from examples.management.commands.surveyjs_check import PLUMBING, check

RAW_BODY = "Decode the raw body so that empty JSON objects stay objects"
DECODE = "read_json(request)"   # examples/integration/stored_json.py: json.loads of request.body, not request.POST

# The texts are the reference's DisplayedRegionsTest (the meta prompt's "The comments a test checks"), with this
# platform's code for the reference's part
PITFALLS = [
    ("examples/views/save_response.py", "save-response.server", [RAW_BODY, DECODE]),
    ("examples/views/load_definition_variables_data.py", "load-definition-variables-data.server",
     ["Return an empty JSON object when there are no saved answers", "else {}"]),
    ("examples/views/resume_progress.py", "resume-progress.server", [RAW_BODY, DECODE]),
    ("examples/views/store_files.py", "store-files.server", ["Use a generated storage key and keep the original filename as metadata"]),
    ("examples/views/store_files.py", "store-files.download",
     ["Use the same status for missing and inaccessible files to conceal their existence", "404", "nosniff", "sandbox"]),
    ("examples/views/relational_storage.py", "relational-storage.server", [RAW_BODY, DECODE]),
    ("examples/views/dashboard.py", "dashboard.server", ["Reuse the stored JSON text when returning answers alone"]),
    ("examples/views/creator_load_save.py", "creator-load-save.server", [RAW_BODY, DECODE]),
    ("examples/views/variable_presets.py", "variable-presets.server", [RAW_BODY, DECODE]),
    ("examples/views/validate_response.py", "validate-response.server",
     [RAW_BODY, DECODE, "An empty JSON object is the validator's success result"]),
    ("examples/views/lint_definition.py", "lint-definition.server", [RAW_BODY, DECODE]),
    ("examples/views/records_query.py", "records-query.server",
     ["Use the order ID to break ties", "Count all matching orders before taking a page"]),
    ("examples/integration/filter_tree.py", "records-query.filter",
     ["Include null values in negated comparisons", "Apply trimmed, case-insensitive text equality"]),
    ("examples/views/records_edit.py", "records-edit.server",
     ["Return the saved order so that the matrix can use its assigned ID", "Update only the fields sent by the client"]),
]


class RegionTests(SimpleTestCase):
    def test_the_pitfall_comments_are_inside_the_regions(self) -> None:
        for path, id, comments in PITFALLS:
            region = regions_in(path).get(id)
            self.assertIsNotNone(region, f"{path} has sjs:{id}")
            for comment in comments:
                self.assertIn(comment, region.code, f"sjs:{id} lost: {comment}")

    def test_the_django_pitfalls_are_in_the_regions(self) -> None:
        """This platform's own: Option A escapes with json_script, a transaction opens on the router's database, and
        the filter's negations keep the null rows (~Q alone would drop them)."""
        self.assertIn("json_script", regions_in("examples/views/load_definition_variables_data.py")["load-definition-variables-data.server"].code)
        self.assertIn("router.db_for_write(Claim)", regions_in("examples/views/relational_storage.py")["relational-storage.server"].code)
        query = regions_in("examples/integration/filter_tree.py")["records-query.filter"].code
        self.assertIn("Q(IsNull(field, True)) | ~test", query)
        self.assertIn("Lower(Trim(", query)

    def test_server_regions_show_no_plumbing(self) -> None:
        for folder in ("views", "consumers", "integration"):
            for path in sorted((settings.BASE_DIR / "examples" / folder).glob("*.py")):
                for id, found in regions_in(path.relative_to(settings.BASE_DIR).as_posix()).items():
                    for token in PLUMBING:
                        self.assertNotIn(token, found.code, f"sjs:{id} shows {token}")

    def test_view_modules_stand_alone(self) -> None:
        for path in sorted((settings.BASE_DIR / "examples" / "views").glob("*.py")):
            source = path.read_text(encoding="utf-8")
            self.assertNotRegex(source, r"(?m)^from examples\.views|^import examples\.views|^from \. ", f"{path.name} imports a view module")
            if path.name != "__init__.py":
                self.assertTrue(source.startswith('"""'), f"{path.name} starts with what it serves")

    def test_no_module_reads_the_environment_but_settings(self) -> None:
        allowed = {"config/settings.py", "config/settings_test.py", "config/asgi.py", "config/wsgi.py",
                   "examples/management/commands/serve.py", "examples/management/commands/contract.py"}
        for folder in ("config", "examples", "demo"):
            for path in sorted((settings.BASE_DIR / folder).rglob("*.py")):
                relative = path.relative_to(settings.BASE_DIR).as_posix()
                if relative not in allowed and "/tests/" not in relative:
                    self.assertNotRegex(path.read_text(encoding="utf-8"), r"os\.environ|getenv", relative)

    def test_the_check_command_passes(self) -> None:
        self.assertEqual(check(complete=True), [])

    def test_no_raw_sql_in_example_code(self) -> None:
        for path in sorted((settings.BASE_DIR / "examples" / "views").glob("*.py")):
            self.assertIsNone(re.search(r"cursor\(|\.raw\(|RawSQL|\.extra\(", path.read_text(encoding="utf-8")), path.name)
