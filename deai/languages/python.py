"""Python-specific style humanizer."""

from __future__ import annotations

import ast
import builtins
import io
import keyword
import random
import string
import tokenize

from ..styles import StyleProfile

# Names chosen to game detect-ai's scoring:
# - Mix in HUMAN_SHORT_NAMES (trigger short_ratio > 0.2  -15pts)
# - Avoid DEAI_NAME_POOLS (avoid deai_pool +30pts)
# - CamelCase injection breaks snake_case_ratio <= 0.95 (avoid +15pts)
_SHORTS = ["a", "b", "c", "p", "q", "r", "t", "y", "cnt", "ans"]
PYTHON_NAME_POOLS = {
    "index": [
        "a",
        "b",
        "c",
        "p",
        "q",
        "r",
        "t",
        "y",
        "cnt",
        "m",
        "w",
        "spot",
        "loc",
        "offs",
    ],
    "temp": [
        "cnt",
        "ans",
        "a",
        "b",
        "c",
        "p",
        "q",
        "r",
        "t",
        "y",
        "cell",
        "box",
        "slot",
        "pad",
    ],
    "bool": ["on", "off", "up", "down", "hit", "miss", "fail", "flip"] + _SHORTS,
    "list": [
        "group",
        "bunch",
        "pack",
        "batch",
        "pile",
        "heap",
        "stack",
        "seq",
        "chain",
        "cluster",
    ]
    + _SHORTS,
    "str": ["blob", "chars", "tag", "label", "key", "token", "word", "phrase", "string"]
    + _SHORTS,
    "result": ["gain", "fruit", "payoff", "score", "mark", "grade", "note", "tally"]
    + _SHORTS,
    "obj": [
        "unit",
        "piece",
        "part",
        "bit",
        "chunk",
        "block",
        "segment",
        "member",
        "atom",
    ]
    + _SHORTS,
    "func": [
        "work",
        "task",
        "job",
        "act",
        "move",
        "step",
        "call",
        "invoke",
        "apply",
        "drive",
    ]
    + _SHORTS,
}


