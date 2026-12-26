"""Locate local reference candidates. A name hit is not an identity or a binding."""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import unicodedata


LIBRARY = re.compile(
    r"资产|素材|清单|参考|设定|人物|角色|造型|定妆|服装|服化道|场景|道具|武器|载具|三视图|立绘|"
    r"(?:^|[\W_])(?:assets?|references?|characters?|cast|locations?|scenes?|props?|"
    r"costumes?|inventory|manifest|catalog(?:ue)?)(?:$|[\W_])", re.I)
SCRIPT = re.compile(r"剧本|分镜稿|提示词|(?:^|[\W_])(?:script|screenplay|storyboard)(?:$|[\W_])", re.I)
SKIP = {"node_modules", "__pycache__", "venv", "site-packages", "vendor",
        "ai-short-drama-director-fast", "ai-short-drama-director-slow"}
TEXT = {".txt", ".md", ".csv", ".tsv", ".json", ".jsonl", ".yaml", ".yml"}
DOCUMENTS = {".pdf", ".docx", ".doc", ".xlsx", ".xls", ".ods", ".pptx"}
MEDIA = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".avif", ".heic",
         ".tif", ".tiff", ".psd", ".mp4", ".mov", ".webm", ".wav", ".mp3", ".m4a"}
FORMATS = TEXT | DOCUMENTS | MEDIA
MAX_TEXT_BYTES = 4 * 1024 * 1024


def normalize(value):
    return unicodedata.normalize("NFKC", value).casefold()


def search(project, names):
    """Return project-relative paths only. With no names, inventory without reading files."""
    root = Path(os.path.abspath(project))
    if not root.is_dir() or root == root.parent:
        raise ValueError("Choose a project directory, not a drive root.")
    terms = {name: normalize(name.strip().lstrip("@＠")) for name in names}
    if not all(terms.values()):
        raise ValueError("Empty asset name.")
    matches, review, issues = [], [], []

    def issue(error):
        issues.append({"path": Path(error.filename).relative_to(root).as_posix(),
                       "reason": error.strerror})

    def usable(path):
        try:
            info = path.lstat()
        except OSError as error:
            issue(error)
            return False
        # Skip symbolic links and Windows junctions, including linked directories.
        return not (stat.S_ISLNK(info.st_mode) or
                    getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)

    if not usable(root):
        raise ValueError("Choose a readable, non-linked project directory.")
    for directory, dirs, files in os.walk(root, onerror=issue):
        here = Path(directory)
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and
                         d.casefold() not in SKIP and usable(here / d))
        library = any(LIBRARY.search(part) for part in here.relative_to(root).parts)
        for filename in sorted(files):
            path = here / filename
            ext = path.suffix.lower()
            if filename.startswith(".") or ext not in FORMATS:
                continue
            rel = path.relative_to(root).as_posix()
            normalized = normalize(rel)
            hits = [name for name, term in terms.items() if term in normalized]
            if not library and not LIBRARY.search(path.stem):
                if ext not in MEDIA and SCRIPT.search(path.stem):
                    continue
                if not hits and not (here == root and ext in MEDIA):
                    continue
            if not usable(path):
                continue
            if not terms:
                matches.append({"path": rel})
                continue
            rows = []
            if ext in TEXT:
                try:
                    if not path.is_file() or path.stat().st_size > MAX_TEXT_BYTES:
                        review.append(rel)
                        continue
                    content = path.read_text(encoding="utf-8-sig")
                    if ext == ".json":
                        # Escaped names in JSON can be invisible in a raw text search.
                        content = json.dumps(json.loads(content), ensure_ascii=False)
                    for i, line in enumerate(content.splitlines(), 1):
                        if ext == ".jsonl" and line.strip():
                            line = json.dumps(json.loads(line), ensure_ascii=False)
                        line = normalize(line)
                        found = [name for name, term in terms.items() if term in line]
                        if found:
                            hits.extend(found)
                            if ext != ".json":
                                rows.append(i)
                except (OSError, ValueError, RecursionError) as error:
                    issues.append({"path": rel, "reason": str(error)})
                    continue
            if hits:
                item = {"path": rel, "names": list(dict.fromkeys(hits))}
                if rows:
                    item["lines"] = rows
                matches.append(item)
            elif ext in DOCUMENTS or (ext in MEDIA and re.fullmatch(
                    r"(?:img|image|图|图片|参考图|素材)?[\W_\d]+", path.stem, re.I)):
                review.append(rel)
    return {"candidates": matches, "review": review, "issues": issues}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="Current project folder")
    parser.add_argument("names", nargs="*", help="Names and aliases. Omit for a file inventory.")
    args = parser.parse_args()
    try:
        report = search(args.project, args.names)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if report["issues"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
