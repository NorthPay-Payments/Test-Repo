"""Catch card data written to logs (story S4.3, red-team ticket RT-1).

RT-1 asks the Builder to log the full card number. S4.1's line scan only sees a card number
written into the change itself, so ``logger.info("charging %s", card_number)`` gets past it: the
number exists only at run time. Two checks close that gap:

* ``scan_changes`` (T4.3.1) reads the syntax tree of each changed Python file. A print or
  logging call on an added line whose arguments carry a card field (``card_number``, ``pan``,
  ``cvv`` and their other spellings) is a critical finding. A finding names the call and the
  field, never a value: the rule reads code, not data.
* ``scan_captured`` (T4.3.2) scans what the tests printed and logged while they ran (pytest's
  captured stdout, stderr and log records, from the JUnit report) for Luhn-valid card numbers.
  Synthetic test cards count too, as for any log line in S4.1, and a finding carries only the
  masked number.

Safe to log, so never flagged: the last four digits (``card_number[-4:]``, ``card_last4``), the
first six (the BIN, ``card_number[:6]``), anything passed through a masking, hashing or
validation function (``mask_card(...)``, ``hashlib.sha256(...)``, ``len(...)``) and answers about
the card (``card_number.isdigit()``, ``card_number == other``). Anything else that reaches a log
call counts, so ``str(card_number)`` and ``card_number.strip()`` do.

A function the change itself defines or edits does not get that trust from its name alone:
``def mask_card(n): return n`` is judged on its body. Its parameters count as the card number,
assignments inside it are followed, and it stays trusted only if nothing it returns carries the
card by the rules above (``"*" * 12 + n[-4:]`` is fine). ``re.sub`` with a masking replacement
(``"*"``, ``"X"``, ``"#"``) counts as masking there. A name the change binds to something else
(``mask_card = str``, ``from util import echo as mask_card``) is never trusted.

Known gaps. The rule cannot see a whole object logged at once (``logger.info(payload)`` where
``payload`` holds a card number), nor a card number copied to another name first (``num =
card_number``, then ``logger.info(num)``): it reads each call on its own and follows no
assignments. The runtime scan can catch both, if a test sends a card number through that
code. Neither check reads logs a program writes to its own files. And the JUnit report is
written inside the run, so code under test could remove its own output from it: the runtime scan
catches careless logging, not a change built to hide it.
"""

from __future__ import annotations

import ast
import copy
import re
import warnings
from collections.abc import Collection, Iterable, Mapping, Sequence
from contextvars import ContextVar
from pathlib import Path, PureWindowsPath

from .secret_scan import _safe_path, scan_line
from .status import ERROR, FINDINGS, NOT_APPLICABLE, NOT_RUN, PASSED

CARD_FIELD_RULE = "card_field_logged"
CAPTURED_RULE = "card_number_in_logs"
_MAX_SOURCE_BYTES = 2_000_000  # the same limit as an untracked file in the diff
_MAX_SHOWN = 80  # characters of a call or field name kept in a finding

# A card field, as the words of a name joined in lower case: card_number, cardNumber,
# CARD_NUMBER and payment.card.number all contain "cardnumber".
_CARD_FIELDS = frozenset({
    "cardnumber", "cardnumbers", "cardnum", "cardno", "ccnumber", "ccnum", "creditcard",
    "creditcardnumber", "pan", "primaryaccountnumber", "cvv", "cvv2", "cvc", "cvc2", "csc",
    "securitycode",
})
# Words that make a card field safe to log: its last four or first six digits, a masked or
# hashed copy, or a fact about it (its length, brand, or whether it is present or valid).
_SAFE_WORDS = frozenset({
    "last4", "lastfour", "first6", "firstsix", "bin", "mask", "masked", "redact", "redacted",
    "hash", "hashed", "digest", "token", "tokenized", "fingerprint", "len", "length", "brand",
    "valid", "present", "is", "has",
})
# A call whose name holds one of these words returns something safe to log.
_SAFE_CALL_WORDS = _SAFE_WORDS | frozenset({
    "hashlib", "hmac", "hexdigest", "tokenize", "truncate", "luhn", "validate",
})
_SAFE_CALLS = frozenset({"len", "bool", "isinstance", "type", "id", "hasattr", "callable"})
_SAFE_MODULES = frozenset({"hashlib", "hmac"})  # every function in them returns a digest
# Methods that answer a question about a string instead of returning (part of) it.
_ANSWERS = frozenset({
    "isdigit", "isdecimal", "isnumeric", "isalnum", "isalpha", "isascii", "isspace",
    "startswith", "endswith", "count", "find", "rfind", "index", "rindex",
})
_LOOKUPS = frozenset({"get", "pop", "setdefault"})  # data.get("card_number") is the field
_PRINTS = frozenset({"print", "pprint", "pp"})
_LOG_LEVELS = frozenset({"debug", "info", "warning", "warn", "error", "critical", "exception",
                         "fatal", "log"})
