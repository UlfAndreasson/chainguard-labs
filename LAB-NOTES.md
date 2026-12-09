# Chainguard – lab notes

7–8 Dec 2026 | Mac M1 / M3, Docker, Claude Code, chainctl, uv

Wanted to test the products myself, not just read the docs. Used Claude and ChatGPT to help with the app, commands and troubleshooting.

## 1. Containers

Nginx 1.31.10, same version, both HTTP 200.
- Scout CVEs: 94 vs 0
- Packages: 235 vs 79
- Size: 62 MB vs 7.3 MB
- CG: non-root (65532), no shell
- Small Flask app: 39 vs 0 CVEs. Both worked.

## 2. Libraries + MCP

Claude Code: docs, API, OCI and skills MCP servers connected. Used chainctl tokens for auth.

Built a small Flask dashboard + date validation API. Same app for the four tests below (Python 3.15.2).

| | Standard | CG base | CG libs | Both CG |
|---|---:|---:|---:|---:|
| CVEs (Scout) | 52 | 0 | 52 | 0 |
| Image packages | 153 | 71 | 153 | 71 |
| Content MB | 50.5 | 28.7 | 50.6 | 28.8 |
| CG-built app libs | 0/9 | 0/9 | 7/9 | 7/9 |

![Dashboard – CG full](screenshots/m3-cg-full-dashboard.png)

[Scout – standard](https://github.com/UlfAndreasson/chainguard-labs/blob/cc7c12752e2a25f9d614662b0f2bcaf86b8cfa11/screenshots/m3-standard-scout.png) / [CG base](https://github.com/UlfAndreasson/chainguard-labs/blob/cc7c12752e2a25f9d614662b0f2bcaf86b8cfa11/screenshots/m3-cg-containers-scout.png) / [MCP calls](https://github.com/UlfAndreasson/chainguard-labs/blob/cc7c12752e2a25f9d614662b0f2bcaf86b8cfa11/screenshots/m1-mcp-calls.png)

- Same library versions; exact base digest parity not checked.
- MarkupSafe + python-dateutil not verified. CG index does not mean CG-built.
- Blinker hash mismatch! Fixed with `chainctl libraries update-hashes`. Kept hash checking on.
- Containers = fewer CVEs/packages. Libraries = control and package origin.

[Library verification](https://github.com/UlfAndreasson/chainguard-labs/blob/cc7c12752e2a25f9d614662b0f2bcaf86b8cfa11/screenshots/m3-cg-libraries-verification.png)

## 3. Dependency policy

Starter: CG + upstream, 7-day cooldown in ENFORCE.
- FastAPI 0.165.2 blocked; 0.165.0 allowed (upstream).
- Confirmed in `chainctl libraries packages blocked`.
- Claude Code followed instructions, no fallback to PyPI in this test.
- Custom policy creation denied (permissions). Malware gate not tested.

[Cooldown test](screenshots/lab3-cooldown-and-claude-policy.png) / [Claude test](https://github.com/UlfAndreasson/chainguard-labs/blob/cc7c12752e2a25f9d614662b0f2bcaf86b8cfa11/screenshots/lab3-claude-enforcement.png)

## 4. GitHub Actions

- Both builds / health checks OK on AMD64.
- Scout HIGH/CRITICAL gate: standard 9 HIGH -> failed; CG 0 -> passed.
- Downloaded CI images, verified locally: 0/9 vs 7/9 CG-built libs.
- FastAPI cooldown also stopped CI build.

![CVE gate](screenshots/lab4b-security-gate.png)

[CI runs](https://github.com/UlfAndreasson/chainguard-labs/actions) / [Library verification](https://github.com/UlfAndreasson/chainguard-labs/blob/cc7c12752e2a25f9d614662b0f2bcaf86b8cfa11/screenshots/lab4c-verification.png) / [Dependency gate](https://github.com/UlfAndreasson/chainguard-labs/blob/cc7c12752e2a25f9d614662b0f2bcaf86b8cfa11/screenshots/lab4d-policy-gate.png)

## 5. Signing / SBOM / SLSA

Cosign + crane. Verified CG Python against expected GitHub release signer.
- Signed SPDX: 148 entries.
- SLSA v1: apko, 30 package versions. Same ARM64 subject digest as SBOM.
- Standard Python: no signatures found.
- Signed my own dashboard in local registry, verified with public key. Local HTTP, no Rekor for own signing.
- CI base signature gate: CG passed, standard failed.

[Signature output](screenshots/lab5a-signature-verification.png) / [CI signature gate](screenshots/lab5e-signature-gate.png)

## 6. Kubernetes

Kind + Kyverno 1.20. Both dashboards running, 1/1 Ready, no restarts.

![CG dashboard in Kubernetes](screenshots/lab6b-dashboard-cg-full.png)

NamespacedImageValidatingPolicy, Deny mode. Server-side dry run:
- CG Python -> allowed
- Standard Python -> denied (no signatures found)

Scope: test namespace + two Python repositories only. Existing dashboards unaffected.

[Policy YAML](lab6/signature-policy.yaml) / [Kyverno install](screenshots/lab6c-kyverno-install.png)

## 7. Workspaces + Checks

- Starter enabled: 500 vCPU-hours/month each.
- Remote Wolfi microVM (AMD64), started in 13.5 s.
- GitHub + Claude connected; installed app libs, verified 7/9, /health HTTP 200.

![Workspace – app health test](screenshots/lab7c-workspace-health.png)

Checks: `.chainguard/ci.yaml`, manual run + automatic [PR #1](https://github.com/UlfAndreasson/chainguard-labs/pull/1).
Initially no runs, then queued. Both passed.

```text
python-syntax    passed
network-allowed  HTTP/2 200
network-denied   curl: (6) Could not resolve host: pypi.org
```

Same destination, with / without egress allowlist. DNS failure observed; separate policy decision logs not inspected.

## Things to remember

- 0 CVEs = scanner result at time of test, not zero risk.
- MCP gives context. Registry and admission policies enforce.
- Base image signature doesn't transfer to my application.
- Customer: less remediation / maintenance, controlled dependencies, trusted builds and CI.
- Still to look at: Factory, VEX, custom library policies, production signing.

[Full commands and troubleshooting](README.md)
