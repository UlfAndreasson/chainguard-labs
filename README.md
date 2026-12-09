# Chainguard – hands-on labs

Ulf Andreasson | 6–8 Dec 2026

My objective was to look at Chainguard products, but also see how they work together and what value they bring to an enterprise customer. I stood up a small Python/Flask app for most of my testing, with Claude and ChatGPT helping me.

Started with containers and CVEs, then moved on to libraries, policies, CI/CD, signing, Kubernetes and finally Workspaces and Checks.

## Setup

Mac with Docker Desktop (including Scout), Homebrew, GitHub CLI and Claude Code. Clone the repo and keep the path for the following commands.

```bash
git clone https://github.com/UlfAndreasson/chainguard-labs.git
cd chainguard-labs
export LAB_ROOT="$PWD"
export CG_ORG="andreasson.co.uk" # replace with your own CG organisation
```

All results and screenshots below are from my 6–8 Dec tests. Some local sources were reconstructed afterwards (see the individual lab READMEs). New builds may give different CVE counts, image sizes and library coverage as tags, packages and scanner data change. The cooldown test is time-limited.

## 1. Containers (M1)

### A. Nginx – standard vs Chainguard

Compared the standard Nginx image with Chainguard Nginx. Pulled both images, started two containers and tested HTTP.

```bash
docker pull nginx:latest
docker run -d --rm --name nginx-standard -p 8081:80 nginx:latest
curl -I http://localhost:8081

docker pull chainguard/nginx:latest
docker run -d --rm --name nginx-cg -p 8082:8080 chainguard/nginx:latest
curl -I http://localhost:8082
```

Both HTTP 200, both Nginx 1.31.10. Different internal ports (80 vs 8080).

```bash
docker scout cves nginx:latest
docker inspect --format '{{.Config.User}}' nginx-standard
docker exec nginx-standard /bin/sh -c 'id'

docker scout cves chainguard/nginx:latest
docker inspect --format '{{.Config.User}}' nginx-cg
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

Free the ports for Lab 2:

```bash
docker stop nginx-standard nginx-cg
```

### B. Small Python / Flask application

Next: A small simple app rather than just a ready-made Nginx image. Standard Python base vs Chainguard multi-stage build and both used PyPI, not CG Libraries. Same app, both /health endpoints worked.

```bash
cd "$LAB_ROOT/lab1"

docker build -f Dockerfile.standard -t se-lab:standard .
docker run -d --rm --name se-lab-standard -p 127.0.0.1:8086:8080 se-lab:standard
curl -fsS --retry 5 --retry-all-errors http://localhost:8086/health
docker scout quickview se-lab:standard

docker build -f Dockerfile.cg -t se-lab:cg .
docker run -d --rm --name se-lab-cg -p 127.0.0.1:8087:8080 se-lab:cg
curl -fsS --retry 5 --retry-all-errors http://localhost:8087/health
docker scout quickview se-lab:cg
```

| | Standard | CG base |
|---|---:|---:|
| CVEs | 39 | 0 |
| Packages | 149 | 69 |
| Scout health | D (50%) | B (78%) |
| Scout policies passed | 3/7 | 5/7 |

Where do the CVEs come from?
- OS packages: Debian vs Wolfi (e.g. OpenSSL, glibc).
- Python runtime and tooling: Python, pip and bundled libraries.
- App dependencies: Flask, Jinja2, etc. Both builds used PyPI in this test.

In Lab 2, the CG multi-stage build used `python -m venv --without-pip /venv`, leaving builder pip tooling behind. Switching to CG Libraries alone doesn't replace the base OS or its bundled Python tooling.

Customer: smaller attack surface, less image maintenance and CVE remediation. Need to check app compatibility (ports, permissions, shell and debugging tools). 0 CVEs does not mean all security policies pass.

## 2. Libraries + MCP

### Getting started

```bash
brew install chainguard-dev/tap/chainctl uv
chainctl auth login --social-login email
chainctl auth configure-docker
chainctl libraries entitlements list --parent="$CG_ORG"
```

Starter: Python, Java, JS, Go and .NET. CG + upstream.

Claude Code MCP – docs, OCI, API and skills (local scope). Example for docs and authenticated API:

```bash
cd "$LAB_ROOT/lab2/m1"
claude mcp add --transport http --scope local cg-docs https://mcp.edu.chainguard.dev/mcp
chainctl auth login --social-login email --audience=https://console-api.enforce.dev/mcp
claude mcp add-json cg-api '{"type":"http","url":"https://console-api.enforce.dev/mcp","headersHelper":"echo \"{\\\"Authorization\\\": \\\"Bearer $(chainctl auth token --audience=https://console-api.enforce.dev/mcp)\\\"}\""}' --scope local
claude mcp list
```

Same token/headersHelper setup for cg-oci (`https://cgr.dev/mcp`) and cgr-skills (`https://skills.cgr.dev/mcp`). In Claude, ask about the available CG Python images and your Libraries entitlements using MCP.