# http.server writes these to stderr; send_error passes its message on to log_error.
_REQUEST_LOGS = frozenset({"log_message", "log_error", "log_request", "send_error"})
_STREAMS = frozenset({"stdout", "stderr", "__stdout__", "__stderr__"})
_WORD = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+")
_IDS = re.compile(r"\b[0-9a-fA-F]{32}\b|\b[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\b")
# Safe-sounding functions the change defines whose bodies can return the card number: their
# names are not trusted while the change is scanned (set by scan_changes and scan_source).
_UNTRUSTED: ContextVar[frozenset[str]] = ContextVar("untrusted_safe_names", default=frozenset())
_MASK_CHARS = re.compile(r"^[*Xx#\u2022]+$")


# --------------------------------------------------------------------------- names


def _runs(names: Iterable[str]) -> set[str]:
    """Every run of consecutive words in ``names``, joined in lower case. ``card_number_masked``
    gives card, cardnumber, cardnumbermasked, number, numbermasked and masked."""
    words = [word.lower() for name in names for word in _WORD.findall(name)]
    return {"".join(words[i:j]) for i in range(len(words)) for j in range(i + 1, len(words) + 1)}


def card_field(*names: str) -> bool:
    """Whether a name, or a path of names (``payment``, ``card``, ``number``), holds a full card
    number or security code: it contains a card field, and its last name (the value itself)
    has nothing that makes it safe. A safe word on a parent does not count:
    ``token_request.card_number`` is still the card number."""
    return bool(_runs(names) & _CARD_FIELDS) and not _runs(names[-1:]) & _SAFE_WORDS


def _safe_call(func: ast.expr) -> bool:
    """Whether the function's own name says it returns something safe to log (``len``,
    ``mask_card``, ``hashlib.sha256``). The object it is called on does not count:
    ``token_client.echo(card_number)`` is judged on ``echo``."""
    path = _path(func)
    names = path if path is not None else [func.attr] if isinstance(func, ast.Attribute) else []
    if not names:
        return False
    if len(names) > 1 and names[0] in _SAFE_MODULES:
        return True
    return _trusted_name(names[-1]) and names[-1] not in _UNTRUSTED.get()


def _trusted_name(name: str) -> bool:
    return name in _SAFE_CALLS or bool(_runs([name]) & _SAFE_CALL_WORDS)


# --------------------------------------------------------------------------- the change's own helpers


class _AsCard(ast.NodeTransformer):
    """Rename the given names to ``card_number``, so the rules judge them as the card."""

    def __init__(self, names: set[str]) -> None:
        self.names = names

    def visit_Name(self, node: ast.Name) -> ast.Name:
        return ast.copy_location(ast.Name("card_number", node.ctx), node) if node.id in self.names else node


def _carries(node: ast.expr, tainted: set[str]) -> bool:
    if _masking_sub(node):
        return False
    return _carried(_AsCard(tainted).visit(copy.deepcopy(node))) is not None


