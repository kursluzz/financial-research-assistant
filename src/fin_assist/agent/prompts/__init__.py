"""The prompts, one Markdown file each. Values are filled in where a file has `{{name}}`."""

import re
from importlib.resources import files

_PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")


def load(name: str, **values: object) -> str:
    """The prompt `name`.md with its placeholders filled; every placeholder needs a value."""
    text = files(__name__).joinpath(f"{name}.md").read_text(encoding="utf-8")
    missing = set(_PLACEHOLDER.findall(text)) - values.keys()
    if missing:
        raise KeyError(f"prompt {name} needs {', '.join(sorted(missing))}")
    return _PLACEHOLDER.sub(lambda match: str(values[match[1]]), text).strip()
