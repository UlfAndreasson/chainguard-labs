# Chainguard – hands-on labs

Ulf Andreasson | 6–8 Dec 2026

My objective wasn't just to understand the individual Chainguard products, but how they work together across the software development lifecycle and what value they bring to an enterprise customer. I built a small Python/Flask application as the foundation for most of my testing, with Claude and ChatGPT helping me with the code and troubleshooting.

Started with containers and CVEs, then moved on to libraries, policies, CI/CD, signing, Kubernetes and finally Workspaces and Checks.

## 1. Containers (M1)

### A. Nginx – standard vs Chainguard

Wanted to see the difference without changing the application. Pulled both images, started two containers and tested HTTP.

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

### B. Small Python / Flask application

Next: A small simple app rather than just a ready-made Nginx image. 

- Standard Python base vs Chainguard multi-stage build.
- Both used PyPI, not CG Libraries.
- Same app, both /health endpoints worked.

```bash
docker build -f Dockerfile.standard -t se-lab:standard .
docker scout quickview se-lab:standard

docker build -f Dockerfile.cg -t se-lab:cg .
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

Lab 4 scan: 9 HIGH findings in standard Python – 3 OpenSSL (Debian), 3 msgpack, 2 urllib3 and 1 setuptools (Python packages). The latter three were not among my nine app dependencies; exact origin within the image not checked.

In Lab 2, the CG multi-stage build used `python -m venv --without-pip /venv`, leaving builder pip tooling behind. Switching to CG Libraries alone doesn't replace the base OS or its bundled Python tooling.

Customer: smaller attack surface, less image maintenance and CVE remediation. Need to check app compatibility (ports, permissions, shell and debugging tools). 0 CVEs does not mean all security policies pass.

## 2. Libraries + MCP

### Getting started

```bash
brew install chainguard-dev/tap/chainctl
chainctl auth login --social-login email
chainctl auth configure-docker
chainctl libraries entitlements list --parent=andreasson.co.uk

brew install uv
```

Starter: Python, Java, JS, Go and .NET. CG + upstream.
Claude Code MCP – docs, OCI, API and skills.

```bash
claude mcp add --transport http --scope local cg-docs https://mcp.edu.chainguard.dev/mcp
claude mcp list
```

Used chainctl tokens / headersHelper for the authenticated MCP servers. Claude made calls to all four. Libraries CVE API calls didn't work on my account.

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

CG-built = securely rebuilt from source, not necessarily CVE-patched. Upstream fallback = original packages served through CG policy controls. [Remediated Libraries](https://edu.chainguard.dev/chainguard/libraries/policies-and-security/cve-remediation/) = selected CVE fixes backported to existing versions. Used the normal Python index above, not `python-remediated/simple/`. Remediation and [VEX](https://libraries.cgr.dev/openvex/v1/all.json) still to test.

### Same application, four different builds (M3)

Flask dashboard + date validation API. Python 3.15.2, Flask 3.1.3, dateutil 4.0.0. Same nine application library versions.

| | A Standard | B CG base | C CG libs | D Both CG |
|---|---:|---:|---:|---:|
| CVEs (Scout) | 52 | 0 | 52 | 0 |
| Image packages | 153 | 71 | 153 | 71 |
| Content size MB | 50.5 | 28.7 | 50.6 | 28.8 |
| Verified CG app libs | 0/9 | 0/9 | 7/9 | 7/9 |

52 -> 0 detected CVEs, 54% fewer image packages, 43% less image content (A vs D).

Std and CG libs both had 52 CVEs. Same standard Python/OS base type; only the source of the nine app dependencies changed. None of the four packages with HIGH findings in Lab 4 (OpenSSL, msgpack, urllib3, setuptools) were among those nine. Haven't compared all 52 findings individually.

![Full CG dashboard](screenshots/m3-cg-full-dashboard.png)

Start in the repo root. All four directories have the app, Dockerfile and pinned requirements.

**A – Standard Python + PyPI**

```bash
cd lab2/standard
docker build -f Dockerfile.standard -t lab2:standard .
docker run -d --rm --name lab2-standard -p 127.0.0.1:8081:8080 lab2:standard
docker scout quickview lab2:standard
```

**B – CG Python + PyPI**

```bash
cd ../cg-containers
docker build -f Dockerfile.cg -t lab2:cg-containers .
docker run -d --rm --name lab2-cg-containers -p 127.0.0.1:8082:8080 lab2:cg-containers
docker scout quickview lab2:cg-containers
```

CG builder: latest-dev, runtime: latest, copy venv, UID 65532.

**CG Libraries authentication (C + D, once)**

```bash
eval "$(chainctl auth pull-token create --parent=andreasson.co.uk --repository=python --name=lab2-retest --ttl=24h --output=env)"
export NETRC_CONTENTS="$(printf 'machine libraries.cgr.dev\nlogin %s\npassword %s\n' "$CHAINGUARD_PYTHON_IDENTITY_ID" "$CHAINGUARD_PYTHON_TOKEN")"
```

Use a fresh token name if needed. BuildKit passes netrc as a secret, not an image layer.

**C – Standard Python + CG Libraries**

```bash
cd ../cg-libraries
docker build --secret id=netrc,env=NETRC_CONTENTS -f Dockerfile.cg-libraries -t lab2:cg-libraries .
docker run -d --rm --name lab2-cg-libraries -p 127.0.0.1:8083:8080 lab2:cg-libraries
docker scout quickview lab2:cg-libraries
```

**D – CG Python + CG Libraries**

```bash
cd ../cg-full
docker build --secret id=netrc,env=NETRC_CONTENTS -f Dockerfile.cg-full -t lab2:cg-full .
docker run -d --rm --name lab2-cg-full -p 127.0.0.1:8084:8080 lab2:cg-full
docker scout quickview lab2:cg-full
unset NETRC_CONTENTS
```

Originally hit a Blinker hash mismatch in D. Used `chainctl libraries update-hashes --parent=andreasson.co.uk --replace requirements.txt`, then copied the corrected requirements to C. Both now have the same corrected hashes in GitHub; no need to redo this for a normal rebuild. Hash checking stays on. Lockfile consistency not rechecked.

**Verify all four images**

```bash
cd "$(mktemp -d)"
for variant in standard cg-containers cg-libraries cg-full; do
  docker save "lab2:$variant" -o "$variant.tar"
  chainctl libraries verify "docker-archive:$PWD/$variant.tar"