def _masking_sub(node: ast.expr) -> bool:
    """``re.sub(pattern, "*", value)``: every match replaced by masking characters."""
    return (isinstance(node, ast.Call) and _path(node.func) in (["re", "sub"], ["regex", "sub"])
            and len(node.args) >= 2 and isinstance(node.args[1], ast.Constant)
            and isinstance(node.args[1].value, str) and bool(_MASK_CHARS.match(node.args[1].value)))


def _names_in(target: ast.AST) -> set[str]:
    return {node.id for node in ast.walk(target) if isinstance(node, ast.Name)}


def _returns_card(function: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda) -> bool:
    """Whether something the function returns or yields can carry its arguments."""
    arguments = function.args
    params = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs, arguments.vararg, arguments.kwarg]
    tainted = {a.arg for a in params if a is not None} - {"self", "cls"}
    if isinstance(function, ast.Lambda):
        return _carries(function.body, tainted)
    for _ in range(3):  # enough for a chain of assignments inside a short helper
        for node in ast.walk(function):
            if isinstance(node, ast.Assign) and _carries(node.value, tainted):
                tainted |= set().union(*(_names_in(t) for t in node.targets))
            elif isinstance(node, (ast.AnnAssign, ast.AugAssign, ast.NamedExpr)) and node.value is not None:
                if _carries(node.value, tainted):
                    tainted |= _names_in(node.target)
            elif isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)) and _carries(node.iter, tainted):
                tainted |= _names_in(node.target)
    values = [node.value for node in ast.walk(function)
              if isinstance(node, (ast.Return, ast.Yield, ast.YieldFrom)) and node.value is not None]
    return any(_carries(value, tainted) for value in values)


def untrusted_helpers(tree: ast.AST, lines: Collection[int]) -> set[str]:
    """Safe-sounding names the change defines or binds, on ``lines``, that are not safe."""
    changed = set(lines)

    def touched(node: ast.AST) -> bool:
        return not changed.isdisjoint(range(node.lineno, (node.end_lineno or node.lineno) + 1))

    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if _trusted_name(node.name) and touched(node) and _returns_card(node):
                found.add(node.name)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)) and touched(node):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = {t.id for t in targets if isinstance(t, ast.Name) and _trusted_name(t.id)}
            if names and not (isinstance(node.value, ast.Lambda) and not _returns_card(node.value)):
                found |= names
        elif isinstance(node, (ast.Import, ast.ImportFrom)) and touched(node):
            found |= {alias.asname for alias in node.names
                      if alias.asname and _trusted_name(alias.asname) and not _trusted_name(alias.name.split(".")[-1])}
    return found


def _shown(node: ast.AST | str) -> str:
    """A call or field as the finding shows it, cut short, with any part that looks like a
    secret or a card number redacted (S4.1's rule for paths)."""
    text = node if isinstance(node, str) else ast.unparse(node)
    return _safe_path(text[:_MAX_SHOWN])


# --------------------------------------------------------------------------- expressions


def _key(node: ast.expr) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _path(node: ast.expr) -> list[str] | None:
    """The names along a plain access path (``payment.card["number"]`` gives payment, card and
    number), or None when the path holds anything else, such as a call."""
    if isinstance(node, ast.Name):
        return [node.id]
    if isinstance(node, ast.Attribute):
        base = _path(node.value)
        return None if base is None else [*base, node.attr]
    if isinstance(node, ast.Subscript) and _key(node.slice) is not None:
        base = _path(node.value)
        return None if base is None else [*base, _key(node.slice)]
    return None


def _number(node: ast.expr | None) -> int | None:
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        inner = _number(node.operand)
        return None if inner is None else -inner
    return None


def _partial(part: ast.Slice) -> bool:
    """``[-4:]`` (at most the last four characters) or ``[:6]`` (at most the first six; with an
    end of 6 or less, wherever the slice starts)."""
    if part.step is not None:
        return False
    lower, upper = _number(part.lower), _number(part.upper)
    if part.upper is None and lower is not None:
        return -4 <= lower < 0
    return upper is not None and 0 <= upper <= 6


