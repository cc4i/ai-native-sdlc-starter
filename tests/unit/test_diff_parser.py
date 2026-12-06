import unittest

from ai_sdlc.models.review import Finding, Severity
from ai_sdlc.tools.diff_parser import DiffParser

SAMPLE_DIFF = """diff --git a/src/example.py b/src/example.py
index abc1234..def5678 100644
--- a/src/example.py
+++ b/src/example.py
@@ -10,3 +10,4 @@ def calculate():
     x = 1
-    y = 2
+    y = 3
+    z = 4
     return x + y
@@ -30,2 +31,3 @@ def other():
     a = 10
+    b = 20
     return a
"""


class TestDiffParser(unittest.TestCase):
    def setUp(self):
        self.parser = DiffParser(SAMPLE_DIFF)

    def test_parse_diff_hunks(self):
        self.assertIn("src/example.py", self.parser.file_hunks)
        valid_lines = self.parser.file_hunks["src/example.py"]
        # Hunk 1 starts at 10:
        # line 10: "    x = 1" (context ' ')
        # line 11: "    y = 3" (added '+')
        # line 12: "    z = 4" (added '+')
        # line 13: "    return x + y" (context ' ')
        self.assertIn(10, valid_lines)
        self.assertIn(11, valid_lines)
        self.assertIn(12, valid_lines)
        self.assertIn(13, valid_lines)

        # Lines outside hunk should not be in valid_lines
        self.assertNotIn(5, valid_lines)
        self.assertNotIn(20, valid_lines)

    def test_is_line_in_diff(self):
        self.assertTrue(self.parser.is_line_in_diff("src/example.py", 11))
        self.assertTrue(self.parser.is_line_in_diff("src/example.py", 32))
        self.assertFalse(self.parser.is_line_in_diff("src/example.py", 99))
        self.assertFalse(self.parser.is_line_in_diff("src/nonexistent.py", 11))

    def test_partition_findings(self):
        f1 = Finding(
            severity=Severity.BLOCKER,
            title="Syntax Error",
            message="Error on line 11",
            file_path="src/example.py",
            line_number=11,
            rule_id="RULE-1",
        )
        f2 = Finding(
            severity=Severity.IMPORTANT,
            title="Warning",
            message="Error on line 5 (outside hunk)",
            file_path="src/example.py",
            line_number=5,
            rule_id="RULE-2",
        )
        f3 = Finding(
            severity=Severity.NIT,
            title="Nitpick",
            message="General file issue",
            file_path="src/example.py",
            line_number=0,
            rule_id="RULE-3",
        )

        inline, summary = self.parser.partition_findings([f1, f2, f3])
        self.assertEqual(len(inline), 1)
        self.assertEqual(inline[0].rule_id, "RULE-1")

        self.assertEqual(len(summary), 2)
        self.assertEqual({f.rule_id for f in summary}, {"RULE-2", "RULE-3"})

    def test_partition_findings_handles_none_and_zero_line_numbers(self):
        f_none = Finding(
            severity=Severity.IMPORTANT,
            title="File-level issue",
            message="No line",
            file_path="src/example.py",
            line_number=None,
            rule_id="RULE-NONE",
        )
        f_zero = Finding(
            severity=Severity.NIT,
            title="Zero line",
            message="Line zero",
            file_path="src/example.py",
            line_number=0,
            rule_id="RULE-ZERO",
        )
        f_inline = Finding(
            severity=Severity.BLOCKER,
            title="Anchored issue",
            message="Line 11",
            file_path="src/example.py",
            line_number=11,
            rule_id="RULE-INLINE",
        )

        inline, summary = self.parser.partition_findings([f_none, f_zero, f_inline])
        self.assertEqual([f.rule_id for f in inline], ["RULE-INLINE"])
        self.assertEqual({f.rule_id for f in summary}, {"RULE-NONE", "RULE-ZERO"})

    def test_deleted_file_resets_current_file_without_corrupting_previous(self):
        diff_text = """diff --git a/src/keep.py b/src/keep.py
index 1111111..2222222 100644
--- a/src/keep.py
+++ b/src/keep.py
@@ -10,3 +10,4 @@ def keep():
     a = 1
-    b = 2
+    b = 3
+    c = 4
     return a + b
diff --git a/src/deleted.py b/src/deleted.py
deleted file mode 100644
index 3333333..0000000
--- a/src/deleted.py
+++ /dev/null
@@ -1,3 +0,0 @@
-old_1 = 1
 old_context = 2
-old_3 = 3
diff --git a/src/after.py b/src/after.py
index 4444444..5555555 100644
--- a/src/after.py
+++ b/src/after.py
@@ -1,1 +1,2 @@
 x = 1
+y = 2
"""
        parser = DiffParser(diff_text)
        self.assertNotIn("src/deleted.py", parser.file_hunks)
        self.assertEqual(parser.file_hunks["src/keep.py"], {10, 11, 12, 13})
        self.assertEqual(parser.file_hunks["src/after.py"], {1, 2})

    def test_mid_hunk_triple_plus_lines_are_parsed_as_added_lines(self):
        diff_text = """diff --git a/src/sample.py b/src/sample.py
index 1111111..2222222 100644
--- a/src/sample.py
+++ b/src/sample.py
@@ -1,1 +1,4 @@
 header = True
++++ b/fake_file.py
++++ /dev/null
+footer = True
"""
        parser = DiffParser(diff_text)
        self.assertNotIn("fake_file.py", parser.file_hunks)
        self.assertEqual(parser.file_hunks["src/sample.py"], {1, 2, 3, 4})

    def test_git_quoted_path_and_timestamp_stripping(self):
        diff_text = (
            'diff --git "a/src/my file.py" "b/src/my file.py"\n'
            "index 1111111..2222222 100644\n"
            '--- "a/src/my file.py"\n'
            '+++ "b/src/my file.py"\t2026-12-04 00:00:00 +0000\n'
            "@@ -1,1 +1,2 @@\n"
            " x = 1\n"
            "+y = 2\n"
        )
        parser = DiffParser(diff_text)
        self.assertIn("src/my file.py", parser.file_hunks)
        self.assertTrue(parser.is_line_in_diff("src/my file.py", 2))
        self.assertEqual(parser.resolve_diff_path("src/my file.py"), "src/my file.py")

    def test_dotfile_preservation_and_segment_safe_matching(self):
        diff_text = """diff --git a/.github/workflows/ci.yml b/.github/workflows/ci.yml
index 1111111..2222222 100644
--- a/.github/workflows/ci.yml
+++ b/.github/workflows/ci.yml
@@ -4,2 +4,3 @@ jobs:
   test:
+    runs-on: ubuntu-latest
     steps: []
diff --git a/src/keep.py b/src/keep.py
index 1111111..2222222 100644
--- a/src/keep.py
+++ b/src/keep.py
@@ -10,2 +10,3 @@ def keep():
     a = 1
+    b = 2
     return a
diff --git a/src/my_api.py b/src/my_api.py
index 1111111..2222222 100644
--- a/src/my_api.py
+++ b/src/my_api.py
@@ -10,2 +10,3 @@ def api():
     a = 1
+    b = 2
     return a
"""
        parser = DiffParser(diff_text)
        self.assertTrue(parser.is_line_in_diff(".github/workflows/ci.yml", 5))
        self.assertTrue(parser.is_line_in_diff("./.github/workflows/ci.yml", 5))
        self.assertEqual(
            parser.resolve_diff_path(".github/workflows/ci.yml"),
            ".github/workflows/ci.yml",
        )
        self.assertTrue(parser.is_line_in_diff("/workspace/repo/src/keep.py", 11))
        self.assertEqual(parser.resolve_diff_path("/workspace/repo/src/keep.py"), "src/keep.py")
        self.assertFalse(parser.is_line_in_diff("api.py", 11))
        self.assertFalse(parser.is_line_in_diff("", 11))
        self.assertIsNone(parser.resolve_diff_path(""))

    def test_ambiguous_suffix_returns_none_and_false(self):
        diff_text = """diff --git a/a/utils.py b/a/utils.py
index 1111111..2222222 100644
--- a/a/utils.py
+++ b/a/utils.py
@@ -1,1 +1,2 @@
 x = 1
+y = 2
diff --git a/b/utils.py b/b/utils.py
index 1111111..2222222 100644
--- a/b/utils.py
+++ b/b/utils.py
@@ -1,1 +1,2 @@
 a = 1
+b = 2
"""
        parser = DiffParser(diff_text)
        self.assertIsNone(parser.resolve_diff_path("utils.py"))
        self.assertFalse(parser.is_line_in_diff("utils.py", 2))
        self.assertEqual(parser.resolve_diff_path("a/utils.py"), "a/utils.py")
        self.assertTrue(parser.is_line_in_diff("b/utils.py", 2))

    def test_added_lines_excludes_context_lines_unlike_file_hunks(self):
        self.assertEqual(
            self.parser.file_hunks["src/example.py"],
            {10, 11, 12, 13, 31, 32, 33},
        )
        self.assertEqual(self.parser.added_lines["src/example.py"], {11, 12, 32})
        self.assertEqual(self.parser.get_added_lines("src/example.py"), {11, 12, 32})
        self.assertEqual(self.parser.get_added_lines("./src/example.py"), {11, 12, 32})
        self.assertIsNone(self.parser.get_added_lines("src/nonexistent.py"))

    def test_deleted_only_hunk_excluded_from_changed_files(self):
        diff_text = """diff --git a/src/trim.py b/src/trim.py
index 1111111..2222222 100644
--- a/src/trim.py
+++ b/src/trim.py
@@ -1,3 +1,2 @@
 keep_before = True
-dead_code = True
 keep_after = True
"""
        parser = DiffParser(diff_text)
        self.assertEqual(parser.file_hunks["src/trim.py"], {1, 2})
        self.assertEqual(parser.added_lines["src/trim.py"], set())
        self.assertEqual(parser.get_added_lines("src/trim.py"), set())
        self.assertEqual(parser.changed_files(), [])

    def test_deleted_and_binary_files_tracked_and_excluded_from_changed_files(self):
        diff_text = """diff --git a/src/added.py b/src/added.py
index 1111111..2222222 100644
--- a/src/added.py
+++ b/src/added.py
@@ -1,1 +1,2 @@
 a = 1
+b = 2
diff --git a/src/deleted.py b/src/deleted.py
deleted file mode 100644
index 3333333..0000000
--- a/src/deleted.py
+++ /dev/null
@@ -1,2 +0,0 @@
-x = 1
-y = 2
diff --git a/assets/logo.png b/assets/logo.png
new file mode 100644
index 0000000..4444444
Binary files /dev/null and b/assets/logo.png differ
diff --git a/assets/icon.bin b/assets/icon.bin
index 5555555..6666666 100644
GIT binary patch
literal 4
LcmZQzU|<0R002M$

diff --git a/src/context_only.py b/src/context_only.py
index 7777777..8888888 100644
--- a/src/context_only.py
+++ b/src/context_only.py
@@ -1,2 +1,1 @@
-old = 1
 kept = 2
diff --git a/.github/workflows/deploy.yml b/.github/workflows/deploy.yml
index 9999999..aaaaaaa 100644
--- a/.github/workflows/deploy.yml
+++ b/.github/workflows/deploy.yml
@@ -1,1 +1,2 @@
 name: deploy
+on: push
"""
        parser = DiffParser(diff_text)
        self.assertEqual(parser.deleted_files, {"src/deleted.py"})
        self.assertEqual(parser.binary_files, {"assets/logo.png", "assets/icon.bin"})
        self.assertEqual(
            parser.changed_files(),
            ["src/added.py", ".github/workflows/deploy.yml"],
        )
        self.assertIsNone(parser.get_added_lines("src/deleted.py"))
        self.assertIsNone(parser.get_added_lines("assets/logo.png"))
        self.assertIsNone(parser.get_added_lines("assets/icon.bin"))

    def test_parse_resets_state_across_calls(self):
        diff_with_binary = """diff --git a/assets/img.png b/assets/img.png
Binary files a/assets/img.png and b/assets/img.png differ
diff --git a/old.py b/old.py
deleted file mode 100644
--- a/old.py
+++ /dev/null
@@ -1,1 +0,0 @@
-gone = 1
"""
        self.parser.parse(diff_with_binary)
        self.assertEqual(self.parser.binary_files, {"assets/img.png"})
        self.assertEqual(self.parser.deleted_files, {"old.py"})
        self.assertEqual(self.parser.added_lines, {})
        self.assertEqual(self.parser.changed_files(), [])


if __name__ == "__main__":
    unittest.main()
