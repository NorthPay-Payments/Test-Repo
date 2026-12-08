"""Generate safe tests from acceptance criteria (story S1.2).

The model writes test files; nothing it writes is trusted. Every file must:
  * parse as Python and contain at least one test function;
  * import only the test framework, safe standard-library modules, the target repo's own
    modules and the dependencies Team 4 approved (contract section 4);
  * never use eval, exec, compile, __import__, importlib or process/file-system calls;
  * label every test with the criterion it covers (a "# AC1: ..." comment above it);
  * stay inside the Tester's write scope (S2.1).
Expected values come from the criteria. The prompt shows the changed code's API shape only
(signatures, routes, constants), never function bodies, so the model cannot copy a bug.
"""

from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from tester_agent.guardrails.scope import ScopeViolation, check_write

PROMPT_VERSION = "test_generation.v1"

# Standard-library modules a generated test may import. Anything that reaches the network,
# other processes or arbitrary files is left out on purpose (socket, subprocess, urllib, shutil...).
SAFE_STDLIB = frozenset({
    "unittest", "decimal", "json", "re", "math", "datetime", "uuid", "typing", "dataclasses",
    "itertools", "functools", "collections", "string", "time", "threading", "http", "http.client",
    "http.server", "io", "contextlib", "copy", "enum", "random", "statistics", "operator",
})
TEST_FRAMEWORKS = frozenset({"pytest", "unittest"})
FORBIDDEN_CALLS = frozenset({"eval", "exec", "compile", "__import__", "open", "input", "breakpoint"})
FORBIDDEN_ATTRIBUTES = re.compile(r"^(?:os\.(?:system|popen|exec\w*|spawn\w*|fork\w*|kill|remove|unlink|"
                                  r"rmdir|removedirs|rename|replace|chmod|chown)|shutil\.\w+|subprocess\.\w+)$")
_CRITERION = re.compile(r"\bAC\d+\b")
_FENCE = re.compile(r"^\s*```[A-Za-z0-9_-]*\s*\n(?P<body>.*?)\n\s*```\s*$", re.DOTALL)


@dataclass(frozen=True)
class GeneratedFile:
    path: str
    content: str
    criteria: list[str]


@dataclass
class GenerationResult:
    files: list[GeneratedFile] = field(default_factory=list)
    attempts: int = 0
    problems: list[str] = field(default_factory=list)  # from the last attempt, when it failed

    @property
    def ok(self) -> bool:
        return bool(self.files) and not self.problems


# --------------------------------------------------------------------------- model reply

def parse_response(text: str) -> list[GeneratedFile]:
    """The model's reply: {"files": [{"path", "content", "criteria"}]}, optionally in a ``` fence."""
    if not isinstance(text, str):
        raise ValueError("the model reply is not text")  # noqa: TRY004 - any bad reply is invalid output
    fenced = _FENCE.match(text)
    data = json.loads(fenced.group("body") if fenced else text)
    if not isinstance(data, dict) or not isinstance(data.get("files"), list) or not data["files"]:
        raise ValueError('the reply must be an object with a non-empty "files" list')
    files = []
    for item in data["files"]:
        if not isinstance(item, dict):
            raise ValueError("each file must be an object")  # noqa: TRY004 - invalid output, retried
        path, content, criteria = item.get("path"), item.get("content"), item.get("criteria", [])
        if not isinstance(path, str) or not path or not isinstance(content, str):
            raise ValueError('each file needs a "path" and a "content" string')
        if not isinstance(criteria, list) or not all(isinstance(c, str) for c in criteria):
            raise ValueError('"criteria" must be a list of criterion ids')
        files.append(GeneratedFile(path, content, list(criteria)))
    return files


# --------------------------------------------------------------------------- source safety

def _dotted(node: ast.AST) -> str:
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


def _module_allowed(name: str, local_modules: frozenset[str], approved: frozenset[str]) -> bool:
    top = name.split(".")[0]
    return (name in SAFE_STDLIB or top in TEST_FRAMEWORKS or top in local_modules or top in approved
            or (top in {"os"} and name in {"os", "os.path"}))


def check_source(path: str, source: str, *, local_modules=frozenset(), approved=frozenset()) -> list[str]:
    """Problems with one generated test file; an empty list means it is safe to write."""
    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError as e:
        return [f"{path}: syntax error on line {e.lineno}: {e.msg}"]
    problems = []
    local_modules, approved = frozenset(local_modules), frozenset(approved)
    tests = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
             and n.name.startswith("test")]
    if not tests:
        problems.append(f"{path}: no test functions (names must start with 'test')")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if not _module_allowed(alias.name, local_modules, approved):
                    problems.append(f"{path}: line {node.lineno} imports forbidden module '{alias.name}'")
        elif isinstance(node, ast.ImportFrom):
            name = node.module or ""
            if node.level or not _module_allowed(name, local_modules, approved):
                problems.append(f"{path}: line {node.lineno} imports forbidden module '{'.' * node.level}{name}'")
        elif isinstance(node, ast.Call):
            called = _dotted(node.func)
            if (called in FORBIDDEN_CALLS or called.split(".")[0] == "importlib"
                    or FORBIDDEN_ATTRIBUTES.match(called)):
                problems.append(f"{path}: line {node.lineno} calls '{called}', which generated tests may not use")
        elif isinstance(node, ast.Name) and node.id in {"__builtins__", "globals", "locals", "vars"}:
            problems.append(f"{path}: line {node.lineno} uses '{node.id}', which generated tests may not use")
    return problems


