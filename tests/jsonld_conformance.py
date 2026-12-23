#!/usr/bin/env python3
"""Run the pinned W3C JSON-LD toRdf suite against a built semantic binary."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

SUITE_URL = "https://github.com/w3c/json-ld-api.git"
SUITE_REVISION = "fd4f7eb41f679fb73a54923143c473c3a1d06093"
POLICY = Path(__file__).with_name("jsonld_cases.json")
PROJECT = POLICY.parent.parent


def command(*args):
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", timeout=30)


def checkout(path, workspace):
    if path is None:
        path = workspace / "suite"
        path.mkdir()
        subprocess.run(["git", "-C", path, "init", "--quiet"], check=True)
        subprocess.run(
            ["git", "-C", path, "fetch", "--quiet", "--depth", "1", SUITE_URL, SUITE_REVISION],
            check=True,
        )
        subprocess.run(["git", "-C", path, "checkout", "--quiet", "--detach", "FETCH_HEAD"], check=True)
    revision = command("git", "-C", path, "rev-parse", "HEAD").stdout.strip()
    if revision != SUITE_REVISION:
        raise ValueError(f"{path} must be checked out at {SUITE_REVISION}")
    changes = command("git", "-C", path, "status", "--porcelain", "--untracked-files=no", "--", "tests")
    if changes.returncode != 0 or changes.stdout:
        raise ValueError(f"{path}/tests has changes")
    return path / "tests"


def load_policy():
    data = json.loads(POLICY.read_text(encoding="utf-8"))
    rules = {}
    for status in ("unsupported", "negative"):
        for diagnostic, ids in data[status].items():
            for case in ids:
                if case in rules:
                    raise ValueError(f"duplicate policy for {case}")
                rules[case] = (status, diagnostic)
    for status in ("known_acceptance", "known_mismatch"):
        for case, reason in data[status].items():
            if case in rules:
                raise ValueError(f"duplicate policy for {case}")
            rules[case] = (status, reason)
    return rules


def check_case(case, policy, base, suite, binary, workspace):
    case_id = case["@id"].removeprefix("#")
    rule, detail = policy.get(case_id, (None, None))
    options = case.get("option", {})
    if rule != "known_mismatch":
        if set(options) - {"base", "specVersion"} or options.get("specVersion") == "json-ld-1.0":
            if rule is not None:
                return "failed", f"{case_id}: policy refers to an excluded case"
            return "excluded", None

    source = suite / case["input"]
    document_base = options.get("base", base + case["input"])
    negative = "jld:NegativeEvaluationTest" in case["@type"]
    args = ["validate"] if negative else ["convert", "--to", "nquads"]
    result = command(binary, *args, "--base", document_base, source)
    diagnostic = result.stderr.strip()

    def failure(message):
        return "failed", f"{case_id} ({case['name']}): {message}"

    if rule in ("unsupported", "negative"):
        if (rule == "negative" and not negative) or result.returncode != 1 or result.stdout or detail not in diagnostic:
            reason = case.get("expectErrorCode", rule)
            return failure(f"expected {reason} ({detail!r}); got exit {result.returncode}, {diagnostic!r}")
        return rule, None
    if rule == "known_acceptance":
        if negative and result.returncode == 0:
            return rule, f"{case_id}: {detail}"
        return failure(f"known acceptance changed; review its policy entry (exit {result.returncode}, {diagnostic!r})")
    if negative:
        return failure(f"missing diagnostic policy for {case['expectErrorCode']!r}; exit {result.returncode}, {diagnostic!r}")
    if result.returncode != 0:
        return failure(f"conversion exited {result.returncode}: {diagnostic}")

    output = workspace / f"{case_id}.nq"
    output.write_text(result.stdout, encoding="utf-8")
    if "jld:PositiveSyntaxTest" in case["@type"]:
        check = command(binary, "validate", output)
    else:
        check = command(binary, "compare", output, suite / case["expect"])
    if rule == "known_mismatch":
        if check.returncode == 1 and check.stdout == "different\n":
            return rule, f"{case_id}: {detail}"
        return failure(f"known mismatch changed; review its policy entry (exit {check.returncode})")
    if check.returncode != 0:
        return failure(f"unexpected RDF output; {' '.join((check.stdout + check.stderr).split())}")
    return "positive", None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=PROJECT / "semantic", help="built semantic executable")
    parser.add_argument("--suite", type=Path, help=f"local W3C suite checkout at {SUITE_REVISION}; otherwise fetch it")
    parser.add_argument("--jobs", type=int, default=4, help="parallel cases (default: 4)")
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    binary = args.binary.resolve()
    if not binary.is_file():
        parser.error(f"{binary} does not exist; run blood build or pass --binary")
    try:
        policy = load_policy()
        with TemporaryDirectory(prefix="semantic-jsonld-") as temp:
            workspace = Path(temp)
            suite = checkout(args.suite, workspace)
            manifest = json.loads((suite / "toRdf-manifest.jsonld").read_text(encoding="utf-8"))
            case_ids = {case["@id"].removeprefix("#") for case in manifest["sequence"]}
            if policy.keys() - case_ids:
                raise ValueError(f"policy refers to unknown cases: {sorted(policy.keys() - case_ids)}")
            with ThreadPoolExecutor(max_workers=args.jobs) as pool:
                results = list(pool.map(
                    lambda case: check_case(case, policy, manifest["baseIri"], suite, binary, workspace),
                    manifest["sequence"],
                ))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"JSON-LD conformance: {error}\n")
    counts = Counter(status for status, _ in results)
    for status, message in results:
        if message:
            print(f"{status.replace('_', ' ')}: {message}")
    print(
        f"W3C JSON-LD toRdf {SUITE_REVISION[:12]}: "
        f"{counts['positive']} positive, {counts['negative']} expected errors, "
        f"{counts['unsupported']} unsupported, {counts['excluded']} excluded by test options, "
        f"known gaps: {counts['known_acceptance']} invalid acceptances and "
        f"{counts['known_mismatch']} RDF mismatch(es); {counts['failed']} regressions"
    )
    return int(counts["failed"] != 0)


if __name__ == "__main__":
    raise SystemExit(main())
