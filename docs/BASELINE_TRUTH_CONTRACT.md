# Baseline Truth Contract

## Purpose

P0-01 distinguishes three different truths:

1. **Production/code truth** — the immutable commit that was verified as the production-code baseline.
2. **Canonical main/history truth** — the immutable anchor for the repository's canonical history.
3. **Working change truth** — the exact commit currently being inspected or validated.

The working HEAD is never promoted to production truth merely because CI checked it out.

## Machine-verified invariants

`current/BASELINE_TRUTH_CONTRACT.json` is the canonical source. `tools/verify_baseline_truth.py` verifies:

- both immutable anchor commits exist;
- the production anchor is an ancestor of the canonical history anchor;
- the canonical history anchor is an ancestor of the exact working HEAD;
- the checked-out `origin` repository matches the repository named by the contract;
- all required baseline integrity rules are enabled.

The ancestry checks detect a working branch that has lost or diverged from the canonical history. They do not rewrite history or move refs.

## Deterministic report

The verifier emits a sorted, compact JSON report containing the expected and observed repository, both anchor SHAs, exact working HEAD, ancestry results, and explicit failures. A missing commit, wrong repository, invalid SHA, or broken ancestry returns non-zero and does not produce PASS.

## Authority boundary

This verifier is read-only. It does not create commits, alter refs, change branch protection, certify a release, or replace independent review. Production and canonical anchors remain immutable; any baseline change requires a separately reviewed contract amendment and evidence.

## CI

`.github/workflows/baseline-truth-gate.yml` checks out full history, validates the exact event SHA, and runs the baseline verifier regression suite.