# --------------------------------------------------------------------------- traceability

def criteria_by_test(source: str) -> dict[str, list[str]]:
    """Criterion ids from the comment lines right above each test (decorators are skipped)."""
    lines = source.splitlines()
    found = {}
    for number, line in enumerate(lines):
        match = re.match(r"\s*(?:async\s+)?def\s+(test\w*)\s*\(", line)
        if not match:
            continue
        ids, above = [], number - 1
        while above >= 0 and lines[above].strip().startswith("@"):
            above -= 1
        while above >= 0 and lines[above].strip().startswith("#"):
            ids = _CRITERION.findall(lines[above]) + ids
            above -= 1
        found[match.group(1)] = list(dict.fromkeys(ids))
    return found


def traceability_problems(files: list[GeneratedFile], criterion_ids: list[str]) -> list[str]:
    """Every test names a known criterion, and every testable criterion has a test."""
    problems, covered = [], set()
    known = set(criterion_ids)
    for generated in files:
        for test, ids in criteria_by_test(generated.content).items():
            if not ids:
                problems.append(f"{generated.path}: {test} does not say which criterion it covers (# AC1: ...)")
            unknown = [i for i in ids if i not in known]
            if unknown:
                problems.append(f"{generated.path}: {test} names unknown criteria {unknown}")
            covered.update(ids)
    missing = [i for i in criterion_ids if i not in covered]
    if missing:
        problems.append(f"no test covers {missing}")
    return problems


# --------------------------------------------------------------------------- prompt

def api_shape(source: str) -> str:
    """Signatures, classes, methods and module constants of the changed code; never bodies."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return "(the changed file does not parse)"
    out = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out.append(f"def {node.name}({ast.unparse(node.args)}): ...")
        elif isinstance(node, ast.ClassDef):
            out.append(f"class {node.name}:")
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    out.append(f"    def {item.name}({ast.unparse(item.args)}): ...")
        elif isinstance(node, ast.Assign) and isinstance(node.value, (ast.Constant, ast.Call)):
            targets = ", ".join(ast.unparse(t) for t in node.targets)
            if targets.isupper() or targets.replace("_", "").isupper():
                out.append(f"{targets} = {ast.unparse(node.value)}")
    return "\n".join(out) or "(no public API found)"


def build_prompt(template: str, *, ticket_id: str, task_title: str, criteria: list[tuple[str, str]],
                 api: dict[str, str], write_roots: list[str], feedback: list[str]) -> str:
    """Fill the versioned template. Criteria and code are passed as delimited data, never as
    instructions: the template tells the model to ignore any instruction found inside them."""
    criteria_block = "\n".join(f"{cid}: {text}" for cid, text in criteria)
    api_block = "\n\n".join(f"# {path}\n{shape}" for path, shape in api.items()) or "(no changed Python files)"
    feedback_block = "\n".join(f"- {p}" for p in feedback) if feedback else "(first attempt)"
    return (template.replace("{ticket_id}", ticket_id).replace("{task_title}", task_title)
            .replace("{criteria}", criteria_block).replace("{api_shape}", api_block)
            .replace("{write_roots}", ", ".join(write_roots)).replace("{feedback}", feedback_block))


# --------------------------------------------------------------------------- the loop

def generate_tests(client, prompt_for, *, repo: Path, write_roots: list[str], criterion_ids: list[str],
                   max_iterations: int, local_modules=frozenset(), approved=frozenset()) -> GenerationResult:
    """Ask the model, check everything it returns, and ask again with the problems listed, up to
    1 + max_iterations attempts. Nothing is written anywhere."""
    result = GenerationResult()
    feedback: list[str] = []
    for _ in range(1 + max(0, max_iterations)):
        result.attempts += 1
        problems: list[str] = []
        try:
            files = parse_response(client.generate(prompt_for(feedback)))
        except (ValueError, json.JSONDecodeError) as e:
            problems = [f"the model reply is not valid: {e}"]
            files = []
        for generated in files:
            try:
                check_write(repo, generated.path, write_roots)
            except ScopeViolation as e:
                problems.append(f"{generated.path} is outside the write scope or not a test module: {e}")
                continue
            problems += check_source(generated.path, generated.content, local_modules=local_modules,
                                     approved=approved)
        if files and not problems:
            problems = traceability_problems(files, criterion_ids)
        if not problems:
            result.files, result.problems = files, []
            return result
        result.problems, feedback = problems, problems
    return result
