import fnmatch
import re
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any, Generic, Protocol, TypeVar, cast

NAME = re.compile(r"[a-z][a-z0-9-]*")


class AnswersError(Exception):
    """`where` is the key or the record it is at, and `file` the file to fix
    when that is outside the project, as a kit's or the user's recipe is."""

    def __init__(self, message: str, where: str = "", file: str = "") -> None:
        super().__init__(message)
        self.where = where
        self.file = file


def fail(where: str, problem: str, fix: str) -> AnswersError:
    return AnswersError(f"{where}: {problem}. {fix}", where)


def join(parent: str, key: str) -> str:
    return f"{parent}.{key}" if parent else key


def obj(value: object, where: str) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise fail(where, "must be an object", "Write it as a JSON object { ... }")
    return cast(Mapping[str, Any], value)


def as_list(value: object, where: str) -> list[Any]:
    if not isinstance(value, list):
        raise fail(where, "must be a list", "Write it as a JSON list [ ... ]")
    return cast(list[Any], value)


def get(d: Mapping[str, Any], key: str, where: str) -> Any:
    if key not in d:
        raise fail(join(where, key), "is missing", f'Add the "{key}" field')
    return d[key]


def known_keys(d: Mapping[str, Any], allowed: Collection[str], where: str = "") -> None:
    for key in d:
        if key not in allowed:
            raise fail(
                join(where, key),
                "unknown key",
                f"Remove it; allowed keys are {', '.join(sorted(allowed))}",
            )


def string(d: Mapping[str, Any], key: str, where: str, *, blank: bool = False) -> str:
    v = get(d, key, where)
    if not isinstance(v, str) or (not blank and not v.strip()):
        raise fail(join(where, key), "must be a non-empty string", "Provide text")
    return v


def boolean(d: Mapping[str, Any], key: str, where: str) -> bool:
    v = get(d, key, where)
    if not isinstance(v, bool):
        raise fail(join(where, key), "must be true or false", "Use true or false")
    return v


def pos_int(d: Mapping[str, Any], key: str, where: str) -> int:
    v = get(d, key, where)
    if not isinstance(v, int) or isinstance(v, bool):
        raise fail(join(where, key), "must be a whole number", "Use e.g. 200")
    if v <= 0:
        raise fail(join(where, key), f"is {v}", "Use a number greater than 0")
    return v


def choice(d: Mapping[str, Any], key: str, where: str, options: Sequence[str]) -> str:
    v = get(d, key, where)
    if v not in options:
        raise fail(
            join(where, key),
            f"{v!r} is not allowed",
            f"Use one of: {', '.join(sorted(options))}",
        )
    return v


def strings(d: Mapping[str, Any], key: str, where: str) -> tuple[str, ...]:
    items = as_list(get(d, key, where), join(where, key))
    out: list[str] = []
    for i, item in enumerate(items):
        if not isinstance(item, str):
            raise fail(f"{join(where, key)}[{i}]", "must be a string", "Use text")
        out.append(item)
    return tuple(out)


def unmatchable(path: str) -> bool:
    return (
        path.startswith("/")
        or "\n" in path
        or "\r" in path
        or any(part in ("", ".", "..") for part in path.split("/"))
    )


def prefixed(path: str, glob: str) -> str:
    return glob if path == "." else (PurePosixPath(path) / glob).as_posix()


def match_parts(path: list[str], pat: list[str]) -> bool:
    if not pat:
        return not path
    if pat[0] == "**":
        return any(match_parts(path[k:], pat[1:]) for k in range(len(path) + 1))
    if not path:
        return False
    return fnmatch.fnmatchcase(path[0], pat[0]) and match_parts(path[1:], pat[1:])


def sample(glob: str) -> str:
    parts = [p for p in glob.split("/") if p != "**"]
    return "/".join(re.sub(r"\*+|\?|\[[^]]*\]", "x", p) for p in parts)


def relative(value: str, where: str) -> None:
    if not value.strip() or unmatchable(value):
        raise fail(
            where,
            f"{value!r} must be a path or glob relative to the project root",
            'Use e.g. "api/**/routes/**": no leading "/" or "./", no trailing '
            '"/", no ".." or "//"',
        )


def paths(d: Mapping[str, Any], key: str, where: str) -> tuple[str, ...]:
    paths = strings(d, key, where)
    if not paths:
        raise fail(join(where, key), "is empty", "List at least one path or glob")
    for i, path in enumerate(paths):
        relative(path, f"{join(where, key)}[{i}]")
    return paths


def _example(field: str) -> str:
    key, _, value = field.partition(":")
    return f'"{key}": ' + (value or '"…"')


class Named(Protocol):
    @property
    def name(self) -> str: ...


C = TypeVar("C", bound=Named)


@dataclass(frozen=True)
class Only(Generic[C]):
    """The components that need an entry: those it `applies` to. `reason` says
    of any other why it takes none."""

    applies: Callable[[C], bool]
    reason: str


def per_component(
    targets: Sequence[Named],
    comps: Sequence[C],
    where: str,
    fields: Sequence[str],
    only: Only[C] | None = None,
) -> None:
    names = [c.name for c in comps]
    selected = [c.name for c in comps if only is None or only.applies(c)]
    for i, t in enumerate(targets):
        if t.name not in names:
            raise fail(
                f"{where}[{i}].name",
                f"there is no component named {t.name!r}",
                f"Use one of: {', '.join(sorted(selected)) or '(none)'}",
            )
        if only is not None and t.name not in selected:
            raise fail(
                f"{where}[{i}].name",
                f"component {t.name!r} {only.reason}",
                "Remove this entry",
            )
    named = [t.name for t in targets]
    for name in selected:
        if name not in named:
            example = ", ".join([f'"name": "{name}"', *map(_example, fields)])
            raise fail(where, f"no entry for component {name!r}", f"Add {{{example}}}")
        if named.count(name) > 1:
            raise fail(
                where,
                f"component {name!r} is listed twice",
                "Keep one entry per component",
            )