![MCP calls](screenshots/m1-mcp-calls.png)

### Python dependencies

Configured uv to use Chainguard Libraries instead of PyPI (already in `lab2/m1/pyproject.toml`).

Authenticate once for Labs 2–4 (refresh when the token expires):

```bash
eval "$(chainctl auth pull-token create --parent="$CG_ORG" --repository=python --name="lab-$(date +%s)" --ttl=24h --output=env)"
export UV_INDEX_CHAINGUARD_USERNAME="$CHAINGUARD_PYTHON_IDENTITY_ID"
export UV_INDEX_CHAINGUARD_PASSWORD="$CHAINGUARD_PYTHON_TOKEN"
export NETRC_CONTENTS="$(printf 'machine libraries.cgr.dev\nlogin %s\npassword %s\n' "$CHAINGUARD_PYTHON_IDENTITY_ID" "$CHAINGUARD_PYTHON_TOKEN")"
```

Keep these values in your shell, not in Git.

```toml
[[tool.uv.index]]
name = "chainguard"
url = "https://libraries.cgr.dev/python/simple/"
default = true
authenticate = "always"
```

```bash
cd "$LAB_ROOT/lab2/m1"
uv lock --no-cache
uv sync --locked --no-dev --no-cache
chainctl libraries verify --detailed .venv/
```

First M1 test: 8/9 libraries verified as CG-built. [M1 dashboard build/run](lab2/m1/README.md).

- **CG-built:** Securely rebuilt from source.
- **Upstream:** Original packages served through CG policy controls.
- **Remediated:** Libraries with backported CVE fixes (not tested yet).

### Same application, four different builds (M3)

Flask dashboard + date validation API. Python 3.15.2, Flask 3.1.3, dateutil 4.0.0. Same nine application library versions.

| | A Standard | B CG base | C CG libs | D Both CG |
|---|---:|---:|---:|---:|
| CVEs (Scout) | 52 | 0 | 52 | 0 |
| Image packages | 153 | 71 | 153 | 71 |
| Content size MB | 50.5 | 28.7 | 50.6 | 28.8 |
| Verified CG app libs | 0/9 | 0/9 | 7/9 | 7/9 |

52 -> 0 detected CVEs, 54% fewer image packages, 43% less image content (A vs D).

The difference between Standard and CG Libraries is the source of the application libraries (PyPI vs Chainguard Libraries), while both use the same standard Python/Debian base type. This explains why both had 52 CVEs, despite 7/9 application libraries being verified as CG-built. None of the four packages with HIGH findings in Lab 4 (OpenSSL, msgpack, urllib3, setuptools) were among those nine. Haven't compared all 52 findings individually.

![Full CG dashboard](screenshots/m3-cg-full-dashboard.png)

All four directories contain the app, Dockerfile and pinned requirements. Open each dashboard on its local port after starting it.

**A – Standard Python + PyPI**

```bash
cd "$LAB_ROOT/lab2/standard"
docker build -f Dockerfile.standard -t lab2:standard .
docker run -d --rm --name lab2-standard -p 127.0.0.1:8081:8080 lab2:standard
curl -fsS --retry 5 --retry-all-errors http://localhost:8081/health
docker scout quickview lab2:standard
```