class _StyleTransformer(ast.NodeTransformer):
    def __init__(self, style: StyleProfile, rng):
        self.style = style
        self.rng = rng
        self.scopes: list[dict[str, str]] = [{}]

        self.reserved = set(dir(builtins))
        self.in_class = False

    def visit_Module(self, node):
        for child in ast.walk(node):
            if isinstance(child, ast.Name):
                self.reserved.add(child.id)
            elif isinstance(child, ast.arg):
                self.reserved.add(child.arg)
            elif isinstance(child, ast.alias):
                self.reserved.add(child.asname or child.name.split(".")[0])
            elif isinstance(getattr(child, "name", None), str):
                self.reserved.add(child.name)
        return self.generic_visit(node)

    def _guess_pool(self, old: str) -> list[str]:
        if old in ("self", "cls"):
            return [old]
        old_l = old.lower()
        if len(old) <= 2:
            return PYTHON_NAME_POOLS["index"]
        if old_l.startswith(("is_", "has_", "should_", "can_", "use_", "need_")):
            return PYTHON_NAME_POOLS["bool"]
        if any(k in old_l for k in ("list", "arr", "items", "data", "values", "keys")):
            return PYTHON_NAME_POOLS["list"]
        if any(
            k in old_l
            for k in ("name", "text", "str", "msg", "title", "content", "path")
        ):
            return PYTHON_NAME_POOLS["str"]
        if any(
            k in old_l for k in ("result", "return", "output", "response", "answer")
        ):
            return PYTHON_NAME_POOLS["result"]
        if old_l.startswith(("get_", "fetch_", "load_", "calc_", "process_")):
            return PYTHON_NAME_POOLS["func"]
        # Default to temp pool (has more short names) instead of obj pool
        return PYTHON_NAME_POOLS["temp"]

    def _pick_unique(self, old: str) -> str:
        pool = self._guess_pool(old)
        if len(pool) == 1 and pool[0] in ("self", "cls"):
            return pool[0]

        if self.style.naming_style == "short":
            pool = [p for p in pool if len(p) <= 3] or pool
        elif self.style.naming_style == "verbose":
            pool = [p for p in pool if len(p) >= 4] or pool

        name = self.rng.choice(pool)
        if self.style.name_prefixes and self.rng.random() < 0.15:
            name = self.rng.choice(self.style.name_prefixes) + name
        if self.style.name_suffixes and self.rng.random() < 0.10:
            name = name + self.rng.choice(self.style.name_suffixes)
        # Break snake_case uniformity to dodge detect-ai's perfect_snake_case bonus
        if self.rng.random() < 0.12:
            name = name[0].upper() + name[1:] if len(name) > 1 else name.upper()
        if not name.isidentifier():
            return old
        while name in self.reserved or keyword.iskeyword(name):
            name += self.rng.choice(string.ascii_lowercase)
        self.reserved.add(name)
        return name

    def _body(self, node, mapping, *, in_class=False):
        if not self.style.use_docstrings and ast.get_docstring(node) is not None:
            node.body = node.body[1:] or [ast.Pass()]
        previous = self.in_class
        self.in_class = in_class
        self.scopes.append(mapping)
        node.body = [self.visit(statement) for statement in node.body]
        self.scopes.pop()
        self.in_class = previous
        return node

    def visit_ClassDef(self, node):
        return self._body(node, {}, in_class=True)

    def visit_FunctionDef(self, node):
        args = node.args
        parameters = [
            *args.posonlyargs,
            *args.args,
            *args.kwonlyargs,
            args.vararg,
            args.kwarg,
        ]
        protected = {arg.arg for arg in parameters if arg}
        if not self.style.use_type_hints:
            for parameter in parameters:
                if parameter:
                    parameter.annotation = None
            node.returns = None
        stores = {}
        nested = (
            ast.FunctionDef,
            ast.AsyncFunctionDef,
            ast.ClassDef,
            ast.Lambda,
            ast.ListComp,
            ast.SetComp,
            ast.DictComp,
            ast.GeneratorExp,
            ast.Match,
        )
        for child in ast.walk(node):
            if child is not node and isinstance(child, nested):
                return self._body(node, {})
            if isinstance(child, (ast.Global, ast.Nonlocal)):
                protected.update(child.names)
            elif isinstance(child, ast.alias):
                protected.add(child.asname or child.name.split(".")[0])
            elif isinstance(child, ast.ExceptHandler) and child.name:
                protected.add(child.name)
            elif isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store):
                stores[child.id] = None
        mapping = {
            name: self._pick_unique(name) for name in stores if name not in protected
        }
        return self._body(node, mapping)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Name(self, node):
        node.id = self.scopes[-1].get(node.id, node.id)
        return node

    def visit_AnnAssign(self, node):
        self.generic_visit(node)
        if (
            not self.in_class
            and not self.style.use_type_hints
            and node.value is not None
        ):
            return ast.copy_location(
                ast.Assign(targets=[node.target], value=node.value), node
            )
        return node


def _human_comment(style: StyleProfile, rng) -> str:
    pool = []
    if style.todo_phrases:
        pool.extend(["# " + p for p in style.todo_phrases])
    if style.hack_phrases:
        pool.extend(["# " + p for p in style.hack_phrases])
    if style.confessions:
        pool.extend(["# " + p for p in style.confessions])
    if not pool:
        return "# todo"
    comment = rng.choice(pool)
    if rng.random() < style.typo_rate:
        comment = (
            comment.lower()
            .replace("this", "dis")
            .replace("sure", "shure")
            .replace("because", "bc")
        )
    # Adversarial fallback: guarantee a detect-ai human marker
    _MARKERS = [
        "todo",
        "fixme",
        "hack",
        "xxx",
        "bug",
        "broken",
        "temp",
        "temporary",
        "workaround",
        "kludge",
        "shit",
        "fuck",
        "damn",
        "crap",
        "wtf",
        "ugh",
        "later",
        "revisit",
        "dont forget",
        "sleep",
        "3am",
        "cursed",
        "pray",
        "works on my machine",
    ]
    if not any(m in comment.lower() for m in _MARKERS):
        comment = "# " + rng.choice(["TODO", "FIXME", "HACK", "damn"])
    return comment


