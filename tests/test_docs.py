"""Check the code blocks and command line help that the documentation shows."""

import ast
import os
import pathlib
import re
import subprocess
import sys
import textwrap

import pytest
import yaml

root = pathlib.Path(__file__).parent.parent
cli_help = pathlib.Path(__file__).parent / "cli-help"
generate_expected = os.getenv("PYTEST_GENERATE_EXPECTED", "").lower() == "true"

FENCE = re.compile(
    r"^( *)```(python|yaml)[^\n]*\n(.*?)^\1```$", re.MULTILINE | re.DOTALL
)

blocks = [
    pytest.param(
        language,
        textwrap.dedent(code),
        id=f"{page.name}:{text[:start].count('\n') + 1}",
    )
    for page in (root / "README.md", *sorted((root / "docs").glob("*.md")))
    for text in (page.read_text(),)
    for match in FENCE.finditer(text)
    for start, language, code in ((match.start(), match[2], match[3]),)
    if "--8<--" not in code
]


@pytest.mark.parametrize("language,code", blocks)
def test_code_block(language, code):
    if language == "python":
        ast.parse(code)
        return
    for document in yaml.safe_load_all(code):
        check_embedded_python(document)


def check_embedded_python(node):
    if isinstance(node, list):
        for value in node:
            check_embedded_python(value)
    elif isinstance(node, dict):
        for key, value in node.items():
            if isinstance(value, str) and "\n" in value:
                if key == "composite" or key.endswith(".py"):
                    ast.parse(value)
            else:
                check_embedded_python(value)


def test_embedded_line_ranges():
    """A page that embeds lines of a rendered file shows exactly one document."""
    index = (root / "docs" / "index.md").read_text()
    ranges = re.findall(r'--8<-- "([^":]+):(\d+):(\d+)"', index)
    assert ranges
    for path, start, end in ranges:
        lines = ["---", *(root / path).read_text().splitlines(), "---"]
        start, end = int(start), int(end)
        assert lines[start - 1] == lines[end + 1] == "---"
        assert "---" not in lines[start : end + 1]


@pytest.mark.parametrize("command", ["grpc", "render"])
def test_cli_help(command):
    output = subprocess.run(
        [sys.executable, "-m", "crossplane.pythonic.main", command, "--help"],
        env={**os.environ, "COLUMNS": "80", "NO_COLOR": "1"},
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    expected = cli_help / f"{command}.txt"
    if generate_expected:
        expected.parent.mkdir(exist_ok=True)
        expected.write_text(output)
    else:
        assert output == expected.read_text()