done
```

For detailed CVE output: `docker scout cves lab2:standard` (or any of the other tags). Stop earlier lab containers if their names or ports are already in use. These are replay steps using the saved files; original results below/above are from 7–8 Dec, not a new scan.

Verified 7/9 via per-package SBOMs. MarkupSafe and python-dateutil not verified; dateutil 4.0.0 upstream. The CG index doesn't mean every package is CG-built.

![Library verification](screenshots/m3-final-verification-cd.png)

What I found interesting is that Containers and Libraries address different parts of the software supply chain. Containers reduced the number of packages and detected vulnerabilities, while Libraries gave me greater visibility into where my dependencies came from. For a customer: less vulnerability remediation, less operational overhead and greater confidence in the software being deployed. Same app and versions, no application rewrite. Exact A/C and B/D base digest parity not confirmed.

## 3. Library policy + AI agents

Existing system policy: malware gate + 7-day upstream cooldown, ENFORCE.

```bash
chainctl libraries policy list --parent=andreasson.co.uk
chainctl libraries policy binding list --parent=andreasson.co.uk
uv venv .venv-cooldown --python 3.15.2
```

Requested version (negative test):

```bash
uv pip install --python .venv-cooldown/bin/python --default-index chainguard --no-cache --no-deps "fastapi==0.165.2"
chainctl libraries packages blocked --parent=andreasson.co.uk --ecosystem=PYTHON --package=fastapi --mode=ENFORCE
```

0.165.2 blocked (cooldown until 13 Dec at time of test).

Unpinned version (positive test):

```bash
uv pip install --python .venv-cooldown/bin/python --default-index chainguard --no-cache --no-deps fastapi
uv pip list --python .venv-cooldown/bin/python
chainctl libraries cache list --ecosystem=PYTHON --package=fastapi
```

0.165.0 installed, allowed upstream.

Claude / custom policy:
- Asked Claude to install 0.165.2 using CG only. Failed as expected, no PyPI fallback in this test.
- Custom policy creation denied (missing permission). Didn't test malware detection.

![Cooldown and Claude](screenshots/lab3-cooldown-and-claude-policy.png)

MCP gives the agent context, but security is enforced at the package registry level. We don't have to rely entirely on developers or AI agents making the right decisions. I see this becoming increasingly important as organisations adopt AI-assisted software development. Agent instructions alone are not a security boundary.

## 4. CI/CD – GitHub Actions

Reused the same two dashboard images. GitHub runners = AMD64, my Mac = ARM64.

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
gh run download 48158433554 -D ~/chainguard-lab/lab4-verification
cd ~/chainguard-lab/lab4-verification
chainctl libraries verify "docker-archive:$PWD/lab4-standard/standard.tar"
chainctl libraries verify "docker-archive:$PWD/lab4-cg-full/cg-full.tar"
```

