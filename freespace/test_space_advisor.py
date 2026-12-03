import contextlib
import io
import json
import os
import tempfile
import unittest

import space_advisor


class AdvisorTests(unittest.TestCase):
    def test_human_size(self):
        self.assertEqual(space_advisor.human_size(0), "0 B")
        self.assertEqual(space_advisor.human_size(1024), "1.0 KiB")
        self.assertEqual(space_advisor.human_size(1024**3), "1.0 GiB")

    def test_scan_ranks_largest_without_changing_files(self):
        with tempfile.TemporaryDirectory() as root:
            small = os.path.join(root, "small")
            large = os.path.join(root, "large")
            os.mkdir(small)
            os.mkdir(large)
            small_file = os.path.join(small, "a.bin")
            large_file = os.path.join(large, "b.bin")
            with open(small_file, "wb") as handle:
                handle.write(b"a" * 4096)
            with open(large_file, "wb") as handle:
                handle.write(b"b" * 16384)

            result = space_advisor.scan_tree(root, 20, True, set())

            self.assertEqual(result.directories[0].path, large)
            self.assertEqual(result.files[0].path, large_file)
            self.assertTrue(os.path.exists(small_file))
            self.assertTrue(os.path.exists(large_file))

    def test_json_marks_report_as_read_only(self):
        with tempfile.TemporaryDirectory() as root:
            cache = os.path.join(root, ".cache")
            os.mkdir(cache)
            with open(os.path.join(cache, "item"), "wb") as handle:
                handle.write(b"x" * 4096)
            result = space_advisor.scan_tree(root, 20, True, set())
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                space_advisor.print_json(root, result, 10)
            report = json.loads(output.getvalue())
            self.assertFalse(report["files_changed"])
            self.assertEqual(
                report["cleanup_opportunities"][0]["label"],
                "User application caches",
            )

    def test_shell_quotes_suggested_paths(self):
        target = "/tmp/a space's cache"
        command = space_advisor.expand_command("du -sh {path}", target)
        self.assertEqual(command, "du -sh '/tmp/a space'\"'\"'s cache'")


if __name__ == "__main__":
    unittest.main()