**B – CG Python + PyPI**

```bash
cd "$LAB_ROOT/lab2/cg-containers"
docker build -f Dockerfile.cg -t lab2:cg-containers .
docker run -d --rm --name lab2-cg-containers -p 127.0.0.1:8082:8080 lab2:cg-containers
curl -fsS --retry 5 --retry-all-errors http://localhost:8082/health
docker scout quickview lab2:cg-containers
```

CG builder: latest-dev, runtime: latest, copy venv, UID 65532.

C and D use the BuildKit netrc secret set above. Both already have CG-compatible hashes in requirements.txt; keep hash checking enabled.

**C – Standard Python + CG Libraries**

```bash
cd "$LAB_ROOT/lab2/cg-libraries"
docker build --secret id=netrc,env=NETRC_CONTENTS -f Dockerfile.cg-libraries -t lab2:cg-libraries .
docker run -d --rm --name lab2-cg-libraries -p 127.0.0.1:8083:8080 lab2:cg-libraries
curl -fsS --retry 5 --retry-all-errors http://localhost:8083/health
docker scout quickview lab2:cg-libraries
```

**D – CG Python + CG Libraries**

```bash
cd "$LAB_ROOT/lab2/cg-full"
docker build --secret id=netrc,env=NETRC_CONTENTS -f Dockerfile.cg-full -t lab2:cg-full .
docker run -d --rm --name lab2-cg-full -p 127.0.0.1:8084:8080 lab2:cg-full
curl -fsS --retry 5 --retry-all-errors http://localhost:8084/health
docker scout quickview lab2:cg-full
unset NETRC_CONTENTS
```

**Verify all four images**

```bash
cd "$(mktemp -d)"
for variant in standard cg-containers cg-libraries cg-full; do
  docker save "lab2:$variant" -o "$variant.tar"
  chainctl libraries verify "docker-archive:$PWD/$variant.tar"
done
```

For detailed CVE output: `docker scout cves lab2:standard` (or any of the other tags). Dashboards: http://localhost:8081/ to http://localhost:8084/. If rerunning, stop earlier containers with the same names first.

Verified 7/9 via per-package SBOMs. MarkupSafe and python-dateutil not verified; dateutil 4.0.0 upstream. 

![Library verification](screenshots/m3-final-verification-cd.png)

What I found interesting is that Containers and Libraries address different parts of the software supply chain. Containers reduced the number of packages and detected vulnerabilities, while Libraries gave me greater visibility into where my dependencies came from. For a customer: less vulnerability remediation, less operational overhead and greater confidence in the software being deployed. Same app and versions, no application rewrite. Exact A/C and B/D base digest parity not confirmed.

## 3. Library policy + AI agents

Existing system policy: malware gate + 7-day upstream cooldown, ENFORCE. Use the Python index credentials from Lab 2. FastAPI versions below are the original 8 Dec example. After the cooldown expires (13 Dec), select a new benign upstream release within the cooldown window and a known allowed version.

```bash
cd "$LAB_ROOT/lab3"
chainctl libraries policy list --parent="$CG_ORG"
chainctl libraries policy binding list --parent="$CG_ORG"
uv venv .venv-cooldown --python 3.15.2
```

Requested version (negative test):

```bash
uv pip install --python .venv-cooldown/bin/python --default-index chainguard --no-cache --no-deps "fastapi==0.165.2"
chainctl libraries packages blocked --parent="$CG_ORG" --ecosystem=PYTHON --package=fastapi --mode=ENFORCE
```

0.165.2 blocked (cooldown until 13 Dec at time of test).

Unpinned version (positive test):

```bash
uv pip install --python .venv-cooldown/bin/python --default-index chainguard --no-cache --no-deps fastapi
uv pip list --python .venv-cooldown/bin/python
chainctl libraries cache list --ecosystem=PYTHON --package=fastapi
```

0.165.0 installed, allowed upstream.

Claude Code: run `claude` in lab3 (includes CLAUDE.md). Ask it to install the blocked version in .venv-cooldown using uv and the configured CG index, no dependencies or fallback to PyPI. Expected: blocked, existing environment unchanged.

