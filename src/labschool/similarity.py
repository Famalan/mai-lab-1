import ast
import io
import tokenize
from collections.abc import Iterator
from pathlib import Path

from .analyzers import template_ranges
from .comparison import Entry as Entry
from .comparison import Features as Features
from .comparison import Spans as Spans
from .comparison import compare as compare
from .comparison import eligible as eligible
from .comparison import top_k as top_k
from .contracts import AnalysisContext
from .errors import SchemaError
from .models import Assignment
from .parser import parse_submission
from .repository import InMemoryRepository


class Normalize(ast.NodeTransformer):
    def __init__(self, tokens: list[tokenize.TokenInfo]) -> None:
        from keyword import iskeyword
        from unicodedata import normalize

        self.mapping = {}
        for token in tokens:
            if token.type == tokenize.NAME and not iskeyword(token.string):
                self._name(normalize("NFKC", token.string))

    def _name(self, name: str) -> str:
        return self.mapping.setdefault(name, f"n{len(self.mapping)}")

    def generic_visit(self, node: ast.AST) -> ast.AST:
        for key in ("id", "arg", "name", "asname", "rest", "attr"):
            name = getattr(node, key, None)
            if isinstance(name, str):
                setattr(
                    node, key, ".".join(self._name(part) for part in name.split("."))
                )
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            node.names = [self._name(x) for x in node.names]
        return super().generic_visit(node)


def extract(code: str, template: str) -> Features:
    ranges = template_ranges(code, template)
    excluded = {i for a, b in ranges for i in range(a, b + 1)}
    source = code.replace("\r\n", "\n").replace("\r", "\n")
    grams = {}
    tree = {}
    try:
        tokens = [
            t
            for t in tokenize.generate_tokens(io.StringIO(source).readline)
            if not any(i in excluded for i in range(t.start[0], t.end[0] + 1))
            and (
                t.type in (tokenize.NAME, tokenize.OP, tokenize.NUMBER, tokenize.STRING)
                or t.type == tokenize.ERRORTOKEN
                and t.string.strip()
            )
        ]
        for x, y, z in zip(tokens, tokens[1:], tokens[2:]):
            grams.setdefault((x.string, y.string, z.string), (x.start[0], z.end[0]))
        root = Normalize(tokens).visit(ast.parse(source))
        for node in ast.walk(root):
            if isinstance(node, (ast.stmt, ast.expr)) and not any(
                node.lineno <= line <= node.end_lineno for line in excluded
            ):
                tree.setdefault((ast.dump(node),), (node.lineno, node.end_lineno))
    except (SyntaxError, tokenize.TokenError, ValueError, RecursionError) as exc:
        return Features(grams, {}, ranges, type(exc).__name__ + ": ошибка разбора кода")
    return Features(grams, tree, ranges)


def pipeline(
    path: Path, assignments: dict[str, Assignment], cache: bool = False
) -> Iterator[Entry]:
    seen = {}
    saved = {}
    configs = {
        k: AnalysisContext(a, InMemoryRepository()).config_hash
        for k, a in assignments.items()
    }
    with path.open("rb") as stream:
        for line in stream:
            s = parse_submission(line)
            if s.assignment_id not in assignments:
                raise SchemaError("assignment_id", "Неизвестное задание")
            digest = s.content_hash
            if s.submission_id in seen:
                if seen[s.submission_id] != digest:
                    from .errors import ConflictError

                    raise ConflictError(s.submission_id)
                continue
            seen[s.submission_id] = digest
            template = assignments[s.assignment_id].template_code
            key = (s.code, template)
            if key not in saved:
                f = extract(*key)
                if cache:
                    saved[key] = f
            else:
                f = saved[key]
            yield Entry(
                s.submission_id,
                s.student_id,
                s.assignment_id,
                configs[s.assignment_id],
                f,
            )
