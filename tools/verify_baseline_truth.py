#!/usr/bin/env python3
"""Machine-verifies the immutable P0-01 baseline truth anchors."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

DEFAULT_CONTRACT = Path("current/BASELINE_TRUTH_CONTRACT.json")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def run_git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args], capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "git command failed")
    return result.stdout.strip()


def commit_exists(sha: str) -> bool:
    result = subprocess.run(
        ["git", "cat-file", "-e", f"{sha}^{{commit}}"],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode == 0


def is_ancestor(ancestor: str, descendant: str) -> bool:
    result = subprocess.run(
        ["git", "merge-base", "--is-ancestor", ancestor, descendant],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode not in {0, 1}:
        raise RuntimeError(result.stderr.strip() or "git ancestry check failed")
    return result.returncode == 0


def normalize_repository(remote: str) -> str:
    value = remote.strip()
    if value.startswith("git@github.com:"):
        path = value.split(":", 1)[1]
    else:
        parsed = urlparse(value)
        if parsed.hostname != "github.com":
            raise ValueError("origin is not hosted on github.com")
        path = parsed.path.lstrip("/")
    if path.endswith(".git"):
        path = path[:-4]
    return path.rstrip("/")


def verify(contract_path: Path, expected_head: str | None = None) -> int:
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    production = contract["production_code_truth"]["commit"]
    canonical = contract["canonical_main_history_truth"]["commit"]
    head = expected_head or run_git("rev-parse", "HEAD")

    failures: list[str] = []
    rules = contract.get("rules", {})
    for rule in (
        "production_commit_must_exist",
        "canonical_commit_must_exist",
        "production_anchor_must_be_ancestor_of_canonical_anchor",
        "canonical_anchor_must_be_ancestor_of_working_head",
        "repository_origin_must_match_contract",
    ):
        if rules.get(rule) is not True:
            failures.append(f"required baseline rule is not enabled: {rule}")

    for value, name in ((production, "production"), (canonical, "canonical"), (head, "working HEAD")):
        if not isinstance(value, str) or not SHA_RE.fullmatch(value):
            failures.append(f"invalid {name} commit SHA")

    production_exists = bool(SHA_RE.fullmatch(production)) and commit_exists(production)
    canonical_exists = bool(SHA_RE.fullmatch(canonical)) and commit_exists(canonical)
    head_exists = bool(SHA_RE.fullmatch(head)) and commit_exists(head)
    if not production_exists:
        failures.append(f"production commit missing: {production}")
    if not canonical_exists:
        failures.append(f"canonical commit missing: {canonical}")
    if not head_exists:
        failures.append(f"working HEAD commit missing: {head}")

    production_is_ancestor = (
        is_ancestor(production, canonical)
        if production_exists and canonical_exists else None
    )
    canonical_is_ancestor = (
        is_ancestor(canonical, head)
        if canonical_exists and head_exists else None
    )
    if production_is_ancestor is False:
        failures.append("production anchor is not an ancestor of canonical history anchor")
    if canonical_is_ancestor is False:
        failures.append("canonical main/history anchor is not an ancestor of working HEAD")

    expected_repository = contract.get("repository")
    observed_repository = None
    repository_matches = None
    if expected_repository:
        try:
            observed_repository = normalize_repository(run_git("remote", "get-url", "origin"))
            repository_matches = observed_repository == expected_repository
            if not repository_matches:
                failures.append(
                    f"repository origin mismatch: expected {expected_repository}, got {observed_repository}"
                )
        except (RuntimeError, ValueError) as exc:
            failures.append(f"repository origin verification failed: {exc}")

    # The current working HEAD is intentionally reported separately. It is
    # never promoted to production truth merely because it is checked out.
    report = {
        "schema_version": contract["schema_version"],
        "repository_expected": expected_repository,
        "repository_observed": observed_repository,
        "repository_matches": repository_matches,
        "production_code_truth": production,
        "canonical_main_history_truth": canonical,
        "working_head": head,
        "ancestry": {
            "production_is_ancestor_of_canonical": production_is_ancestor,
            "canonical_is_ancestor_of_working_head": canonical_is_ancestor,
        },
        "working_head_is_production_truth": head == production,
        "working_head_is_canonical_history_anchor": head == canonical,
        "status": "FAIL" if failures else "PASS",
        "failures": failures,
    }
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    if failures:
        return 1
    print("BASELINE_TRUTH_GATE=PASS")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--head", help="Explicit working HEAD SHA for deterministic CI checks")
    parser.add_argument("--contract", type=Path, default=DEFAULT_CONTRACT)
    args = parser.parse_args()
    if not args.contract.is_file():
        print(f"BASELINE_TRUTH_GATE=FAIL: missing {args.contract}")
        return 1
    try:
        return verify(args.contract, args.head)
    except (OSError, RuntimeError, json.JSONDecodeError, KeyError) as exc:
        print(f"BASELINE_TRUTH_GATE=FAIL: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
