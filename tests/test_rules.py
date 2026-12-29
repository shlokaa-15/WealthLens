"""Checks that the code follows the rules in CLAUDE.md and ARCHITECTURE.md.

These tests read the source files; they do not need a database.
Run: python -m unittest tests.test_rules
"""

import ast
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_FOLDERS = {"venv", ".git", "__pycache__", "reports"}

# Files this branch owns, so Reasons.txt must explain them.
BRANCH_PY_FILES = [
    "config.py", "db/__init__.py", "db/connection.py", "db/repository.py",
    "core/__init__.py", "core/storage.py", "tests/db_helpers.py",
    "tests/test_db.py", "tests/test_rules.py", "tests/test_storage.py",
]
BRANCH_OTHER_FILES = ["requirements.txt", "db/schema.sql", "db/seed.sql", ".env.example"]

# Upper-case SQL commands, so normal English such as "select a fund" is not matched.
SQL_PATTERN = re.compile(r"\b(SELECT\s.+\sFROM|INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM|CREATE\s+TABLE)\b")


def python_files(include_tests=False):
    """Return the project's .py files as paths like "db/repository.py"."""
    found = []
    for folder, subfolders, files in os.walk(PROJECT_DIR):
        subfolders[:] = [s for s in subfolders if s not in SKIP_FOLDERS]
        for name in files:
            if name.endswith(".py"):
                path = os.path.relpath(os.path.join(folder, name), PROJECT_DIR).replace("\\", "/")
                if include_tests or not path.startswith("tests/"):
                    found.append(path)
    return found


def parse(path):
    """Read a .py file and return its syntax tree."""
    with open(os.path.join(PROJECT_DIR, path), "r", encoding="utf-8") as file:
        return ast.parse(file.read())


def imported_modules(path):
    """Return the top-level names of every module a file imports, e.g. {"os", "psycopg2"}."""
    names = set()
    for node in ast.walk(parse(path)):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    return names


def read_text(path):
    """Return the text of a project file."""
    with open(os.path.join(PROJECT_DIR, path), "r", encoding="utf-8") as file:
        return file.read()


class TestDatabaseRules(unittest.TestCase):
    def test_no_orm_anywhere(self):
        for path in python_files(include_tests=True):
            with self.subTest(path=path):
                self.assertFalse(imported_modules(path) & {"sqlalchemy", "peewee", "django", "pony"})

    def test_only_db_folder_imports_psycopg2(self):
        for path in python_files():
            if not path.startswith("db/"):
                with self.subTest(path=path):
                    self.assertNotIn("psycopg2", imported_modules(path))

    def test_sql_text_only_in_db_folder(self):
        for path in python_files():
            if path.startswith("db/"):
                continue
            for node in ast.walk(parse(path)):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    with self.subTest(path=path):
                        self.assertIsNone(SQL_PATTERN.search(node.value))

    def test_execute_always_gets_fixed_sql_text(self):
        # A plain string is a Constant. An f-string, "+", "%" or .format() is not,
        # so this catches any SQL built from pieces. Values must go in as %s.
        for path in python_files():
            if not path.startswith("db/"):
                continue
            for node in ast.walk(parse(path)):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                        and node.func.attr == "execute"):
                    with self.subTest(path=path, line=node.lineno):
                        first = node.args[0]
                        self.assertIsInstance(first, ast.Constant)
                        self.assertIsInstance(first.value, str)

    def test_simulator_has_no_flask_or_database_imports(self):
        for path in python_files():
            if path.startswith("simulator/"):
                with self.subTest(path=path):
                    self.assertFalse(imported_modules(path) & {"flask", "psycopg2", "db", "config"})


