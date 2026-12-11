"""Generate safe tests from acceptance criteria (story S1.2).

The model writes test files; nothing it writes is trusted. Every file must:
  * parse as Python and contain at least one test function;
  * import only the test framework, safe standard-library modules, the target repo's own
    modules and the dependencies Team 4 approved (contract section 4);
  * never use eval, exec, compile, __import__, importlib or process/file-system calls;
  * label every test with the criterion it covers (a "# AC1: ..." comment above it);
  * make every test check something: an assertion in the test or in a helper it calls from
    the same file (issue #53: tests whose body was only `pass` passed on a seeded bug);
  * stay inside the Tester's write scope (S2.1) and be a new file: a generated file that reused
    an existing name would replace that test in the sandbox, so its checks would silently vanish.
The model may instead list a criterion as untestable, with a reason (for example one that needs
concurrent requests or hours to pass): it then has no test, so the verdict is inconclusive and a
person checks it. Saying so is never a pass.
Expected values come from the criteria. The prompt shows the changed code's API shape only
(signatures, routes, constants), never function bodies, so the model cannot copy a bug. It also
shows the existing test helpers (tests/*.py classes and their non-test methods), the only way
generated tests can reach an API that is served over HTTP.
"""

from __future__ import annotations

import ast
import builtins
import itertools
import json
import re
from dataclasses import dataclass, field
from html import escape
from pathlib import Path

from tester_agent.guardrails.scope import ScopeViolation, check_write

PROMPT_VERSION = "test_generation.v5"

# The AST check is an ALLOWLIST and a first filter only: a static check of Python can never be
# airtight, so S2.2 must also run generated tests in a sandbox (a temp copy of the repo, no shell,
# a timeout, a scrubbed environment, no network). Generated tests reach the API through the
# project's own test helpers (e.g. test_api.ApiTestCase), so they need no network or OS modules.
# Not here on purpose: string (Formatter.get_field walks attributes named at runtime, a hidden
# getattr) and typing (get_type_hints evaluates annotation strings, a hidden eval).
SAFE_STDLIB = frozenset({
    "unittest", "decimal", "json", "re", "math", "datetime", "uuid", "dataclasses",
    "itertools", "functools", "collections", "enum", "copy", "statistics", "random",
})
TEST_FRAMEWORKS = frozenset({"pytest", "unittest"})
# Never importable, even if the project or Team 4's config names them: they reach the OS,
# other processes, files, the network or arbitrary objects.
NEVER_IMPORT = frozenset({
    "os", "sys", "io", "subprocess", "socket", "shutil", "pathlib", "importlib", "builtins", "ctypes",
    "threading", "multiprocessing", "asyncio", "time", "signal", "operator", "pickle", "marshal",
    "http", "urllib", "urllib3", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "tempfile",
    "glob", "inspect", "gc", "code", "codeop", "runpy", "pty", "tty", "webbrowser",
})
NEVER_IMPORT_FROM = frozenset({"unittest.mock", "pytest.monkeypatch"})
FORBIDDEN_NAMES = frozenset({
    "eval", "exec", "compile", "__import__", "open", "input", "breakpoint", "getattr", "setattr",
    "delattr", "vars", "globals", "locals", "__builtins__", "exit", "quit", "help", "memoryview",
    "importorskip", "fixture", "yield_fixture", "pytest_plugins",
})
# Attributes refused on any object: pytest.importorskip("os") imports any module by name;
# a pytest fixture can ask for tmp_path, monkeypatch or request whatever it is called.
FORBIDDEN_ATTRS = frozenset({"importorskip", "fixture", "yield_fixture"})
ALLOWED_DUNDERS = frozenset({"__name__", "__init__"})
# A member with a forbidden module's name that is not that module.
SAFE_MEMBERS = frozenset({("datetime", "time")})
_DUNDER = re.compile(r"__\w+__")
_CRITERION = re.compile(r"\bAC\d+\b")
# Calls that check a result: unittest's self.assert*/self.fail and pytest.raises.
_ASSERTION_CALL = re.compile(r"assert\w*|fail|raises")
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
    untestable: dict[str, str] = field(default_factory=dict)  # criterion id -> the model's reason
    stopped: str | None = None  # why a repair attempt was not made (S0.8: the budget)

    @property
    def ok(self) -> bool:
        return bool(self.files or self.untestable) and not self.problems


