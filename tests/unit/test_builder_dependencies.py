import subprocess
from contextlib import contextmanager
from pathlib import Path

import pytest
from packaging.requirements import Requirement

from tester_agent import pipeline
from tester_agent.execution import diffparse
from tester_agent.guardrails import dependencies
from tester_agent.guardrails.dependencies import (
    DependencyChanges,
    DependencyExtractionError,
    extract_builder_dependencies,
)
from tester_agent.guardrails.dependency_policy import evaluate_package_approval
from tester_agent.tools.git import READ_ONLY
from tests.conftest import git


@pytest.fixture
def dependency_workspace(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.name", "Tester")
    git(tmp_path, "config", "user.email", "tester@example.invalid")
    git(tmp_path, "config", "core.autocrlf", "false")
    (tmp_path / "app.py").write_text("import existing\n", encoding="utf-8")
    (tmp_path / "requirements.txt").write_text("existing_package==1\nold-only\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text('[project]\ndependencies = ["existing-core"]\n', encoding="utf-8")
    git(tmp_path, "add", "--all")
    git(tmp_path, "commit", "-qm", "trusted base")
    return tmp_path, git(tmp_path, "rev-parse", "HEAD")


def test_extracts_new_names_from_uncommitted_patch_without_installing(dependency_workspace, monkeypatch):
    repo, base = dependency_workspace
    files = {
        "app.py": "import existing as known, sys\nfrom ext.api import (\n    item,\n)\nfrom . import sibling\n",
        "new.py": "import new_module\n",
        "requirements.txt": "Existing-Package==2\nDemo_Addon[extra]>=1  # example\n",
        "requirements-dev.txt": "Example-Dev ; python_version >= '3.11'\n",
        "pyproject.toml": ('[project]\ndependencies = ["existing-core", "new-core>=1"]\n'
                           '[project.optional-dependencies]\ndev = ["new-dev"]\n'
                           '[build-system]\nrequires = ["build-tool"]\n'),
    }
    for name, text in files.items():
        (repo / name).write_text(text, encoding="utf-8")
    before_status = git(repo, "status", "--porcelain")
    before_index = (repo / ".git" / "index").read_bytes()
    before_files = {name: (repo / name).read_bytes() for name in files}
    assert before_status.startswith("M app.py\n")  # git fixture strips leading whitespace
    assert "?? new.py" in before_status

    original_run = subprocess.run

    def read_only_git(argv, *args, **kwargs):
        assert Path(argv[0]).stem == "git"
        assert set(argv[1:]) & (READ_ONLY | {"config"})
        if "config" in argv:
            assert "--get-regexp" in argv
        assert not any(name in argv for name in ("pip", "install", "demo-addon", "new-core"))
        return original_run(argv, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(subprocess, "run", read_only_git)
        found = extract_builder_dependencies(repo, base)

    assert found.imports == {"sys", "ext.api", ".", "new_module"}
    assert found.declarations == {"demo-addon", "example-dev", "new-core", "new-dev", "build-tool"}
    assert (repo / ".git" / "index").read_bytes() == before_index
    assert {name: (repo / name).read_bytes() for name in files} == before_files
    assert git(repo, "rev-parse", "HEAD") == base
    assert git(repo, "status", "--porcelain") == before_status


def test_rejects_unverified_base(dependency_workspace):
    repo, _ = dependency_workspace
    with pytest.raises(DependencyExtractionError, match="trusted base"):
        extract_builder_dependencies(repo, "0" * 40)


def test_requirements_include_is_reported_without_following_it(dependency_workspace):
    repo, base = dependency_workspace
    (repo / "requirements.txt").write_text("-r other.txt\n", encoding="utf-8")
    with pytest.raises(DependencyExtractionError, match="Unsupported requirement"):
        extract_builder_dependencies(repo, base)


def test_deleting_string_delimiters_can_activate_an_import(dependency_workspace):
    repo, _ = dependency_workspace
    app = repo / "app.py"
    app.write_text('"""\nimport dormant\n"""\n', encoding="utf-8")
    git(repo, "commit", "-qam", "base with a quoted import")
    base = git(repo, "rev-parse", "HEAD")
    app.write_text("import dormant\n", encoding="utf-8")

    assert extract_builder_dependencies(repo, base).imports == {"dormant"}


@pytest.mark.parametrize("name, content", [
    ("pyproject.toml", '[tool.poetry.dependencies]\nexample = "1"\n'),
    ("pyproject.toml", '[tool.custom]\ndependencies = ["example"]\n'),
    ("pyproject.toml", '[tool.setuptools.dynamic.dependencies]\nfile = ["requirements.txt"]\n'),
    ("pyproject.toml", '[project]\ndynamic = ["dependencies"]\n'),
    ("pyproject.toml", '[project]\ndependencies = ["broken requirement"]\n'),
    ("pyproject.toml", '[dependency-groups]\ndev = [{include-group = "missing"}]\n'),
    ("pyproject.toml", '[dependency-groups]\na = [{include-group = "b"}]\nb = [{include-group = "a"}]\n'),
    ("pyproject.toml", '[project]\ndependencies = [\n'),
    ("requirements.txt", "example unrelated-text\n"),
    ("app.py", "import (\n"),
])
def test_incomplete_evidence_raises(dependency_workspace, name, content):
    repo, base = dependency_workspace
    (repo / name).write_text(content, encoding="utf-8")
    with pytest.raises(DependencyExtractionError):
        extract_builder_dependencies(repo, base)


def test_unchanged_dynamic_manifest_can_depend_on_changed_other_inputs(dependency_workspace):
    repo, _ = dependency_workspace
    (repo / "pyproject.toml").write_text('[project]\ndynamic = ["dependencies"]\n', encoding="utf-8")
    git(repo, "commit", "-qam", "base uses dynamic dependencies")
    base = git(repo, "rev-parse", "HEAD")
    (repo / "package-data.in").write_text("possible dependency source\n", encoding="utf-8")

    with pytest.raises(DependencyExtractionError, match="Dynamic project dependencies"):
        extract_builder_dependencies(repo, base)


@pytest.mark.parametrize("loader", ["__import__", "exec"])
def test_unchanged_dynamic_loader_is_evidence_even_when_only_data_changes(dependency_workspace, loader):
    repo, _ = dependency_workspace
    (repo / "loader.py").write_text(
        f"from pathlib import Path\n{loader}(Path('setting.txt').read_text())\n",
        encoding="utf-8",
    )
    setting = repo / "setting.txt"
    setting.write_text("math" if loader == "__import__" else "import math", encoding="utf-8")
    git(repo, "add", "loader.py", "setting.txt")
    git(repo, "commit", "-qm", "trusted loader")
    base = git(repo, "rev-parse", "HEAD")
    setting.write_text("statistics" if loader == "__import__" else "import statistics", encoding="utf-8")

    found = extract_builder_dependencies(repo, base)

    assert set(found.changes) == {"setting.txt"}
    assert found.dynamic_imports


def test_unchanged_loader_does_not_block_unrelated_data_changes(dependency_workspace):
    repo, _ = dependency_workspace
    (repo / "loader.py").write_text(
        "from pathlib import Path\nmodule = __import__(Path('setting.txt').read_text())\n", encoding="utf-8",
    )
    (repo / "setting.txt").write_text("math", encoding="utf-8")
    git(repo, "add", "loader.py", "setting.txt")
    git(repo, "commit", "-qm", "trusted loader")
    base = git(repo, "rev-parse", "HEAD")
    (repo / "notes.txt").write_text("unrelated data", encoding="utf-8")

    assert not extract_builder_dependencies(repo, base).dynamic_imports


@pytest.mark.parametrize("change", ["edit source", "rename input"])
def test_unchanged_loader_detects_changes_to_a_directly_referenced_input(dependency_workspace, change):
    repo, _ = dependency_workspace
    (repo / "loader.py").write_text(
        "from pathlib import Path\nexec(Path('plugin_settings.py').read_text())\n", encoding="utf-8",
    )
    settings = repo / "plugin_settings.py"
    settings.write_text("NAME = 'math'\n", encoding="utf-8")
    git(repo, "add", "loader.py", "plugin_settings.py")
    git(repo, "commit", "-qm", "trusted Python input")
    base = git(repo, "rev-parse", "HEAD")
    if change == "edit source":
        settings.write_text("NAME = 'statistics'\n", encoding="utf-8")
    else:
        git(repo, "mv", "plugin_settings.py", "archived_settings.py")
        assert "R100" in git(repo, "diff", "HEAD", "--name-status")

    assert extract_builder_dependencies(repo, base).dynamic_imports


@pytest.mark.parametrize(("name", "before", "after"), [
    ("pytest.ini", "[pytest]\naddopts = -p trusted_plugin -q\n", "[pytest]\naddopts = -p trusted_plugin -ra\n"),
    ("pytest.toml", "", '[pytest]\naddopts = ["-q"]\n'),
    ("setup.cfg", "", "[metadata]\nname = fixture\n[tool:pytest]\naddopts = -q\n"),
    ("pyproject.toml", '[tool.custom]\nmode = "opaque"\n[tool.pytest.ini_options]\naddopts = "-q"\n',
     '[tool.custom]\nmode = "opaque"\n[tool.pytest.ini_options]\naddopts = "-ra"\n'),
])
def test_ordinary_config_changes_do_not_affect_dependency_evidence(dependency_workspace, name, before, after):
    repo, base = dependency_workspace
    path = repo / name
    if before:
        path.write_text(before, encoding="utf-8")
        git(repo, "add", name)
        git(repo, "commit", "-qm", "trusted configuration")
        base = git(repo, "rev-parse", "HEAD")
    path.write_text(after, encoding="utf-8")

    found = extract_builder_dependencies(repo, base)

    assert not found.imports and not found.declarations and not found.dynamic_imports


@pytest.mark.parametrize(("name", "content"), [
    ("pytest.toml", '[pytest]\naddopts = ["-p", "candidate_plugin"]\n'),
    ("pytest.ini", "[pytest]\npythonpath = alternate_imports\n"),
    ("setup.cfg", "[options]\ninstall_requires = candidate-package\n"),
])
def test_new_import_affecting_settings_are_incomplete(dependency_workspace, name, content):
    repo, base = dependency_workspace
    (repo / name).write_text(content, encoding="utf-8")
    with pytest.raises(dependencies.UnsupportedExecutionConfiguration):
        extract_builder_dependencies(repo, base)


@pytest.mark.parametrize(("approved", "paths", "status", "detail"), [
    (frozenset(), {}, "findings", "Unapproved Builder dependencies: sample_external."),
    (frozenset(), {"sample_external/fragment.py": "digest"}, "not_run",
     "A workspace path does not establish a local import target."),
    (None, {}, "not_run", "A valid trusted approval list is required for external dependencies."),
    (frozenset({"unrelated"}), {}, "not_run", "An external import needs a trusted distribution-to-import mapping."),
])
def test_scoped_import_policy(approved, paths, status, detail):
    evidence = DependencyChanges(
        imports=frozenset({"sample_external.children.feature"}), declarations=frozenset(),
        input_digests=paths, changes={},
    )

    decision = evaluate_package_approval(evidence, approved)

    assert (decision.status, decision.detail) == (status, detail)


def test_requirement_moved_to_runtime_scope_remains_ambiguous(dependency_workspace):
    repo, _ = dependency_workspace
    manifest = repo / "pyproject.toml"
    manifest.write_text('[project.optional-dependencies]\ndev = ["sample==1"]\n', encoding="utf-8")
    git(repo, "commit", "-qam", "base with optional dependency")
    base = git(repo, "rev-parse", "HEAD")
    manifest.write_text('[project]\ndependencies = ["sample==1"]\n', encoding="utf-8")
    evidence = extract_builder_dependencies(repo, base)
    assert not evidence.declarations
    assert evidence.ambiguous_declarations == {"sample"}


def test_requirement_comparison_does_not_depend_on_packaging_object_equality(dependency_workspace, monkeypatch):
    repo, _ = dependency_workspace
    # packaging 21.x compares Requirement instances by identity.
    monkeypatch.setattr(Requirement, "__eq__", object.__eq__)
    monkeypatch.setattr(Requirement, "__hash__", object.__hash__)
    manifest = repo / "requirements.txt"
    manifest.write_text("Keep_Pkg[foo]>=1; python_version >= '3.11'\nchange-me>=1\n", encoding="utf-8")
    git(repo, "commit", "-qam", "trusted requirements")
    base = git(repo, "rev-parse", "HEAD")
    manifest.write_text("# comment\nkeep-pkg[foo]>=1; python_version >= '3.11'\nchange-me>=2\n", encoding="utf-8")

    found = extract_builder_dependencies(repo, base)

    assert found.declarations == frozenset()
    assert found.ambiguous_declarations == {"change-me"}


@pytest.mark.parametrize(("before", "after"), [
    ("sample[one]", "sample[two]"),
    ("sample @ https://example.invalid/one.whl", "sample @ https://example.invalid/two.whl"),
    ("sample; python_version >= '3.11'", "sample; python_version >= '3.12'"),
])
def test_changed_requirement_attributes_remain_ambiguous(dependency_workspace, before, after):
    repo, _ = dependency_workspace
    manifest = repo / "requirements.txt"
    manifest.write_text(before + "\n", encoding="utf-8")
    git(repo, "commit", "-qam", "trusted requirements")
    base = git(repo, "rev-parse", "HEAD")
    manifest.write_text(after + "\n", encoding="utf-8")

    assert extract_builder_dependencies(repo, base).ambiguous_declarations == {"sample"}


def test_standard_group_includes_and_version_metadata_are_supported(dependency_workspace):
    repo, base = dependency_workspace
    (repo / "pyproject.toml").write_text(
        '[project]\ndependencies = ["existing-core"]\ndynamic = ["version"]\n'
        '[tool.setuptools.dynamic]\nversion = {attr = "app.VERSION"}\n'
        '[dependency-groups]\nBase_Tools = ["Example-Tool"]\ndev = [{include-group = "base-tools"}]\n',
        encoding="utf-8",
    )
    assert extract_builder_dependencies(repo, base).declarations == {"example-tool"}


@pytest.mark.parametrize("assume_unchanged", [True, False])
def test_omitted_tracked_change_is_incomplete(dependency_workspace, monkeypatch, assume_unchanged):
    repo, base = dependency_workspace
    if assume_unchanged:
        git(repo, "update-index", "--assume-unchanged", "app.py")
    else:
        monkeypatch.setattr(dependencies, "workspace_changes", lambda *_: {})
    changed = b"import unreported_dependency\n"
    (repo / "app.py").write_bytes(changed)
    assert bool(git(repo, "diff", base, "--", "app.py")) is not assume_unchanged
    assert git(repo, "show", f"{base}:app.py") == "import existing"
    index = (repo / ".git" / "index").read_bytes()
    with pytest.raises(DependencyExtractionError, match="omitted"):
        extract_builder_dependencies(repo, base)
    assert (repo / ".git" / "index").read_bytes() == index
    assert (repo / "app.py").read_bytes() == changed


def test_git_checkout_line_endings_are_equivalent_for_omitted_input(dependency_workspace):
    repo, base = dependency_workspace
    git(repo, "config", "core.autocrlf", "true")
    (repo / "app.py").write_bytes(b"import existing\r\n")
    assert git(repo, "diff", base, "--", "app.py") == ""
    assert not extract_builder_dependencies(repo, base).imports


def test_rename_roles_and_deletions_in_staged_patch(dependency_workspace):
    repo, _ = dependency_workspace
    (repo / "notes.txt").write_text("import newly_active\n", encoding="utf-8")
    (repo / "edited.py").write_text("import existing\n" + "# context\n" * 30, encoding="utf-8")
    (repo / "deleted.py").write_text("import removed\n", encoding="utf-8")
    git(repo, "add", "--all")
    git(repo, "commit", "-qm", "base files for renames")
    base = git(repo, "rev-parse", "HEAD")
    git(repo, "mv", "app.py", "renamed.py")
    git(repo, "mv", "edited.py", "renamed_edited.py")
    git(repo, "mv", "notes.txt", "new_role.py")
    with (repo / "renamed_edited.py").open("a", encoding="utf-8") as stream:
        stream.write("import added\n")
    (repo / "deleted.py").unlink()
    (repo / "requirements.txt").unlink()
    git(repo, "add", "--all")
    assert git(repo, "diff", "--cached", "--name-status").count("R100") == 2
    before = (repo / ".git" / "index").read_bytes()

    found = extract_builder_dependencies(repo, base)

    assert found.imports == {"added", "newly_active"}
    assert not found.declarations
    assert (repo / ".git" / "index").read_bytes() == before


def test_symlink_is_incomplete(dependency_workspace):
    repo, base = dependency_workspace
    try:
        (repo / "link.py").symlink_to(repo / "app.py")
    except OSError:
        pytest.skip("symlink creation unavailable")
    with pytest.raises(DependencyExtractionError):
        extract_builder_dependencies(repo, base)
    assert "link.py" not in pipeline._source_files(repo)


@pytest.mark.parametrize("error", [diffparse.DiffError("bad diff"), OSError("git unavailable"),
                                    subprocess.TimeoutExpired("git", 1)])
def test_git_and_diff_errors_become_incomplete(dependency_workspace, monkeypatch, error):
    def broken_diff(*args):
        raise error

    monkeypatch.setattr(dependencies, "workspace_changes", broken_diff)
    with pytest.raises(DependencyExtractionError):
        extract_builder_dependencies(*dependency_workspace)


@pytest.mark.parametrize("tracked", [True, False])
def test_large_source_is_incomplete_without_unbounded_read(dependency_workspace, monkeypatch, tracked):
    repo, base = dependency_workspace
    monkeypatch.setattr(diffparse, "_MAX_UNTRACKED_BYTES", 32)
    monkeypatch.setattr(dependencies, "MAX_DEPENDENCY_FILE_BYTES", 32)
    path = repo / ("app.py" if tracked else "untracked.py")
    path.write_text("#" * 100, encoding="utf-8")

    def unbounded_read(*args):
        pytest.fail("Untracked source was read without a size bound")

    monkeypatch.setattr(Path, "read_bytes", unbounded_read)
    with pytest.raises(DependencyExtractionError):
        extract_builder_dependencies(repo, base)


def test_ignored_dependency_input_is_incomplete(dependency_workspace):
    repo, base = dependency_workspace
    (repo / ".gitignore").write_text("ignored.py\n", encoding="utf-8")
    (repo / "ignored.py").write_text("import excluded\n", encoding="utf-8")
    with pytest.raises(DependencyExtractionError):
        extract_builder_dependencies(repo, base)


def test_diff_reader_marks_large_untracked_input_without_read_bytes(dependency_workspace, monkeypatch):
    repo, _ = dependency_workspace
    monkeypatch.setattr(diffparse, "_MAX_UNTRACKED_BYTES", 32)
    (repo / "large.py").write_text("#" * 100, encoding="utf-8")

    def unbounded_read(*args):
        pytest.fail("Diff read the whole untracked file")

    monkeypatch.setattr(Path, "read_bytes", unbounded_read)
    assert diffparse._untracked(repo, "large.py").binary


def test_ignored_input_stops_pipeline_before_generation(make_env, monkeypatch):
    env = make_env(commit_builder_change=False)
    (env.repo / ".gitignore").write_text("ignored.py\n", encoding="utf-8")
    (env.repo / "ignored.py").write_text("import excluded\n", encoding="utf-8")

    def unexpected(*args, **kwargs):
        pytest.fail("Incomplete dependency evidence reached generation or execution")

    for name in ("build_prompt", "generate_tests", "_run_in_sandbox"):
        monkeypatch.setattr(pipeline, name, unexpected)
    result = pipeline.TesterAgent(env.cfg).run(env.task)
    assert (result.status, result.errors[0].code) == ("needs_clarification", "inconclusive")
    assert result.metrics.iterations == result.outputs.tests_run == 0
    assert "dependency evidence is incomplete" in result.outputs.summary
    assert "ignored.py" not in result.model_dump_json()


def test_input_added_after_inspection_stops_before_sandbox_execution(make_env, monkeypatch):
    env = make_env(commit_builder_change=False)
    env.cfg.sandbox.allow_unisolated = True
    evidence = extract_builder_dependencies(env.repo, env.cfg.repository.base_commit)
    extra = env.repo / "late.py"
    extra.write_text("import unseen\n", encoding="utf-8")

    def unexpected(*args, **kwargs):
        pytest.fail("Unverified sandbox content reached pytest")

    monkeypatch.setattr(pipeline, "run_tests", unexpected)
    with pytest.raises(DependencyExtractionError, match="changed after inspection"):
        pipeline._run_in_sandbox(env.repo, [], ["tests/"], env.cfg,
                                 dependency_inputs=evidence.input_digests)
    assert extra.read_text(encoding="utf-8") == "import unseen\n"


def test_input_changed_during_source_collection_stops_before_generation(make_env, monkeypatch):
    env = make_env(commit_builder_change=False)
    read_sources = pipeline._source_files

    def changed_sources(repo):
        (repo / "late.py").write_text("import unseen\n", encoding="utf-8")
        return read_sources(repo)

    def unexpected(*args, **kwargs):
        pytest.fail("Changed workspace reached generation")

    monkeypatch.setattr(pipeline, "_source_files", changed_sources)
    monkeypatch.setattr(pipeline, "generate_tests", unexpected)
    result = pipeline.TesterAgent(env.cfg).run(env.task)
    assert (result.status, result.errors[0].code) == ("needs_clarification", "inconclusive")
    assert result.metrics.iterations == result.outputs.tests_run == 0


@pytest.mark.parametrize("unreadable", [False, True])
def test_unsafe_input_is_not_read_unbounded_for_secret_precedence(make_env, monkeypatch, unreadable):
    env = make_env(commit_builder_change=False)
    candidate = env.repo / "a_large.py"
    candidate.write_bytes(b"#" * (dependencies.MAX_DEPENDENCY_FILE_BYTES + 1))
    original = Path.open

    @contextmanager
    def bounded_only(path, mode="r", *args, **kwargs):
        if path == candidate:
            assert mode == "rb"
            if unreadable:
                raise PermissionError("synthetic unreadable input")
            with original(path, mode, *args, **kwargs) as stream:
                class BoundedReader:
                    def read(self, size):
                        assert 0 < size <= dependencies.MAX_DEPENDENCY_FILE_BYTES + 1
                        return stream.read(size)

                    def fileno(self):
                        return stream.fileno()

                yield BoundedReader()
        else:
            with original(path, mode, *args, **kwargs) as stream:
                yield stream

    monkeypatch.setattr(Path, "open", bounded_only)
    result = pipeline.TesterAgent(env.cfg).run(env.task)
    assert (result.status, result.errors[0].code) == ("needs_clarification", "inconclusive")
    assert result.metrics.iterations == result.outputs.tests_run == 0
    assert "Prompt-source screen did not complete" in result.outputs.summary