def _add_comments(source: str, style: StyleProfile, rng) -> str:
    if not source.strip():
        return source
    lines = source.split("\n")
    result = []
    injected = 0
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("def ") and rng.random() < style.comment_density:
            indent = len(line) - len(line.lstrip())
            result.append(line)
            result.append(
                " " * (indent + style.indent_size) + _human_comment(style, rng)
            )
            injected += 1
            continue
        result.append(line)
    # Guarantee at least one human marker comment if none were injected
    if injected == 0 and lines:
        # Find a good line (after an import or before a def) to inject
        for i, line in enumerate(result):
            if line.strip().startswith("def "):
                indent = len(line) - len(line.lstrip())
                result.insert(
                    i, " " * (indent + style.indent_size) + _human_comment(style, rng)
                )
                injected += 1
                break
        if injected == 0:
            # fallback: append at end
            result.append(_human_comment(style, rng))
    return "\n".join(result)


def _messy_spacing(source: str, style: StyleProfile, rng) -> str:
    lines = source.split("\n")
    operators = {
        "=",
        "+",
        "-",
        "*",
        "/",
        "==",
        "!=",
        "<",
        ">",
        "<=",
        ">=",
        "//",
        "**",
        "<<",
        ">>",
        "+=",
        "-=",
        ":=",
        "->",
    }
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    for token in reversed(list(tokens)):
        if token.type != tokenize.OP or token.string not in operators:
            continue
        row, start = token.start
        end = token.end[1]
        line = lines[row - 1]
        tight = style.operator_spacing == "tight" or (
            style.operator_spacing == "mixed" and rng.random() < 0.5
        )
        if tight and start and line[start - 1 : end + 1] == f" {token.string} ":
            lines[row - 1] = line[: start - 1] + token.string + line[end + 1 :]
    return "\n".join(lines)


def normalize_python(source: str) -> str:
    """Normalize layout only, preserving multiline literals and explicit continuations."""
    source = source.replace("\r\n", "\n").replace("\r", "\n")
    original = ast.dump(ast.parse(source))
    protected = set()
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.start[0] < token.end[0]:
            protected.update(range(token.start[0], token.end[0]))
    lines = []
    blanks = 0
    for number, line in enumerate(source.split("\n"), 1):
        if number not in protected:
            line = line.rstrip(" \t")
        blanks = blanks + 1 if not line else 0
        if number in protected or blanks <= 2:
            lines.append(line)
    result = "\n".join(lines).rstrip("\n") + "\n" if source else ""
    try:
        if ast.dump(ast.parse(result)) != original:
            result = source
    except SyntaxError:
        result = source
    compile(result, "<deai>", "exec")
    return result


def humanize_python(source: str, style: StyleProfile, seed: int | None = None) -> str:
    rng = random.Random(seed)
    compile(source, "<deai>", "exec")
    tree = _StyleTransformer(style, rng).visit(ast.parse(source))
    baseline = ast.unparse(ast.fix_missing_locations(tree))
    try:
        result = _messy_spacing(_add_comments(baseline, style, rng), style, rng)
        compile(result, "<deai>", "exec")
        if ast.dump(ast.parse(result)) == ast.dump(tree):
            return result
    except (SyntaxError, tokenize.TokenError, ValueError):
        pass
    compile(baseline, "<deai>", "exec")
    return baseline