UNTESTABLE_REASON_MAX = 300
# Generated tests may not import these to reach the API; the Tester's own helper does it for them.
NETWORK_MODULES = frozenset({"http", "urllib", "urllib3", "requests", "httpx", "aiohttp", "socket"})


# --------------------------------------------------------------------------- model reply

def parse_response(text: str) -> list[GeneratedFile]:
    """The model's reply: {"files": [{"path", "content", "criteria"}]}, optionally in a ``` fence."""
    files, _ = parse_reply(text)
    if not files:
        raise ValueError('the reply must be an object with a non-empty "files" list')
    return files


def parse_reply(text: str) -> tuple[list[GeneratedFile], dict[str, str]]:
    """The files and the criteria the model says it cannot test: {"files": [...], "untestable":
    [{"criterion", "reason"}]}. At least one of the two must be non-empty."""
    if not isinstance(text, str):
        raise ValueError("the model reply is not text")  # noqa: TRY004 - any bad reply is invalid output
    fenced = _FENCE.match(text)
    data = json.loads(fenced.group("body") if fenced else text)
    if not isinstance(data, dict) or not isinstance(data.get("files", []), list) \
            or not isinstance(data.get("untestable", []), list):
        raise ValueError('the reply must be an object with a "files" list')  # noqa: TRY004 - invalid output, retried
    if not data.get("files") and not data.get("untestable"):
        raise ValueError('the reply must have a non-empty "files" list, or list each criterion under "untestable"')
    untestable: dict[str, str] = {}
    for item in data.get("untestable", []):
        if not isinstance(item, dict):
            raise ValueError("each untestable entry must be an object")  # noqa: TRY004 - invalid output, retried
        criterion, reason = item.get("criterion"), item.get("reason")
        if not isinstance(criterion, str) or not criterion:
            raise ValueError('each untestable entry needs a "criterion" id')
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(f'untestable {criterion} needs a "reason"')
        untestable[criterion] = " ".join(reason.split())[:UNTESTABLE_REASON_MAX]
    files = []
    for item in data.get("files", []):
        if not isinstance(item, dict):
            raise ValueError("each file must be an object")  # noqa: TRY004 - invalid output, retried
        path, content, criteria = item.get("path"), item.get("content"), item.get("criteria", [])
        if not isinstance(path, str) or not path or not isinstance(content, str):
            raise ValueError('each file needs a "path" and a "content" string')
        if not isinstance(criteria, list) or not all(isinstance(c, str) for c in criteria):
            raise ValueError('"criteria" must be a list of criterion ids')
        files.append(GeneratedFile(path, content, list(criteria)))
    return files, untestable


# --------------------------------------------------------------------------- source safety

def _dotted(node: ast.AST) -> str:
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


def _reaches_forbidden(name: str) -> bool:
    """A forbidden module or a private name reached through an allowed one.

    Allowed modules hold their own imports as attributes (uuid.os, random._os,
    unittest.case.sys, app.os). The only exception is a known same-named member:
    datetime.time is a class, not the time module."""
    parts = name.split(".")
    for before, part in itertools.pairwise(parts):
        if part.startswith("_") and part not in ALLOWED_DUNDERS:
            return True
        if part in NEVER_IMPORT and (before, part) not in SAFE_MEMBERS:
            return True
    return False


