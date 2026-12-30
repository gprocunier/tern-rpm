#!/usr/bin/env python3
"""Check this spec's reviewed AND expression against Fedora's current license data."""

import argparse
import json
import re
from pathlib import Path

from trust import ROOT, require

DEFAULT_DATA = Path("/usr/share/fedora-license-data/licenses/fedora-licenses.json")
FONTS = {"Bitstream-Vera", "OFL-1.1", "OFL-1.1-RFN"}
CONTENT = {"CC0-1.0", "CC-BY-4.0"}


def review(spec, inventory):
    expressions = re.findall(r"^License:[ \t]+(.+)$", spec, flags=re.MULTILINE)
    require(len(expressions) == 1, "Expected one literal License field")
    licenses = expressions[0].split(" AND ")
    statuses = {}
    for item in inventory.values():
        record = item["license"]
        statuses.setdefault(record["expression"], set()).update(record["status"])
    for expression in licenses:
        if expression == "(Apache-2.0 WITH LLVM-exception)":
            expression = expression[1:-1]
        category = "allowed"
        if expression in FONTS:
            category = "allowed-fonts"
        elif expression in CONTENT:
            category = "allowed-content"
        require(
            category in statuses.get(expression, set()),
            f"Review Fedora eligibility of {expression} for {category}",
        )
    return len(licenses)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    args = parser.parse_args()
    count = review((ROOT / "tern.spec").read_text(), json.loads(args.data.read_text()))
    print(
        f"Checked {count} license terms against fedora-license-data, including font and content scope"
    )
