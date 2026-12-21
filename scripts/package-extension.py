#!/usr/bin/env python3
"""Package the ArthSaarthi Sync browser extension into frontend/public/.

Produces deterministic zip output (sorted entries, relative to extension/)
so it works identically across Linux, macOS, Windows, and CI/CD runners
without requiring an external `zip` binary.
"""

from __future__ import annotations

import pathlib
import sys
import zipfile


def package_extension(
    source_dir: pathlib.Path,
    output_path: pathlib.Path,
) -> int:
    if not (source_dir / "manifest.json").is_file():
        print(f"Error: {source_dir / 'manifest.json'} not found.", file=sys.stderr)
        return 1

    output_path.parent.mkdir(parents=True, exist_ok=True)
    include_items = ["manifest.json", "README.md", "src"]

    files_to_zip: list[pathlib.Path] = []
    for item in include_items:
        target = source_dir / item
        if target.is_file():
            files_to_zip.append(target)
        elif target.is_dir():
            files_to_zip.extend(
                p for p in sorted(target.rglob("*")) if p.is_file()
            )

    with zipfile.ZipFile(
        output_path,
        mode="w",
        compression=zipfile.ZIP_DEFLATED,
    ) as zf:
        for file_path in sorted(files_to_zip):
            arcname = file_path.relative_to(source_dir).as_posix()
            zf.write(file_path, arcname=arcname)

    size_bytes = output_path.stat().st_size
    print(f"Packaged {len(files_to_zip)} files -> {output_path} ({size_bytes} bytes)")
    return 0


def main() -> int:
    repo_root = pathlib.Path(__file__).resolve().parent.parent
    source_dir = repo_root / "extension"
    output_path = (
        pathlib.Path(sys.argv[1]).resolve()
        if len(sys.argv) > 1
        else repo_root / "frontend" / "public" / "arthsaarthi-sync-extension.zip"
    )
    return package_extension(source_dir, output_path)


if __name__ == "__main__":
    raise SystemExit(main())