Verified locally after downloading CI artifacts: 0/9 vs 7/9.

D – Dependency gate

```bash
gh workflow run lab4-policy.yml
gh run watch
chainctl libraries packages blocked --parent=andreasson.co.uk --ecosystem=PYTHON --package=fastapi --mode=ENFORCE
```

FastAPI 0.165.0 passed, 0.165.2 failed. CI could not download the blocked version.

| Test | Standard | CG full |
|---|---|---|
| Build / health check | Pass | Pass |
| HIGH / CRITICAL CVE gate | Fail (9 HIGH) | Pass (0) |
| App libraries verified | 0/9 | 7/9 |

![CVE gate](screenshots/lab4b-security-gate.png)

[Library verification](screenshots/lab4c-verification.png) / [Dependency gate](screenshots/lab4d-policy-gate.png) / [Actions runs](https://github.com/UlfAndreasson/chainguard-labs/actions)

Both versions built and ran successfully, but only the CG version passed the vulnerability gate. For a customer, this means catching problems before deployment rather than opening remediation tickets afterwards.

## 5. Signing, SBOM, SLSA

Cosign + crane. Digest, not just a tag. Verified the expected Chainguard release identity.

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

Signed my own dashboard too, using Cosign keys and a local OCI registry. Verified signed app with public key; unsigned app failed verification.

```bash
cosign generate-key-pair

cosign sign --key cosign.key --allow-http-registry --use-signing-config=false --tlog-upload=false "$APP_IMAGE"
cosign verify --key cosign.pub --allow-http-registry --insecure-ignore-tlog=true "$APP_IMAGE"

cosign verify --key cosign.pub --allow-http-registry --insecure-ignore-tlog=true "$STD_IMAGE"
```

Local test only (HTTP, no Rekor). Base image signatures don't automatically transfer to the app we build.

CI signature gate:

```bash
gh workflow run lab5-signature.yml
gh run watch
```

[CI signature gate](screenshots/lab5e-signature-gate.png) – CG base passed, standard failed. Next pipeline step skipped.

## 6. Kubernetes + Kyverno

Kind on my Mac. Both apps running, 1/1 Ready, zero restarts.

```bash
kind create cluster --name chainguard-lab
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
helm install kyverno kyverno/kyverno -n kyverno --create-namespace --wait
kubectl -n kyverno get deployments,pods

kubectl apply -f lab6/signature-policy.yaml
kubectl -n lab6-policy get namespacedimagevalidatingpolicies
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
chainctl develop init --parent andreasson.co.uk
chainctl develop doctor --parent andreasson.co.uk

chainctl develop --parent andreasson.co.uk
```

Remote Wolfi microVM, AMD64, started in 13.5 s. GitHub and Claude connected.

Inside Workspace (CG index credentials configured separately):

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
chainctl checks status 0a42be27-e34f-4b29-879a-a7a04fc3d209 --watch

chainctl checks status 'UlfAndreasson/chainguard-labs#1' --parent andreasson.co.uk
chainctl checks status 26bf16bf-f652-4942-89b5-eeabafda4d70 --watch
chainctl checks logs 26bf16bf-f652-4942-89b5-eeabafda4d70 --parent andreasson.co.uk
```

[PR #1](https://github.com/UlfAndreasson/chainguard-labs/pull/1) – both manual + automatic runs passed.

```text
python-syntax    passed
network-allowed  HTTP/2 200
network-denied   curl: (6) Could not resolve host: pypi.org
```

Initially no PR runs (permission / missing config diagnostics), then queued and eventually passed. No merge needed. Same destination, with and without egress allowlist; DNS failure observed, separate network policy decision logs not checked.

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
