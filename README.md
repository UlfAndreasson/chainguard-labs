# Chainguard – hands-on labs

Ulf Andreasson | 7–8 Dec 2026

Mac M1 / M3, Docker Desktop, Claude Code, uv, chainctl, GitHub Actions, Kind and Kyverno.

I wanted to understand the different Chainguard products, how they fit together and what this could mean for a customer. I used a small Python/Flask application for most of the tests, with Claude and ChatGPT helping me with the code and troubleshooting.

Started with containers and CVEs, then moved on to libraries, policies, CI/CD, signing, Kubernetes and finally Workspaces and Checks.

## 1. Containers (M1)

### A. Nginx – standard vs Chainguard

Wanted to see the difference without changing the application. Pulled both images, started two containers and tested HTTP.

```bash
docker pull nginx:latest
docker pull chainguard/nginx:latest

docker run -d --rm --name nginx-standard -p 8081:80 nginx:latest
docker run -d --rm --name nginx-cg -p 8082:8080 chainguard/nginx:latest

curl -I http://localhost:8081
curl -I http://localhost:8082
```

Both HTTP 200, both Nginx 1.31.10. Different internal ports (80 vs 8080).

```bash
docker scout cves nginx:latest
docker scout cves chainguard/nginx:latest

docker inspect --format '{{.Config.User}}' nginx-standard
docker inspect --format '{{.Config.User}}' nginx-cg
docker exec nginx-standard /bin/sh -c 'id'
docker exec nginx-cg /bin/sh -c 'id'
```

| | Standard | CG |
|---|---:|---:|
| CVEs | 94 | 0 |
| Packages | 235 | 79 |
| Scout content size | 62 MB | 7.3 MB |
| Default user | root | UID 65532 |
| Shell | Yes | No |

CG shell test failed as expected – no /bin/sh. Same Nginx functionality, fewer packages (~66% reduction), ~88% less image content, non-root by default.

### B. Small Python / Flask application

Next: my own app rather than just a ready-made Nginx image.

- Standard Python base vs Chainguard multi-stage build.
- Both used PyPI, not CG Libraries.
- Same app, both /health endpoints worked.

```bash
docker build -f Dockerfile.standard -t se-lab:standard .
docker build -f Dockerfile.cg -t se-lab:cg .
docker scout quickview se-lab:standard
docker scout quickview se-lab:cg
```

| | Standard | CG base |
|---|---:|---:|
| CVEs | 39 | 0 |
| Packages | 149 | 69 |
| Scout health | D (50%) | B (78%) |
| Scout policies passed | 3/7 | 5/7 |

Multi-stage idea: install dependencies in the builder, keep the production runtime small. Don't ship the build tools just because they were needed to build the app.

Where do the CVEs come from?
- OS packages: Debian vs Wolfi (e.g. OpenSSL, glibc).
- Python runtime and tooling: Python, pip and bundled libraries.
- App dependencies: Flask, Jinja2, etc. Both builds used PyPI in this test.

Later Lab 4 scan: 9 HIGH findings in standard Python – 3 OpenSSL (Debian), 3 msgpack, 2 urllib3 and 1 setuptools (Python packages). The latter three were not among my nine app dependencies; exact origin within the image not checked.

In Lab 2, the CG multi-stage build used `python -m venv --without-pip /venv`, leaving builder pip tooling behind. Switching to CG Libraries alone doesn't replace the base OS or its bundled Python tooling.

Customer: smaller attack surface, less image maintenance and CVE remediation. Need to check app compatibility (ports, permissions, shell and debugging tools). 0 CVEs does not mean all security policies pass.

## 2. Libraries + MCP

### Getting started

```bash
brew install chainguard-dev/tap/chainctl
brew install uv
chainctl auth login --social-login email
chainctl auth configure-docker
chainctl libraries entitlements list --parent=andreasson.co.uk
```

Starter: Python, Java, JS, Go and .NET. CG + upstream.

Claude Code MCP – docs, OCI, API and skills.

```bash
claude mcp add --transport http --scope local cg-docs https://mcp.edu.chainguard.dev/mcp
claude mcp list
```

Used chainctl tokens / headersHelper for the authenticated MCP servers. Claude made calls to all four. Libraries CVE API calls didn't work on my account.

![MCP calls](screenshots/m1-mcp-calls.png)

