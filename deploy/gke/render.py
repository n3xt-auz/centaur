#!/usr/bin/env python3
"""Fill templates/ with settings.env and write the result to rendered/."""

import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PLACEHOLDER = re.compile(r"__([A-Z][A-Z0-9_]*?)__")
SAFE_VALUE = re.compile(r"[A-Za-z0-9._:/-]+")


def load_settings(path: Path) -> dict[str, str]:
    settings = {}
    for number, line in enumerate(path.read_text().splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        if not separator:
            sys.exit(f"{path}:{number}: expected KEY=value")
        settings[key.strip()] = value.strip()
    return settings


def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "settings.env"
    if not path.is_file():
        sys.exit(f"{path} not found; copy settings.example.env to settings.env")
    settings = load_settings(path)
    templates = sorted((ROOT / "templates").rglob("*.yaml"))
    used = {key for t in templates for key in PLACEHOLDER.findall(t.read_text())}

    problems = [f"{key} is not set" for key in sorted(used) if not settings.get(key)]
    problems += [
        f"{key} has unexpected characters"
        for key in sorted(used)
        if settings.get(key) and not SAFE_VALUE.fullmatch(settings[key])
    ]
    if problems:
        sys.exit("\n".join(problems))

    output = ROOT / "rendered"
    shutil.rmtree(output, ignore_errors=True)
    for template in templates:
        target = output / template.relative_to(ROOT / "templates")
        target.parent.mkdir(parents=True, exist_ok=True)
        text = PLACEHOLDER.sub(lambda m: settings[m[1]], template.read_text())
        target.write_text(text)
    print(f"Rendered {len(templates)} files to {output}")


if __name__ == "__main__":
    main()
