from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any


class FileService:
    def _path(self, value: str) -> Path:
        candidate = Path(value).expanduser()
        if not candidate.is_absolute():
            candidate = Path.cwd() / candidate
        return candidate.resolve(strict=False)

    def _entry(self, path: Path) -> dict[str, Any]:
        stat = path.stat() if path.exists() else None
        return {
            "name": path.name,
            "path": str(path),
            "is_dir": path.is_dir(),
            "exists": path.exists(),
            "size": None if stat is None or path.is_dir() else stat.st_size,
        }

    def handle(self, command: str, path: str | None, destination: str | None, text: str | None, recursive: bool) -> dict[str, Any]:
        if command == "list":
            if not path:
                raise RuntimeError("File list requires a path.")
            root = self._path(path)
            if not root.exists():
                raise RuntimeError(f"Path does not exist: {root}")
            if not root.is_dir():
                raise RuntimeError(f"Path is not a directory: {root}")
            entries = sorted((self._entry(item) for item in root.iterdir()), key=lambda item: (not item["is_dir"], item["name"].lower()))
            return {"path": str(root), "entries": entries}
        if command == "read_text":
            if not path:
                raise RuntimeError("File read_text requires a path.")
            target = self._path(path)
            return {"path": str(target), "text": target.read_text(encoding="utf-8", errors="replace")}
        if command == "write_text":
            if not path:
                raise RuntimeError("File write_text requires a path.")
            target = self._path(path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text or "", encoding="utf-8")
            return {"path": str(target), "bytes_written": len((text or "").encode("utf-8"))}
        if command == "append_text":
            if not path:
                raise RuntimeError("File append_text requires a path.")
            target = self._path(path)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("a", encoding="utf-8") as handle:
                handle.write(text or "")
            return {"path": str(target), "bytes_appended": len((text or "").encode("utf-8"))}
        if command == "exists":
            if not path:
                raise RuntimeError("File exists requires a path.")
            target = self._path(path)
            result = self._entry(target)
            return result
        if command == "mkdir":
            if not path:
                raise RuntimeError("File mkdir requires a path.")
            target = self._path(path)
            target.mkdir(parents=True, exist_ok=True)
            return {"path": str(target), "created": True}
        if command == "delete":
            if not path:
                raise RuntimeError("File delete requires a path.")
            target = self._path(path)
            if target.is_dir():
                shutil.rmtree(target)
                return {"path": str(target), "deleted": True, "kind": "directory"}
            target.unlink()
            return {"path": str(target), "deleted": True, "kind": "file"}
        if command == "move":
            if not path or not destination:
                raise RuntimeError("File move requires both path and destination.")
            source = self._path(path)
            target = self._path(destination)
            target.parent.mkdir(parents=True, exist_ok=True)
            moved = shutil.move(str(source), str(target))
            return {"path": str(source), "destination": str(Path(moved).resolve(strict=False))}
        if command == "copy":
            if not path or not destination:
                raise RuntimeError("File copy requires both path and destination.")
            source = self._path(path)
            target = self._path(destination)
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, target, dirs_exist_ok=True)
            else:
                shutil.copy2(source, target)
            return {"path": str(source), "destination": str(target)}
        if command == "open":
            if not path:
                raise RuntimeError("File open requires a path.")
            target = self._path(path)
            os.startfile(str(target))  # type: ignore[attr-defined]
            return {"path": str(target), "opened": True}
        raise RuntimeError(f"Unsupported file command: {command}")