### Python dependencies

uv = Python project/package manager (Astral, not Chainguard).

`pyproject.toml` = dependencies + config. `uv.lock` = locked versions / sources / hashes. `.venv` = installed packages.

```toml
[[tool.uv.index]]
name = "chainguard"
url = "https://libraries.cgr.dev/python/simple/"
default = true
authenticate = "always"
```

```bash
uv lock --no-cache
uv sync --locked --no-dev --no-cache
uv tree --locked --no-dev
uv pip check
chainctl libraries verify --detailed .venv/
```

Authenticated using a short-lived Python pull token. First M1 test: 8/9 app libs verified (dateutil 2.9.0.post0).

### Same application, four different builds (M3)

Flask dashboard + date validation API. Python 3.15.2, Flask 3.1.3, dateutil 4.0.0. Same nine application library versions.

| | A Standard | B CG base | C CG libs | D Both CG |
|---|---:|---:|---:|---:|
| CVEs (Scout) | 52 | 0 | 52 | 0 |
| Image packages | 153 | 71 | 153 | 71 |
| Content size MB | 50.5 | 28.7 | 50.6 | 28.8 |
| Verified CG app libs | 0/9 | 0/9 | 7/9 | 7/9 |

52 -> 0 detected CVEs, 54% fewer image packages, 43% less image content (A vs D).

![Standard Scout](screenshots/m3-standard-scout.png)

![Full CG dashboard](screenshots/m3-cg-full-dashboard.png)

Dockerfiles: [standard](lab4/standard/Dockerfile.standard) | [CG full](lab4/cg-full/Dockerfile.cg-full)

- CG builder: latest-dev, runtime: latest, copy venv, UID 65532.
- CG library downloads via BuildKit secret (netrc).
- Hit a Blinker hash mismatch – CG rebuild != PyPI wheel hash.

```bash
uv export --locked --no-emit-project --no-dev -o requirements.txt
chainctl libraries update-hashes --parent=andreasson.co.uk --replace requirements.txt
docker build --secret id=netrc,env=NETRC_CONTENTS -f Dockerfile.cg-full -t lab2:cg-full .
docker save lab2:cg-full -o cg-full.tar
chainctl libraries verify "docker-archive:$PWD/cg-full.tar"
```

Hash checking kept on. Need to recheck uv.lock vs updated requirements.

Verified 7/9 via per-package SBOMs. MarkupSafe and python-dateutil not verified; dateutil 4.0.0 upstream. The CG index doesn't mean every package is CG-built.

![Library verification](screenshots/m3-final-verification-cd.png)

My main takeaway – Containers and Libraries solve different problems. A CG base helped with CVEs; Libraries gave control over dependency sources. Same app and versions, no application rewrite. Exact A/C and B/D base digest parity not confirmed.

### Why 52 CVEs with CG Libraries as well?

Good question from Tom during our discussion. C still uses the standard Debian-based Python image. Only the nine application dependencies changed source. Docker Scout scans the whole image, not just those nine libraries.

From my later Lab 4 scan of the standard image (9 HIGH):

| Package | HIGH CVEs |
|---|---:|
| OpenSSL | 3 |
| msgpack | 3 |
| urllib3 | 2 |
| setuptools | 1 |

None of these were among the nine app dependencies I switched to CG Libraries. I haven't mapped all 52 CVEs package by package in A and C, so can't say they were all identical findings.

Three things to distinguish:

- CG-built: rebuilt from source in a controlled build environment. A secure build doesn't necessarily fix vulnerable source code.
- Upstream fallback: upstream artifacts served through CG policy controls. Not necessarily CG-built.
- Remediated Libraries: selected HIGH/CRITICAL CVE fixes backported to supported versions, e.g. `flask==1.1.2+cgr.1` (documentation example, not my test).

```text
Used:       https://libraries.cgr.dev/python/simple/
Not tested: https://libraries.cgr.dev/python-remediated/simple/
```

So no CVE reduction from changing the library source in this particular test, but 7/9 app libs verified as CG-built, plus dependency controls (tested cooldown in Lab 3). Remediation is a separate capability.

Next test: pick a vulnerable Python dependency with an available remediated version, compare on the same base digest, check the advisory/VEX and scanner support.

