"""Create a reviewable account feature skeleton without touching existing features."""
import argparse
import keyword
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def scaffold(name, owner, reviewer, tester, root=ROOT):
    if not re.fullmatch(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*", name) or keyword.iskeyword(name):
        raise ValueError("Tên chức năng phải là snake_case, ví dụ user_groups")
    code = root / "app/accounts/features" / name
    tests = root / "tests/accounts" / name
    if code.exists() or tests.exists():
        raise FileExistsError("Chức năng đã tồn tại. Không ghi đè.")
    template = root / "scripts/templates/accounts"
    files = {
        code / "__init__.py": "",
        code / "crud.py": (template / "crud.py.txt").read_text(),
        code / "README.md": (template / "README.md").read_text().format(
            name=name, owner=owner, reviewer=reviewer, tester=tester),
        tests / f"test_{name}_crud.py": (template / "test.py.txt").read_text(),
    }
    for folder in (code, tests):
        folder.mkdir(parents=True)
    for path, content in files.items():
        with path.open("x", encoding="utf-8") as file:
            file.write(content)
    return code, tests


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    for field in ("owner", "reviewer", "tester"):
        parser.add_argument("--" + field, required=True)
    args = parser.parse_args()
    try:
        for folder in scaffold(**vars(args)):
            print(folder)
    except (ValueError, FileExistsError) as error:
        parser.error(str(error))
