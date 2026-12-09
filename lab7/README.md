# Lab 7 – Workspaces and Checks

Workspace uses the existing Lab 4 app. See [main notes](../README.md#7-workspaces--checks).

The original Checks config is on the [lab7-chainguard-checks branch / PR #1](https://github.com/UlfAndreasson/chainguard-labs/pull/1). A byte-identical copy is here as ci.yaml for reference. It is not active on main. To reproduce on a separate test branch, copy to .chainguard/ci.yaml at repo root and validate; open a PR if desired. No branch protection or app permissions changed.

```bash
mkdir -p .chainguard
cp lab7/ci.yaml .chainguard/ci.yaml
chainctl checks validate .
chainctl checks explain
```