[CG docs – CVE remediation](https://edu.chainguard.dev/chainguard/libraries/policies-and-security/cve-remediation/) | [Public VEX feed](https://libraries.cgr.dev/openvex/v1/all.json)

## 3. Library policy + AI agents

Existing system policy: malware gate + 7-day upstream cooldown, ENFORCE.

```bash
chainctl libraries policy list --parent=andreasson.co.uk
chainctl libraries policy binding list --parent=andreasson.co.uk
uv pip install --python .venv-cooldown/bin/python --default-index chainguard --no-cache --no-deps "fastapi==0.165.2"
chainctl libraries packages blocked --parent=andreasson.co.uk --ecosystem=PYTHON --package=fastapi --mode=ENFORCE
```

- FastAPI 0.165.2 blocked (cooldown until 13 Dec at time of test).
- Unpinned install -> 0.165.0, allowed upstream.
- Asked Claude to install 0.165.2 using CG only. Failed as expected, no PyPI fallback in this test.
- Custom policy creation denied (missing permission). Didn't test malware detection.

![Cooldown and Claude](screenshots/lab3-cooldown-and-claude-policy.png)

MCP gives the agent context; the registry policy is the actual enforcement point. Agent instructions alone are not a security boundary.

## 4. CI/CD – GitHub Actions

Reused the same two dashboard images. GitHub runners = AMD64, my Mac = ARM64.

```bash
gh workflow run lab4-ci.yml
gh workflow run lab4-security.yml
gh workflow run lab4-libraries.yml
gh workflow run lab4-policy.yml
gh run watch
```

| Test | Standard | CG full |
|---|---|---|
| Build / health check | Pass | Pass |
| HIGH / CRITICAL CVE gate | Fail (9 HIGH) | Pass (0) |
| App libraries verified | 0/9 | 7/9 |

Image archive verification done locally after download from CI.

```bash
gh run download 48158433554 -D ~/chainguard-lab/lab4-verification
```

FastAPI dependency gate: 0.165.0 passed, 0.165.2 failed. CI could not download the blocked version.

![CVE gate](screenshots/lab4b-security-gate.png)

[Library verification](screenshots/lab4c-verification.png) / [Dependency gate](screenshots/lab4d-policy-gate.png) / [Actions runs](https://github.com/UlfAndreasson/chainguard-labs/actions)

Customer: catch the problem before deployment, rather than opening remediation tickets after the fact.

## 5. Signing, SBOM, SLSA

Cosign + crane. Digest, not just a tag. Verified the expected Chainguard release identity.

```bash
CG_REPO="cgr.dev/chainguard/python"
CG_IMAGE="${CG_REPO}@$(crane digest "${CG_REPO}:latest")"
ISSUER=https://token.actions.githubusercontent.com
SIGNER=https://github.com/chainguard-images/images/.github/workflows/release.yaml@refs/heads/main

cosign verify --certificate-oidc-issuer="$ISSUER" --certificate-identity="$SIGNER" "$CG_IMAGE"
CG_ARM_IMAGE="${CG_REPO}@$(crane digest --platform=linux/arm64 "$CG_IMAGE")"
cosign verify-attestation --type https://spdx.dev/Document --certificate-oidc-issuer="$ISSUER" --certificate-identity="$SIGNER" "$CG_ARM_IMAGE"
cosign verify-attestation --type https://slsa.dev/provenance/v1 --certificate-oidc-issuer="$ISSUER" --certificate-identity="$SIGNER" "$CG_ARM_IMAGE"
```

- Signature – who signed it?
- SBOM – what's in it? Signed SPDX, 148 entries.
- SLSA provenance – how was it built? apko v1.5.3, 30 package versions.
- SBOM and provenance: same ARM64 subject digest.
- Standard Python with same verification command: no signatures found.

![Signature verification](screenshots/lab5a-signature-verification.png)

Signed my own dashboard too, using Cosign keys and a local OCI registry. Verified signed app with public key; unsigned app failed verification.

```bash
cosign generate-key-pair
cosign sign --key cosign.key --allow-http-registry --use-signing-config=false --tlog-upload=false "$APP_IMAGE"
cosign verify --key cosign.pub --allow-http-registry --insecure-ignore-tlog=true "$APP_IMAGE"
```

Local test only (HTTP, no Rekor). Base image signatures don't automatically transfer to the app we build.

[CI signature gate](screenshots/lab5e-signature-gate.png) – CG base passed, standard failed. Next pipeline step skipped.

## 6. Kubernetes + Kyverno

Kind on my Mac. Both apps running, 1/1 Ready, zero restarts.

```bash
kind create cluster --name chainguard-lab
kind load docker-image lab2:standard lab2:cg-full --name chainguard-lab
kubectl --context kind-chainguard-lab apply -f lab6/deployments.yaml
kubectl -n lab6 get pods
kubectl -n lab6 port-forward svc/dashboard-cg-full 8092:8080
```

![CG dashboard in Kubernetes](screenshots/lab6b-dashboard-cg-full.png)

Kyverno v1.20 – new ImageValidatingPolicy (namespaced), Deny mode.

```bash
helm repo add kyverno https://kyverno.github.io/kyverno/
helm install kyverno kyverno/kyverno -n kyverno --create-namespace --wait
kubectl apply -f lab6/signature-policy.yaml
kubectl -n lab6-policy get namespacedimagevalidatingpolicies
```

Server-side dry run with CG Python digest -> allowed. Standard Python -> denied.

```text
Image must have a trusted Chainguard release signature.
failed to verify cosign signatures: no signatures found
```

[Policy YAML](lab6/signature-policy.yaml) / [Kyverno install](screenshots/lab6c-kyverno-install.png)

Policy only covers the test namespace and two Python repositories. Existing dashboards unaffected.

## 7. Workspaces + Checks

Starter: 500 vCPU-hours/month each. One concurrent Workspace.

```bash
chainctl develop init --parent andreasson.co.uk
chainctl develop doctor --parent andreasson.co.uk
chainctl develop --parent andreasson.co.uk
```

Remote Wolfi microVM, AMD64, started in 13.5 s. GitHub and Claude connected. Installed the app dependencies again, 7/9 verified; ran Flask, /health HTTP 200.

![Workspace health check](screenshots/lab7c-workspace-health.png)

Checks – tried manual and automatic GitHub PR runs.

```yaml
version: 1
environment:
  packages: [python-3.15, curl]
checks:
  python-syntax:
    cmd: python3 -m compileall -q lab4
  network-denied:
    cmd: [sh, -c, "if curl -fsSI --max-time 10 https://pypi.org/simple/; then exit 1; else echo 'Network request failed as expected'; fi"]
  network-allowed:
    cmd: curl -fsSI --max-time 15 https://pypi.org/simple/
    network:
      egress: [pypi.org]
```

```bash
chainctl checks validate .
chainctl checks explain
chainctl checks run --parent andreasson.co.uk
chainctl checks status 26bf16bf-f652-4942-89b5-eeabafda4d70
chainctl checks logs 26bf16bf-f652-4942-89b5-eeabafda4d70 --parent andreasson.co.uk
```

[PR #1](https://github.com/UlfAndreasson/chainguard-labs/pull/1) – both manual + automatic runs passed.

```text
python-syntax    passed
network-allowed  HTTP/2 200
network-denied   curl: (6) Could not resolve host: pypi.org
```

Initially no PR runs (permission / missing config diagnostics), then queued and eventually passed. No merge needed. Same destination, with and without egress allowlist; DNS failure observed, separate network policy decision logs not checked.

Interesting for AI coding agents too – remote environment, controlled access and same development / CI tooling.

## My take so far

More than just images with fewer CVEs. I can see how the products fit together:

```text
Development / AI       MCP, Workspaces
Dependencies           Libraries, policies
Build                  Containers, Wolfi
CI/CD                  Checks, CVE gates
Artifact trust         Signatures, SBOM, SLSA
Deployment             Admission control
```

From an SE perspective I'd start with a real customer problem, e.g. CVE remediation, measure the difference on their own workloads, then look at dependency risk and the wider build/deploy process. Less time spent maintaining images and fixing vulnerabilities; more time for developers.

A few things to remember / look at next:
- 0 CVEs = scanner result at that point, not zero risk.
- Factory and VEX, custom library policies, production signing.
- CVE scan and signed provenance are different controls.
- This was a lab, not a production deployment.

[Short notes](LAB-NOTES.md) | [Full original lab log](https://github.com/UlfAndreasson/chainguard-labs/blob/original-before-cleanup/README.md)