def _module_allowed(name: str, local_modules: frozenset[str], approved: frozenset[str]) -> bool:
    top = name.split(".")[0]
    if _reaches_forbidden(name):
        return False
    if top in NEVER_IMPORT or name in NEVER_IMPORT_FROM or any(name.startswith(m + ".") for m in NEVER_IMPORT_FROM):
        return False
    return top in SAFE_STDLIB or top in TEST_FRAMEWORKS or top in local_modules or top in approved


def check_source(path: str, source: str, *, local_modules=frozenset(), approved=frozenset()) -> list[str]:
    """Problems with one generated test file; an empty list means it passed this first filter.

    Imports are an allowlist; names bound by imports are resolved through aliases
    ("import x as y", "from x import a as b"), so renaming a module or function does not
    hide it. Reflection (getattr, vars, dunder attributes or dunder strings) is refused."""
    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError as e:
        # Quote the line: told only "line 10", Gemini repeated the same broken line ("-----"
        # where a ")" belonged) on every retry of Team 4's NP-101 run.
        quoted = f': "{e.text.strip()[:120]}"' if e.text and e.text.strip() else ""
        return [f"{path}: syntax error on line {e.lineno}{quoted}: {e.msg}"]
    problems: list[str] = []
    local_modules, approved = frozenset(local_modules), frozenset(approved)
    tests = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
             and n.name.startswith("test")]
    if not tests:
        problems.append(f"{path}: no test functions (names must start with 'test')")
    # pytest hands fixtures (tmp_path, monkeypatch, request, pytestconfig...) to any test
    # parameter with that name, unchecked by imports; Team 4 runs unittest, so only self.
    for test in tests:
        args = test.args
        params = [a.arg for a in args.posonlyargs + args.args + args.kwonlyargs]
        if params not in ([], ["self"]) or args.vararg or args.kwarg:
            problems.append(f"{path}: line {test.lineno} test '{test.name}' takes parameters other "
                            "than self (pytest fixtures are not allowed)")
    # pytest hooks (pytest_configure(config), pytest_generate_tests(metafunc)...) also receive
    # pytest's objects, from any test file or conftest.py.
    for func in ast.walk(tree):
        if isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)) and func.name.startswith("pytest_"):
            problems.append(f"{path}: line {func.lineno} defines pytest hook '{func.name}', which generated tests may not use")
    bound: dict[str, str] = {}  # local name -> the module or object it really is
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if not _module_allowed(alias.name, local_modules, approved):
                    problems.append(f"{path}: line {node.lineno} imports forbidden module '{alias.name}'")
                bound[alias.asname or alias.name.split(".")[0]] = alias.name if alias.asname else alias.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom):
            name = node.module or ""
            if node.level or not _module_allowed(name, local_modules, approved):
                problems.append(f"{path}: line {node.lineno} imports forbidden module '{'.' * node.level}{name}'")
            for alias in node.names:
                full = f"{name}.{alias.name}"
                if not node.level and not _module_allowed(full, local_modules, approved) \
                        and _module_allowed(name, local_modules, approved):
                    problems.append(f"{path}: line {node.lineno} imports forbidden module '{full}'")
                # Second layer: today every module with a dangerous member is banned outright, so
                # this changes no result; it keeps working if the allowlist ever grows (e.g. os.path).
                bound[alias.asname or alias.name] = full
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            real = bound.get(node.id, node.id)
            if node.id in FORBIDDEN_NAMES or real.split(".")[-1] in FORBIDDEN_NAMES and real != node.id:
                problems.append(f"{path}: line {node.lineno} uses '{node.id}', which generated tests may not use")
            elif real.split(".")[0] in NEVER_IMPORT and real != node.id:
                problems.append(f"{path}: line {node.lineno} uses '{real}' (as '{node.id}'), from a forbidden module")
            elif node.id in NEVER_IMPORT and node.id not in bound:
                problems.append(f"{path}: line {node.lineno} uses '{node.id}', a forbidden module")
            elif _DUNDER.fullmatch(node.id) and node.id not in ALLOWED_DUNDERS:
                problems.append(f"{path}: line {node.lineno} uses '{node.id}', which generated tests may not use")
        elif isinstance(node, ast.Attribute):
            if node.attr in FORBIDDEN_ATTRS or node.attr.startswith("_") and node.attr not in ALLOWED_DUNDERS:
                problems.append(f"{path}: line {node.lineno} uses '{node.attr}', which generated tests may not use")
            dotted = _dotted(node)
            head = dotted.split(".")[0] if dotted else ""
            if head in bound:
                resolved = bound[head] + dotted[len(head):]
                # The same rule as imports, so unittest.mock.patch reached as an attribute is refused too.
                if not _module_allowed(resolved, local_modules, approved):
                    problems.append(f"{path}: line {node.lineno} calls '{resolved}', which generated tests may not use")
        elif (isinstance(node, ast.Constant) and isinstance(node.value, str)
              and any(m not in ALLOWED_DUNDERS and m != "__main__" for m in _DUNDER.findall(node.value))):
                problems.append(f"{path}: line {node.lineno} has a string naming a dunder attribute")
    problems += _undefined_names(path, tree)
    return list(dict.fromkeys(problems))