Custom policies and malware detection not demonstrated.

![Cooldown and Claude](screenshots/lab3-cooldown-and-claude-policy.png)

MCP gives the agent context, but security is enforced at the package registry level. We don't have to rely entirely on developers or AI agents making the right decisions. I see this becoming increasingly important as organisations adopt AI-assisted software development. Agent instructions alone are not a security boundary.

## 4. CI/CD – GitHub Actions

Reused the same two dashboard images. GitHub runners = AMD64, my Mac = ARM64.

From the repo root, with GitHub CLI authenticated, Actions enabled and a valid CG pull token (Lab 2):

```bash
cd "$LAB_ROOT"
printf '%s' "$CHAINGUARD_PYTHON_IDENTITY_ID" | gh secret set CG_PYTHON_IDENTITY
printf '%s' "$CHAINGUARD_PYTHON_TOKEN" | gh secret set CG_PYTHON_TOKEN
gh secret set DOCKERHUB_USER
gh secret set DOCKERHUB_TOKEN
```

Enter your Docker Hub username and read-only access token when prompted. Select the newly triggered run when using `gh run watch`. Refresh the CG secrets when the pull token expires.

A – Build + runtime

```bash
gh workflow run lab4-ci.yml
gh run watch
```

Both builds and health checks passed.

B – CVE gate (HIGH / CRITICAL)

```bash
gh workflow run lab4-security.yml
gh run watch
```

Standard failed (9 HIGH), CG full passed (0).

C – Library verification

```bash
gh workflow run lab4-libraries.yml
gh run watch
gh run list --workflow lab4-libraries.yml --limit 3
# Set RUN_ID to the new completed run ID from the list.
printf 'Run ID: '
read -r RUN_ID
VERIFY_DIR="$(mktemp -d)"
gh run download "$RUN_ID" -D "$VERIFY_DIR"
cd "$VERIFY_DIR"
chainctl libraries verify "docker-archive:$PWD/lab4-standard/standard.tar"
chainctl libraries verify "docker-archive:$PWD/lab4-cg-full/cg-full.tar"
```

Verified locally after downloading CI artifacts: 0/9 vs 7/9.

D – Dependency gate

```bash
cd "$LAB_ROOT"
gh workflow run lab4-policy.yml
gh run watch
chainctl libraries packages blocked --parent="$CG_ORG" --ecosystem=PYTHON --package=fastapi --mode=ENFORCE
```

FastAPI 0.165.0 passed, 0.165.2 failed. CI could not download the blocked version. For a later repeat, update the version matrix in `.github/workflows/lab4-policy.yml` to the allowed/blocked versions from Lab 3 and push it on a test branch; trigger with `gh workflow run lab4-policy.yml --ref <branch>`.

| Test | Standard | CG full |
|---|---|---|
| Build / health check | Pass | Pass |
| HIGH / CRITICAL CVE gate | Fail (9 HIGH) | Pass (0) |
| App libraries verified | 0/9 | 7/9 |

![CVE gate](screenshots/lab4b-security-gate.png)

[Library verification](screenshots/lab4c-verification.png) / [Dependency gate](screenshots/lab4d-policy-gate.png) / [Actions runs](https://github.com/UlfAndreasson/chainguard-labs/actions)

Both versions built and ran successfully, but only the CG version passed the vulnerability gate. This means, in real life, catching problems before deployment rather than opening tickets afterwards :-) 

## 5. Signing, SBOM, SLSA

Cosign + crane. Digest, not just a tag. Verified the expected Chainguard release identity.

```bash
brew install cosign crane jq
cd "$LAB_ROOT/lab5"
```

```bash
CG_REPO="cgr.dev/chainguard/python"
CG_IMAGE="${CG_REPO}@$(crane digest "${CG_REPO}:latest")"
ISSUER=https://token.actions.githubusercontent.com
SIGNER=https://github.com/chainguard-images/images/.github/workflows/release.yaml@refs/heads/main

cosign verify --certificate-oidc-issuer="$ISSUER" --certificate-identity="$SIGNER" "$CG_IMAGE"
```