class TestReasonsFile(unittest.TestCase):
    def setUp(self):
        text = read_text("Reasons.txt")
        # Split into {"db/repository.py": "lines under that heading", ...}
        self.sections = dict(re.findall(r"^## (\S+)\n(.*?)(?=^## |\Z)", text, re.S | re.M))

    def test_every_branch_file_has_a_heading(self):
        for path in BRANCH_PY_FILES + BRANCH_OTHER_FILES:
            with self.subTest(path=path):
                self.assertIn(path, self.sections)

    def test_every_function_and_class_is_explained(self):
        for path in BRANCH_PY_FILES:
            body = self.sections.get(path, "")
            for node in ast.walk(parse(path)):
                if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                    with self.subTest(path=path, name=node.name):
                        # Lines look like "- name: ..." or "- ClassName.name: ...".
                        line = re.compile(r"^- (\w+\.)?" + re.escape(node.name) + r"\b", re.M)
                        self.assertRegex(body, line)


class TestSecrets(unittest.TestCase):
    def test_gitignore_hides_env_and_reports(self):
        lines = read_text(".gitignore").splitlines()
        self.assertIn(".env", lines)
        self.assertIn("reports/", lines)

    def test_no_env_or_reports_are_tracked_by_git(self):
        if shutil.which("git") is None:
            self.skipTest("git is not installed")
        tracked = subprocess.run(["git", "ls-files"], cwd=PROJECT_DIR, capture_output=True,
                                 text=True, check=True).stdout.splitlines()
        self.assertNotIn(".env", tracked)
        self.assertFalse([path for path in tracked if path.startswith("reports/")])

    def test_env_example_has_only_placeholders(self):
        settings = {}
        for line in read_text(".env.example").splitlines():
            if line.strip() and not line.startswith("#"):
                key, value = line.split("=", 1)
                settings[key] = value
        self.assertEqual(set(settings), {"DATABASE_URL", "SECRET_KEY", "ENABLE_NAV"})
        self.assertIn("change_me", settings["DATABASE_URL"])
        self.assertIn("change_me", settings["SECRET_KEY"])
        self.assertEqual(settings["ENABLE_NAV"], "false")


class TestConfig(unittest.TestCase):
    """config.py reads its settings when imported, so each test runs it in a fresh Python."""

    def run_config(self, env_file_text=None, real_env=None):
        """Import a copy of config.py in a temp folder (with an optional .env) and return the result."""
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        shutil.copy(os.path.join(PROJECT_DIR, "config.py"), folder)
        if env_file_text is not None:
            with open(os.path.join(folder, ".env"), "w", encoding="utf-8") as file:
                file.write(env_file_text)
        env = {k: v for k, v in os.environ.items()
               if k not in ("DATABASE_URL", "SECRET_KEY", "ENABLE_NAV")}
        env.update(real_env or {})
        code = "import config; print(config.DATABASE_URL, config.SECRET_KEY, config.ENABLE_NAV)"
        return subprocess.run([sys.executable, "-c", code], cwd=folder, env=env,
                              capture_output=True, text=True)

    def test_reads_all_three_settings_from_env_file(self):
        result = self.run_config("DATABASE_URL=postgresql://u@h/db\nSECRET_KEY=abc\nENABLE_NAV=true\n")
        self.assertEqual(result.stdout.split(), ["postgresql://u@h/db", "abc", "True"])

    def test_enable_nav_is_off_by_default(self):
        result = self.run_config("DATABASE_URL=x\nSECRET_KEY=y\n")
        self.assertEqual(result.stdout.split()[2], "False")

    def test_missing_setting_stops_with_clear_message(self):
        result = self.run_config("SECRET_KEY=y\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DATABASE_URL is missing", result.stderr)

    def test_real_environment_wins_over_env_file(self):
        # The test database setup relies on this, so tests never touch the real database.
        result = self.run_config("DATABASE_URL=from_file\nSECRET_KEY=y\n",
                                 real_env={"DATABASE_URL": "from_environment"})
        self.assertEqual(result.stdout.split()[0], "from_environment")


if __name__ == "__main__":
    unittest.main()