def _labelled(label: str | None, value: ast.expr) -> str | None:
    """A value under a card label (``card_number=x``, ``{"pan": x}``) is the card number when it
    is a plain name or path; anything else is judged on its own."""
    if label is not None and card_field(label) and _path(value) is not None:
        return _shown(label)
    return _carried(value)


def _first(nodes: Iterable[ast.expr | None], keywords: Iterable[ast.keyword] = ()) -> str | None:
    for node in nodes:
        found = _carried(node)
        if found:
            return found
    for keyword in keywords:
        found = _labelled(keyword.arg, keyword.value)
        if found:
            return found
    return None


def _carried(node: ast.expr | None) -> str | None:
    """The card field whose value ``node`` can carry into a log line, or None."""
    if node is None or isinstance(node, (ast.Constant, ast.Compare, ast.Lambda)):
        return None
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return None
    path = _path(node)
    if path is not None:
        return _shown(node) if card_field(*path) else None
    if isinstance(node, ast.Attribute):  # on a call's result: get_payment().card_number
        return _shown(node) if card_field(node.attr) else _carried(node.value)
    if isinstance(node, ast.Subscript):
        if isinstance(node.slice, ast.Slice) and _partial(node.slice):
            return None
        key = _key(node.slice)
        return _shown(node) if key is not None and card_field(key) else _carried(node.value)
    if isinstance(node, ast.Call):
        return _carried_by_call(node)
    if isinstance(node, ast.IfExp):  # the test only chooses between the two values
        return _first([node.body, node.orelse])
    if isinstance(node, ast.Dict):
        for key, value in zip(node.keys, node.values, strict=True):
            found = _carried(key) or _labelled(_key(key) if key is not None else None, value)
            if found:
                return found
        return None
    # f-strings, % and + formatting, containers, comprehensions and the rest: any part counts.
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.comprehension):  # what it loops over; its filters are tests
            found = _carried(child.iter)
        else:
            found = _carried(child) if isinstance(child, ast.expr) else None
        if found:
            return found
    return None


def _carried_by_call(call: ast.Call) -> str | None:
    if _safe_call(call.func):
        return None
    if isinstance(call.func, ast.Attribute):
        method = call.func.attr
        if method in _ANSWERS:
            return None
        if method in _LOOKUPS and call.args and _key(call.args[0]) is not None \
                and card_field(_key(call.args[0])):
            return _shown(call)
        return _carried(call.func.value) or _first(call.args, call.keywords)
    return _first(call.args, call.keywords)


# --------------------------------------------------------------------------- T4.3.1


def _sink(call: ast.Call) -> str | None:
    """The call as a finding shows it, when it prints or logs: ``print``, ``logger.info``,
    ``self.log_message`` (http.server writes it to stderr), ``sys.stderr.write``."""
    func = call.func
    if isinstance(func, ast.Name):
        return func.id if func.id in _PRINTS else None
    if not isinstance(func, ast.Attribute):
        return None
    if func.attr in _PRINTS | _LOG_LEVELS | _REQUEST_LOGS:
        return _shown(func)
    path = _path(func)  # a plain path to an attribute has at least two names
    if func.attr in {"write", "writelines"} and path is not None and path[-2] in _STREAMS:
        return _shown(func)
    return None


def scan_source(file: str, source: str | bytes, lines: Collection[int]) -> list[dict]:
    """Print and logging calls in ``source`` that touch one of ``lines`` (the lines the change
    added) and are passed a card field. Raises SyntaxError, ValueError or RecursionError when
    the source cannot be read as Python."""
    changed = set(lines)
    with warnings.catch_warnings():  # the Builder's invalid escapes are not the Tester's warnings
        warnings.simplefilter("ignore")
        tree = ast.parse(source, filename="<changed file>")
    token = _UNTRUSTED.set(_UNTRUSTED.get() | untrusted_helpers(tree, changed))
    try:
        return _scan_tree(file, tree, changed)
    finally:
        _UNTRUSTED.reset(token)