Signature – who signed it? Verified.

Signed SBOM – what's in it?

```bash
CG_ARM_IMAGE="${CG_REPO}@$(crane digest --platform=linux/arm64 "$CG_IMAGE")"
cosign verify-attestation --type https://spdx.dev/Document --certificate-oidc-issuer="$ISSUER" --certificate-identity="$SIGNER" "$CG_ARM_IMAGE"
```

Signed SPDX, 148 entries.

SLSA provenance – how was it built?

```bash
cosign verify-attestation --type https://slsa.dev/provenance/v1 --certificate-oidc-issuer="$ISSUER" --certificate-identity="$SIGNER" "$CG_ARM_IMAGE"
```

apko v1.5.3, 30 package versions. SBOM and provenance: same ARM64 subject digest.

Negative test:

```bash
cosign verify --certificate-oidc-issuer="$ISSUER" --certificate-identity="$SIGNER" docker.io/library/python:3.15.2-slim
```

No signatures found.

![Signature verification](screenshots/lab5a-signature-verification.png)

Signed my own dashboard too, using Cosign keys and a local OCI registry. The script starts the registry, pushes the two Lab 2 images, signs CG full, and verifies both.

```bash
cd "$LAB_ROOT/lab5"
bash sign-local.sh
```

Enter a password for the lab key. Signed app verifies, unsigned app fails (expected final non-zero exit). Local test only (HTTP, no Rekor). Base image signatures don't automatically transfer to the app we build.

CI signature gate:

```bash
cd "$LAB_ROOT"
gh workflow run lab5-signature.yml
gh run watch
```

[CI signature gate](screenshots/lab5e-signature-gate.png) – CG base passed, standard failed. Next pipeline step skipped.

## 6. Kubernetes + Kyverno

Kind on my Mac. Both apps running, 1/1 Ready, zero restarts.

```bash
brew install kind kubectl helm
cd "$LAB_ROOT"
kind create cluster --name chainguard-lab
kubectl config use-context kind-chainguard-lab
kubectl --context kind-chainguard-lab wait --for=condition=Ready nodes --all --timeout=180s
kind load docker-image lab2:standard lab2:cg-full --name chainguard-lab

kubectl --context kind-chainguard-lab apply -f lab6/deployments.yaml
kubectl -n lab6 rollout status deployment/dashboard-standard
kubectl -n lab6 rollout status deployment/dashboard-cg-full
kubectl -n lab6 get pods
```

Separate terminal tabs:

```bash
kubectl -n lab6 port-forward svc/dashboard-standard 8091:8080
```

```bash
kubectl -n lab6 port-forward svc/dashboard-cg-full 8092:8080
```

![CG dashboard in Kubernetes](screenshots/lab6b-dashboard-cg-full.png)

Kyverno v1.20 – new ImageValidatingPolicy (namespaced), Deny mode.

```bash
helm repo add kyverno https://kyverno.github.io/kyverno/
helm install kyverno kyverno/kyverno --version 3.10.0 --kube-context kind-chainguard-lab -n kyverno --create-namespace --wait --timeout 5m
kubectl -n kyverno get deployments,pods

kubectl apply -f lab6/signature-policy.yaml
kubectl -n lab6-policy wait --for=condition=Ready namespacedimagevalidatingpolicy/verify-chainguard-signature --timeout=120s
```

CG Python (server-side dry run):

```bash
kubectl -n lab6-policy run signed-python \
  --image=cgr.dev/chainguard/python@sha256:132d5a4bcae283946e429b5f727acd8e13188c56d8cc0dc86a9c4e4c7be50797 \
  --restart=Never --dry-run=server
```

Allowed.

Standard Python:

```bash
kubectl -n lab6-policy run unsigned-python \
  --image=docker.io/library/python:3.15.2-slim \
  --restart=Never --dry-run=server
```

Denied.

```text
Image must have a trusted Chainguard release signature.
failed to verify cosign signatures: no signatures found
```

[Policy YAML](lab6/signature-policy.yaml) / [Kyverno install](screenshots/lab6c-kyverno-install.png)

