"""Tests for core/storage.py. Run: python -m unittest tests.test_storage"""

import ast
import os
import shutil
import tempfile
import unittest

from core import storage
from tests.test_rules import imported_modules, parse, python_files


class StorageTestCase(unittest.TestCase):
    """Points storage at a fresh temp folder, so tests never touch the real reports/."""

    def setUp(self):
        self.old_dir = storage.REPORTS_DIR
        self.temp_dir = tempfile.mkdtemp()
        storage.REPORTS_DIR = self.temp_dir

    def tearDown(self):
        storage.REPORTS_DIR = self.old_dir
        shutil.rmtree(self.temp_dir)

    def read_file(self, username, filename):
        """Return the text of one saved file."""
        path = os.path.join(self.temp_dir, username, filename)
        with open(path, "r", encoding="utf-8") as file:
            return file.read()


class TestSaveReport(StorageTestCase):
    def test_writes_text_and_returns_filename(self):
        filename = storage.save_report("alice", "Plan", "Corpus: 100\n")
        self.assertTrue(filename.endswith("_Plan.txt"))
        self.assertEqual(self.read_file("alice", filename), "Corpus: 100\n")

    def test_filename_is_made_safe(self):
        filename = storage.save_report("alice", "../My Plan! ₹10k", "x")
        self.assertTrue(filename.endswith("_My_Plan_10k.txt"))
        self.assertNotIn("/", filename)
        self.assertNotIn("..", filename)

    def test_blank_title_gets_default_name(self):
        filename = storage.save_report("alice", "!!!", "x")
        self.assertTrue(filename.endswith("_report.txt"))

    def test_two_reports_do_not_overwrite(self):
        first = storage.save_report("alice", "Plan", "one")
        second = storage.save_report("alice", "Plan", "two")
        self.assertNotEqual(first, second)
        self.assertEqual(self.read_file("alice", first), "one")
        self.assertEqual(self.read_file("alice", second), "two")

    def test_rupee_symbol_is_kept(self):
        filename = storage.save_report("alice", "Plan", "Goal: ₹50,00,000")
        self.assertEqual(self.read_file("alice", filename), "Goal: ₹50,00,000")

    def test_users_have_separate_folders(self):
        storage.save_report("alice", "Plan", "a")
        storage.save_report("bob_2", "Plan", "b")
        self.assertEqual(len(os.listdir(os.path.join(self.temp_dir, "alice"))), 1)
        self.assertEqual(len(os.listdir(os.path.join(self.temp_dir, "bob_2"))), 1)


class TestAuditLog(StorageTestCase):
    def test_missing_log_is_empty_and_creates_nothing(self):
        self.assertEqual(storage.read_log("alice"), [])
        self.assertFalse(os.path.exists(os.path.join(self.temp_dir, "alice")))

    def test_lines_come_back_oldest_first(self):
        storage.append_log("alice", "saved Plan A")
        storage.append_log("alice", "exported Plan A")
        lines = storage.read_log("alice")
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].endswith(" | saved Plan A"))
        self.assertTrue(lines[1].endswith(" | exported Plan A"))

    def test_newlines_in_message_stay_on_one_line(self):
        storage.append_log("alice", "line one\nline two\r\nline three")
        lines = storage.read_log("alice")
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].endswith(" | line one line two  line three"))

    def test_empty_log_file_gives_empty_list(self):
        os.makedirs(os.path.join(self.temp_dir, "alice"))
        open(os.path.join(self.temp_dir, "alice", storage.LOG_NAME), "w").close()
        self.assertEqual(storage.read_log("alice"), [])

    def test_append_keeps_lines_already_in_the_file(self):
        # "a" mode adds to the end; "w" mode would have wiped the old line.
        self.write_log("alice", "old line\n")
        storage.append_log("alice", "new line")
        lines = storage.read_log("alice")
        self.assertEqual(lines[0], "old line")
        self.assertTrue(lines[1].endswith(" | new line"))

    def test_last_line_without_newline_is_read(self):
        self.write_log("alice", "first\nsecond")
        self.assertEqual(storage.read_log("alice"), ["first", "second"])

    def write_log(self, username, text):
        """Write a log file by hand, so a test can start from known contents."""
        os.makedirs(os.path.join(self.temp_dir, username), exist_ok=True)
        with open(os.path.join(self.temp_dir, username, storage.LOG_NAME), "w", encoding="utf-8") as file:
            file.write(text)


class TestTxtFilesAreExportsOnly(unittest.TestCase):
    """.txt files are exports and logs; the app never rebuilds its state from them."""

    def test_storage_does_not_use_the_database(self):
        self.assertFalse(imported_modules("core/storage.py") & {"db", "psycopg2", "config"})

    def test_only_storage_opens_files(self):
        for path in python_files():
            if path == "core/storage.py":
                continue
            for node in ast.walk(parse(path)):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    with self.subTest(path=path, line=node.lineno):
                        self.assertNotEqual(node.func.id, "open")


class TestUsernames(StorageTestCase):
    def test_unsafe_usernames_are_rejected(self):
        for bad in ["../evil", "al", "a b", "alice\n", "x" * 31, "", None]:
            with self.subTest(username=bad):
                with self.assertRaises(ValueError):
                    storage.save_report(bad, "Plan", "x")
                with self.assertRaises(ValueError):
                    storage.append_log(bad, "x")
                with self.assertRaises(ValueError):
                    storage.read_log(bad)
        # Nothing was written outside the users' own folders.
        self.assertEqual(os.listdir(self.temp_dir), [])

    def test_edge_usernames_are_accepted(self):
        for good in ["abc", "A_1", "x" * 30]:
            with self.subTest(username=good):
                storage.append_log(good, "ok")
                self.assertEqual(len(storage.read_log(good)), 1)


if __name__ == "__main__":
    unittest.main()
