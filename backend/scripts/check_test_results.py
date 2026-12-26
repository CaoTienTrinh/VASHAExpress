"""Only the optional live DE test may be skipped in the offline CI job."""
import sys
from xml.etree import ElementTree


def main():
    cases = ElementTree.parse(sys.argv[1]).findall(".//testcase")
    accounts = 0
    for case in cases:
        name = case.get("name", "")
        if case.find("skipped") is not None:
            if name != "test_all_routes_with_and_without_data":
                raise SystemExit(f"Unexpected skipped test: {name}")
        elif "accounts.test_api" in case.get("classname", ""):
            accounts += 1
    if not accounts:
        raise SystemExit("No PostgreSQL account integration tests ran")


if __name__ == "__main__":
    main()