Policy only covers the test namespace and two Python repositories. Existing dashboards unaffected.

Together with the CI gates, signature, SBOM and provenance verification in Labs 4–5, this shows how customers can introduce security controls throughout the pipeline, from dependency selection to deployment.

## 7. Workspaces + Checks

Starter: 500 vCPU-hours/month each. One concurrent Workspace.

```bash
cd "$LAB_ROOT"
chainctl develop init --parent "$CG_ORG"
chainctl develop doctor --parent "$CG_ORG"

chainctl develop --parent "$CG_ORG"
```

Link GitHub / Claude during setup; enable Checks and Workspaces for the lab repo. My remote Wolfi microVM (AMD64) started in 13.5 s.

Inside Workspace, set CG_ORG to your organisation, create a fresh short-lived Python pull token and export the two UV_INDEX_CHAINGUARD variables as in Lab 2. Then:

```bash
cd /work/lab4/cg-full
uv venv .venv --python 3.15 --no-python-downloads
uv pip install --python .venv/bin/python --default-index chainguard --require-hashes --no-cache -r requirements.txt
chainctl libraries verify --detailed .venv/
```

7/9 verified.

```bash
APP_HOST=127.0.0.1 .venv/bin/python app.py &
APP_PID=$!
sleep 2
curl -fsS http://127.0.0.1:8080/health
kill "$APP_PID"
```

HTTP 200.

![Workspace health check](screenshots/lab7c-workspace-health.png)

Checks – manual run + automatic GitHub PR. Use the saved [ci.yaml](lab7/ci.yaml): Python compile, default-deny network test, and explicitly allowed PyPI egress.

Back on the Mac (outside Workspace), start from a clean main branch:

```bash
cd "$LAB_ROOT"
git switch main
git pull --ff-only
git switch -c "checks-retest-$(date +%s)"
mkdir -p .chainguard
cp lab7/ci.yaml .chainguard/ci.yaml
chainctl checks validate .
chainctl checks explain
```

For automatic PR integration:

```bash
git add .chainguard/ci.yaml
git commit -m "Test Chainguard Checks"
git push -u origin HEAD
gh pr create --base main --title "Test Chainguard Checks" --body "Python syntax and network egress tests"
```

Manual run on the same branch:

```bash
chainctl checks run --parent "$CG_ORG"
```

Use the new run ID to inspect status/logs. Inspect the new PR checks. My original [PR #1](https://github.com/UlfAndreasson/chainguard-labs/pull/1) – both manual + automatic runs passed.

```text
python-syntax    passed
network-allowed  HTTP/2 200
network-denied   curl: (6) Could not resolve host: pypi.org
```

Same destination, with and without egress allowlist. DNS failure observed; separate network policy decision logs not checked.

With Workspaces I could develop and run the same app remotely. With Checks I tested both manual execution and automatic PR integration, with and without explicit network access. Particularly interesting given the security challenges around AI coding agents and traditional CI environments.

## My take so far

My biggest takeaway is that Chainguard is much more than container images with zero detected CVEs. It's about establishing trust and reducing risk across the software supply chain, while allowing developers to focus on building applications rather than maintaining infrastructure and fixing vulnerabilities.

How I see the products fitting together:

```text
Development / AI       MCP, Workspaces
Dependencies           Libraries, policies
Build                  Containers, Wolfi
CI/CD                  Checks, CVE gates
Artifact trust         Signatures, SBOM, SLSA
Deployment             Admission control
```

From a Sales Engineering perspective, I'd start with a tangible customer problem, such as container vulnerabilities, demonstrate measurable value on their own workloads, and then expand the conversation into Libraries, development environments and CI security. That's what I find particularly interesting, both from a technical and a GTM perspective.

A few things to remember / look at next:
- 0 CVEs = scanner result at that point, not zero risk.
- Factory and VEX, custom library policies, production signing.
- CVE scan and signed provenance are different controls.
- This was a lab, not a production deployment.

[Short notes](LAB-NOTES.md) | [Full original lab log](https://github.com/UlfAndreasson/chainguard-labs/blob/original-before-cleanup/README.md)