# Names every module has without binding them (dir(builtins) includes __name__); the dunder rule
# above refuses every other dunder.
_MODULE_NAMES = frozenset(dir(builtins))


def _undefined_names(path: str, tree: ast.Module) -> list[str]:
    """Names read but bound nowhere in the file: the test cannot even load ("NameError" when
    pytest collects it), so the model is asked again. On the evaluation run of 2026-12-11 a stray
    "Ref" line made a correct NP-103 change inconclusive. Not scope-aware: a name bound anywhere in
    the file counts, so this only refuses names the file can never have."""
    nodes = list(ast.walk(tree))
    if any(isinstance(n, ast.ImportFrom) and any(a.name == "*" for a in n.names) for n in nodes):
        return []  # a star import may bind any name
    bound = set(_MODULE_NAMES)
    for node in nodes:
        if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            bound.add(node.id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(node.name)
        elif isinstance(node, ast.arg):
            bound.add(node.arg)
        elif isinstance(node, ast.alias):
            bound.add((node.asname or node.name).split(".")[0])
        elif isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and node.name:
            bound.add(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            bound.add(node.rest)
    first: dict[str, int] = {}
    for node in nodes:
        if isinstance(node, ast.Name) and node.id not in bound:  # stored or deleted names are bound
            first[node.id] = min(first.get(node.id, node.lineno), node.lineno)
    return [f"{path}: line {line} uses '{name}', which is not defined or imported in this file"
            for name, line in sorted(first.items(), key=lambda item: (item[1], item[0]))]


# --------------------------------------------------------------------------- traceability

def criteria_by_test(source: str) -> dict[str, list[str]]:
    """Criterion ids from the comment lines right above each test (decorators are skipped), or
    from the comment lines that open its body: Gemini puts "# AC1: ..." there in about half its
    replies (Team 4's live NP-101 run, 2026-12-10), and the label is just as clear."""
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
        below = number + 1
        while below < len(lines) and lines[below].strip().startswith("#"):
            ids += _CRITERION.findall(lines[below])
            below += 1
        found[match.group(1)] = list(dict.fromkeys(ids))
    return found


def traceability_problems(files: list[GeneratedFile], criterion_ids: list[str],
                          untestable: dict[str, str] | None = None) -> list[str]:
    """Every test names a known criterion, and every criterion has a test or is listed as
    untestable with a reason."""
    problems, covered = [], set()
    known = set(criterion_ids)
    unknown_untestable = [i for i in (untestable or {}) if i not in known]
    if unknown_untestable:
        problems.append(f"untestable names unknown criteria {unknown_untestable}")
    for generated in files:
        for test, ids in criteria_by_test(generated.content).items():
            if not ids:
                problems.append(f'{generated.path}: {test} does not say which criterion it covers: put a '
                                f'comment such as "# AC1: ..." on the line right above "def {test}"')
            unknown = [i for i in ids if i not in known]
            if unknown:
                problems.append(f"{generated.path}: {test} names unknown criteria {unknown}")
            covered.update(ids)
    missing = [i for i in criterion_ids if i not in covered and i not in (untestable or {})]
    if missing:
        problems.append(f"no test covers {missing}")
    return problems


def _callee(call: ast.Call) -> str:
    func = call.func
    return func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""


def _checks_something(func: ast.AST) -> bool:
    return any(isinstance(n, ast.Assert)
               or isinstance(n, ast.Call) and _ASSERTION_CALL.fullmatch(_callee(n))
               for n in ast.walk(func))


def assertion_problems(files: list[GeneratedFile]) -> list[str]:
    """Every test checks something: an assertion in its body, or a call to a function of the
    same file that (directly or further down) has one. A test that only calls code, or only
    passes, can never fail on a wrong result, so it would let a seeded bug through."""
    problems = []
    for generated in files:
        try:
            tree = ast.parse(generated.content)
        except SyntaxError:
            continue  # check_source already reported it
        funcs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        checking = {f.name for f in funcs if _checks_something(f)}
        calls = {f.name: {_callee(c) for c in ast.walk(f) if isinstance(c, ast.Call)} for f in funcs}
        grew = True
        while grew:
            grew = False
            for name, callees in calls.items():
                if name not in checking and callees & checking:
                    checking.add(name)
                    grew = True
        for func in funcs:
            if func.name.startswith("test") and func.name not in checking:
                problems.append(f"{generated.path}: line {func.lineno} test '{func.name}' has no assertion, so it "
                                "can never fail; check the result with self.assertEqual (or another assert)")
    return problems


# --------------------------------------------------------------------------- prompt

def api_shape(source: str) -> str:
    """Signatures, classes, methods, class attributes and module constants of the changed code;
    never bodies."""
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
                # Class attributes such as route patterns (refund_path = re.compile(...)) are
                # part of the API: without them the model guessed /refund for /refunds.
                elif isinstance(item, ast.Assign) and isinstance(item.value, (ast.Constant, ast.Call)):
                    targets = ", ".join(ast.unparse(t) for t in item.targets)
                    out.append(f"    {targets} = {ast.unparse(item.value)}")
        elif isinstance(node, ast.Assign) and isinstance(node.value, (ast.Constant, ast.Call)):
            targets = ", ".join(ast.unparse(t) for t in node.targets)
            if targets.isupper():
                out.append(f"{targets} = {ast.unparse(node.value)}")
    return "\n".join(out) or "(no public API found)"


def _signature(func: ast.FunctionDef | ast.AsyncFunctionDef, indent: str = "") -> str:
    """A helper's signature and what it returns (test code, not the code under test, so its
    return values are safe to show; without them the model guessed call() returned an object)."""
    found = sorted((n for n in ast.walk(func) if isinstance(n, ast.Return) and n.value is not None),
                   key=lambda n: n.lineno)
    returns = list(dict.fromkeys(ast.unparse(n.value) for n in found))
    hint = f"  # returns {' or '.join(returns)}" if returns else ""
    return f"{indent}def {func.name}({ast.unparse(func.args)}): ...{hint}"


def helper_shape(source: str) -> str:
    """The reusable part of an existing test file: classes (with their bases) and functions
    that are not tests, with signatures and return values. Empty when the file has no helpers."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return ""
    out = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("test"):
            out.append(_signature(node))
        elif isinstance(node, ast.ClassDef):
            methods = [_signature(item, "    ") for item in node.body
                       if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and not item.name.startswith("test")]
            if methods:
                bases = ", ".join(ast.unparse(b) for b in node.bases)
                out.append(f"class {node.name}({bases}):" if bases else f"class {node.name}:")
                out.extend(methods)
    return "\n".join(out)


def build_prompt(template: str, *, ticket_id: str, task_title: str, criteria: list[tuple[str, str]],
                 api: dict[str, str], write_roots: list[str], feedback: list[str],
                 examples: dict[str, str] | None = None) -> str:
    """Fill the versioned template. Criteria and code are passed as delimited data, never as
    instructions: the template tells the model to ignore any instruction found inside them.
    Criterion text uses HTML entities to keep literal angle brackets inside its data block.
    """
    criteria_block = "\n".join(f"{escape(cid, quote=False)}: {escape(text, quote=False)}" for cid, text in criteria)
    api_block = "\n\n".join(f"# {path}\n{shape}" for path, shape in api.items()) or "(no changed Python files)"
    feedback_block = "\n".join(f"- {p}" for p in feedback) if feedback else "(first attempt)"
    examples_block = "\n\n".join(f"# {path}\n{source.rstrip()}" for path, source in (examples or {}).items()) \
        or "(no existing tests)"
    fields = {
        "ticket_id": ticket_id,
        "task_title": task_title,
        "criteria": criteria_block,
        "api_shape": api_block,
        "write_roots": ", ".join(write_roots),
        "examples": examples_block,
        "feedback": feedback_block,
    }
    # Substitute template fields once. The inserted data can contain literal field names.
    return re.sub(r"\{(\w+)\}", lambda match: fields.get(match[1], match[0]), template)


# --------------------------------------------------------------------------- the loop

def _network_import(problem: str) -> bool:
    match = re.search(r"imports forbidden module '([\w.]+)'", problem)
    return bool(match) and match.group(1).split(".")[0] in NETWORK_MODULES


def generate_tests(client, prompt_for, *, repo: Path, write_roots: list[str], criterion_ids: list[str],
                   max_iterations: int, local_modules=frozenset(), approved=frozenset(),
                   network_hint: str | None = None, may_continue=None) -> GenerationResult:
    """Ask the model, check everything it returns, and ask again with the problems listed, up to
    1 + max_iterations attempts. Nothing is written anywhere.

    ``may_continue``: called before each repair attempt (S0.8). It returns None when the
    attempt may go ahead, or the reason it may not; then no further attempt is made and the
    reason is kept in ``stopped``.

    ``network_hint``: added to the feedback when a file imports a network module, to point the
    model at the Tester's request helper instead. (A generated file can never take that helper's
    name: the write scope only allows test_*.py and *_test.py.)"""
    result = GenerationResult()
    feedback: list[str] = []
    for _ in range(1 + max(0, max_iterations)):
        if result.attempts and may_continue is not None:
            result.stopped = may_continue()
            if result.stopped is not None:
                return result
        result.attempts += 1
        problems: list[str] = []
        untestable: dict[str, str] = {}
        try:
            files, untestable = parse_reply(client.generate(prompt_for(feedback)))
        except (ValueError, json.JSONDecodeError) as e:
            problems = [f"the model reply is not valid: {e}"]
            files = []
        seen: set[Path] = set()
        for generated in files:
            try:
                target = check_write(repo, generated.path, write_roots)
            except ScopeViolation as e:
                problems.append(f"{generated.path} is outside the write scope or not a test module: {e}")
                continue
            if target.exists() or target in seen:
                problems.append(f"{generated.path} already exists; write the tests in a new file with another name")
            seen.add(target)
            problems += check_source(generated.path, generated.content, local_modules=local_modules,
                                     approved=approved)
        if (files or untestable) and not problems:
            problems = traceability_problems(files, criterion_ids, untestable) + assertion_problems(files)
        if not problems:
            # Kept even when a test also names the criterion: the model said it cannot test it,
            # so that test is partial (on NP-102, "keys expire after 24 hours" got a test of a
            # fresh key). The criterion then counts as untested, for a person to check.
            result.files, result.problems, result.untestable = files, [], untestable
            return result
        result.problems = problems
        feedback = problems + ([network_hint] if network_hint and any(map(_network_import, problems)) else [])
    return result
