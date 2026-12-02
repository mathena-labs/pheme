"""Dependency file parsing. No registry calls."""

from pathlib import Path

from pheme.parse import discover, parse_paths


def test_requirements_skips_comments_urls_and_follows_includes(tmp_path: Path):
    nested = tmp_path / "nested.txt"
    nested.write_text("numpy>=1.0\n", encoding="utf-8")
    path = tmp_path / "requirements.txt"
    path.write_text(
        "\n".join(
            [
                "# comment",
                "LangChain>=0.3",
                "requests[security]==2.31.0 ; python_version >= '3.11'",
                "-e .",
                "pip @ https://github.com/pypa/pip/archive/refs/heads/main.zip",
                "--index-url https://pypi.org/simple",
                f"-r {nested.name}",
                "-c constraints.txt",
            ]
        ),
        encoding="utf-8",
    )
    declared, notes = parse_paths([path], default_ecosystem="pypi", include_dev=True)
    names = [item.name for item in declared]
    assert names == ["LangChain", "requests", "numpy"]
    assert all(item.ecosystem == "pypi" for item in declared)
    assert declared[0].line == 2
    assert any("URL requirement" in note.message for note in notes)
    assert any("constraints" in note.message for note in notes)
    assert any("editable" in note.message for note in notes)


def test_pyproject_and_package_json(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text(
        "\n".join(
            [
                "[project]",
                'name = "demo"',
                'dependencies = ["openai>=1"]',
                "[project.optional-dependencies]",
                'dev = ["pytest"]',
                "[tool.poetry.dependencies]",
                'python = "^3.11"',
                'langchain = "^0.1"',
                'local = {path = "./local"}',
                "[tool.poetry.dev-dependencies]",
                'ruff = "^0.6"',
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "package.json").write_text(
        """
        {
          "dependencies": {"openai": "^4.0.0", "local": "file:../local"},
          "devDependencies": {"typescript": "^5.0.0"}
        }
        """,
        encoding="utf-8",
    )
    declared, _notes = parse_paths([tmp_path], default_ecosystem="both", include_dev=True)
    found = {(item.ecosystem, item.name) for item in declared}
    assert ("pypi", "openai") in found
    assert ("pypi", "pytest") in found
    assert ("pypi", "langchain") in found
    assert ("pypi", "ruff") in found
    assert ("pypi", "python") not in found
    assert ("pypi", "local") not in found
    assert ("npm", "openai") in found
    assert ("npm", "typescript") in found
    assert ("npm", "local") not in found

    prod, _notes = parse_paths([tmp_path / "package.json"], default_ecosystem="npm", include_dev=False)
    assert [item.name for item in prod] == ["openai"]


def test_package_lock_beats_package_json_and_reads_scoped_names(tmp_path: Path):
    (tmp_path / "package.json").write_text('{"dependencies": {"ignored": "1.0.0"}}', encoding="utf-8")
    (tmp_path / "package-lock.json").write_text(
        """
        {
          "packages": {
            "": {},
            "node_modules/openai": {},
            "node_modules/@langchain/core": {},
            "node_modules/openai/node_modules/left-pad": {}
          }
        }
        """,
        encoding="utf-8",
    )
    files, notes = discover(tmp_path)
    assert [path.name for path in files] == ["package-lock.json"]
    assert any("package-lock.json" in note.message for note in notes)
    declared, _notes = parse_paths([tmp_path], default_ecosystem="npm", include_dev=True)
    assert {item.name for item in declared} == {"openai", "@langchain/core", "left-pad"}


def test_names_file_prefixes(tmp_path: Path):
    path = tmp_path / "names.txt"
    path.write_text("# comment\npypi:langchain\nnpm:@langchain/core\nboth:openai\nnot a name\n", encoding="utf-8")
    declared, notes = parse_paths([path], default_ecosystem="pypi", include_dev=True)
    found = {(item.ecosystem, item.name) for item in declared}
    assert ("pypi", "langchain") in found
    assert ("npm", "@langchain/core") in found
    assert ("pypi", "openai") in found
    assert ("npm", "openai") in found
    assert any("skipped" in note.message for note in notes)


def test_directory_does_not_pick_up_a_watch_list(tmp_path: Path):
    (tmp_path / "names.txt").write_text("pypi:langchain\n", encoding="utf-8")
    files, _found = discover(tmp_path)
    assert files == []
    declared, notes = parse_paths([tmp_path], default_ecosystem="pypi", include_dev=True)
    assert declared == []
    assert notes[0].message.startswith("no dependency files")