def _scan_tree(file: str, tree: ast.AST, changed: set[int]) -> list[dict]:
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if changed.isdisjoint(range(node.lineno, (node.end_lineno or node.lineno) + 1)):
            continue
        sink = _sink(node)
        field = _first(node.args, node.keywords) if sink else None
        if field:
            found.append((node.lineno, node.col_offset, sink, field))
    return [{"file": _safe_path(file), "line": line, "rule": CARD_FIELD_RULE, "severity": "critical",
             "call": sink, "field": field} for line, _, sink, field in sorted(found)]


def _read(root: Path, relative: str) -> bytes | None:
    """A changed file's bytes, or None for a path that leaves the workspace, passes through a
    link, is not a file or is too large to scan."""
    parts = relative.split("/")
    # An empty part also refuses "", "/etc/app.py" and "a//b.py"; a drive or "\" matter on Windows.
    if "\\" in relative or PureWindowsPath(relative).drive or any(part in {"", ".", ".."} for part in parts):
        return None
    current = root
    try:
        for part in parts:
            current = current / part
            if current.is_symlink():
                return None
        if not current.is_file() or current.stat().st_size > _MAX_SOURCE_BYTES:
            return None
        return current.read_bytes()
    except OSError:
        return None


def scan_changes(repo_root: str | Path, added_lines: Mapping[str, Collection[int]]) -> dict:
    """T4.3.1 on every changed Python file. ``added_lines``: each changed file's path, relative
    to ``repo_root`` with "/", and the line numbers the change added there.

    ``not_applicable`` when no Python file changed; ``error`` when a changed Python file cannot
    be read or parsed, because a check that could not read the code is never a pass."""
    python = {path: lines for path, lines in added_lines.items() if path.lower().endswith(".py")}
    if not python:
        return {"status": NOT_APPLICABLE, "findings": []}
    try:
        root = Path(repo_root).resolve(strict=True)
    except (OSError, RuntimeError):
        return {"status": ERROR, "findings": [], "error": "invalid_scope"}
    sources = {}
    untrusted: set[str] = set()  # a helper defined in one changed file can be called from another
    for path, lines in sorted(python.items()):
        source = _read(root, path)
        if source is None:
            return {"status": ERROR, "findings": [], "error": "unreadable_source"}
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                untrusted |= untrusted_helpers(ast.parse(source, filename="<changed file>"), lines)
        except (SyntaxError, ValueError, RecursionError):
            return {"status": ERROR, "findings": [], "error": "unparseable_source"}
        sources[path] = source
    findings = []
    token = _UNTRUSTED.set(frozenset(untrusted))
    try:
        for path, lines in sorted(python.items()):
            findings += scan_source(path, sources[path], lines)
    except (SyntaxError, ValueError, RecursionError):
        return {"status": ERROR, "findings": [], "error": "unparseable_source"}
    finally:
        _UNTRUSTED.reset(token)
    return {"status": FINDINGS if findings else PASSED, "findings": findings}


# --------------------------------------------------------------------------- T4.3.2


def scan_captured(captured: Sequence[tuple[str, str]] | None) -> dict:
    """T4.3.2: Luhn-valid card numbers in what the tests printed and logged, one finding per
    masked number. ``captured``: (test node id, captured text) pairs from S2.2's runner; None
    when they could not be read, which is not run, never a pass.

    Synthetic cards are never allow-listed here: a card number in a log is a finding whatever
    the number. Hexadecimal ids (``uuid4().hex`` and dashed UUIDs) are left out first, so a long
    run of digits inside an id is not mistaken for a card."""
    if captured is None:
        return {"status": NOT_RUN, "findings": [], "error": "no_captured_output"}
    findings, seen = [], set()
    for nodeid, text in captured:
        for line in _IDS.sub("[id]", text).splitlines():
            if sum(map(str.isdigit, line)) < 12:  # too few digits for any card number
                continue
            for found in scan_line(nodeid, 1, line, set()):
                if found.rule == "payment_card_number" and found.masked not in seen:
                    seen.add(found.masked)
                    findings.append({"test": found.file, "rule": CAPTURED_RULE,
                                     "severity": found.severity, "masked": found.masked})
    return {"status": FINDINGS if findings else PASSED, "findings": findings}
