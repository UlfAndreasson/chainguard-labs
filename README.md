# Chainguard labs

Personal lab notes - December 2026

Mac M1 and M3, Docker Desktop, Docker Scout, Claude Code, uv and chainctl.

## Lab 1 - Containers (M1)

Pulled and compared the normal Nginx image and Chainguard Nginx.

```bash
docker pull nginx:latest
docker pull chainguard/nginx:latest
docker run -d --rm --name nginx-standard -p 8081:80 nginx:latest
docker run -d --rm --name nginx-cg -p 8082:8080 chainguard/nginx:latest
curl -I http://localhost:8081
curl -I http://localhost:8082
docker scout cves nginx:latest
docker scout cves chainguard/nginx:latest
docker inspect --format '{{.Config.User}}' nginx-standard
docker inspect --format '{{.Config.User}}' nginx-cg
docker exec nginx-standard /bin/sh -c 'id'
docker exec nginx-cg /bin/sh -c 'id'
```

Both returned HTTP 200 and Nginx 1.31.10.

| Result | Standard | Chainguard |
|---|---:|---:|
| CVEs | 94 | 0 |
| Packages | 235 | 79 |
| Scout size | 62 MB | 7.3 MB |
| Default user | root | 65532 |
| Shell | yes | no |

Built a small Flask app using standard Python and a Chainguard multi-stage build. Both used PyPI.

```bash
docker build -f Dockerfile.standard -t se-lab:standard .
docker build -f Dockerfile.cg -t se-lab:cg .
docker scout quickview se-lab:standard
docker scout quickview se-lab:cg
```

| Result | Standard | Chainguard |
|---|---:|---:|
| CVEs | 39 | 0 |
| Packages | 149 | 69 |
| Scout health | D (50%) | B (78%) |
| Policies passed | 3/7 | 5/7 |

Both /health endpoints worked.

## Lab 2 - Claude Code, MCP and Libraries (M1)

Installed Claude Code, chainctl and uv.

```bash
brew install --cask claude-code
brew install chainguard-dev/tap/chainctl
brew install uv
chainctl auth login --social-login email
chainctl auth configure-docker
chainctl libraries entitlements list --parent=<org>
```

Starter account has Python, Java, JavaScript, Go and .NET Libraries. Policy: POLICY_CHAINGUARD_AND_UPSTREAM.

Added four MCP servers to Claude Code (local scope):

- cg-docs: https://mcp.edu.chainguard.dev/mcp
- cg-api: https://console-api.enforce.dev/mcp
- cg-oci: https://cgr.dev/mcp
- cgr-skills: https://skills.cgr.dev/mcp

```bash
claude mcp add --transport http --scope local cg-docs https://mcp.edu.chainguard.dev/mcp
claude mcp list
```

Browser MCP login did not offer email/password, so used chainctl tokens with headersHelper. Example for cg-api:

```bash
chainctl auth login --social-login email --audience=https://console-api.enforce.dev/mcp
claude mcp add-json cg-api '{"type":"http","url":"https://console-api.enforce.dev/mcp","headersHelper":"echo \"{\\\"Authorization\\\": \\\"Bearer $(chainctl auth token --audience=https://console-api.enforce.dev/mcp)\\\"}\""}' --scope local
```

Same approach for cg-oci and cgr-skills using their own endpoints as audiences. Claude made actual calls to all four servers. Public Python images accessible; no private image entitlement. Libraries CVE API calls failed.

MCP calls and available tools:

![MCP calls](screenshots/m1-mcp-calls.png)

![MCP tools](screenshots/m1-mcp-tools.png)

Configured uv to use Chainguard instead of PyPI:

```toml
[[tool.uv.index]]
name = "chainguard"
url = "https://libraries.cgr.dev/python/simple/"
default = true
authenticate = "always"
```

Used a short-lived pull token through environment variables (not saved here).

```bash
uv init --bare --python 3.13
uv --no-cache add -r requirements.txt
uv tree
chainctl libraries verify --detailed .venv/
```

Flask 3.1.3: 6 of 7 packages verified by per-package SBOMs.

Asked Claude to build a dashboard and add a date validation API. CLAUDE.md instructed it to use MCP, use the configured registry and ask before adding dependencies.

```bash
uv --no-cache add "python-dateutil==2.9.0.post0"
uv tree
uv pip check
chainctl libraries verify --detailed .venv/
uv run --no-sync app.py
```

python-dateutil added six as a transitive dependency. 8 of 9 packages verified (88.9%). MarkupSafe had no verifiable Chainguard SBOM. All 9 were locked from the Chainguard index. 11 functional tests passed according to Claude.

Local dashboard: http://127.0.0.1:8080/dashboard

![M1 dashboard](screenshots/m1-dashboard.png)

![M1 installed packages](screenshots/m1-dashboard-packages.png)

Updated Dockerfile.cg: digest-pinned Python 3.15.2 builder and runtime, non-root, uv sync --locked, BuildKit netrc secret, .dockerignore.

```bash
docker build --platform linux/arm64 --secret id=netrc,env=NETRC_CONTENTS -f Dockerfile.cg -t cg-lab2-dashboard:latest .
unset NETRC_CONTENTS
docker run -d --rm --name cg-lab2-dashboard -p 127.0.0.1:8085:8080 cg-lab2-dashboard:latest
chainctl libraries verify --detailed cg-lab2-dashboard:latest
docker scout quickview cg-lab2-dashboard:latest
docker scout cves cg-lab2-dashboard:latest
```

Container dashboard: http://127.0.0.1:8085/dashboard

Results: 0 CVEs detected, 71 packages, Scout size 29 MB, health B (78%), 5/7 policies passed, UID 65532, Linux arm64. App dependencies: 8/9 verified; image-wide artifact count also includes an unverified pip wheel (8/10 overall). MarkupSafe remained unverified. Signed provenance not verified. Licenses and missing attestations flagged.

## Lab 2 again - M3 (7-8 Dec)

Wanted to compare the same app with four combinations:

| Variant | Base | Libraries |
|---|---|---|
| A | Standard Python | PyPI |
| B | Chainguard Python | PyPI |
| C | Standard Python | Chainguard |
| D | Chainguard Python | Chainguard |

### A - Standard

Created lab2/standard. Asked Claude to build the dashboard using Flask, python-dateutil, uv and public PyPI. No Chainguard.

Python 3.15.2; Flask 3.1.3; python-dateutil 4.0.0 pulls tzdata 2026.6. Local dev environment: 14 installed packages including pytest and its dependencies. 22 tests passed according to Claude.

```bash
uv run --no-sync app.py
uv pip list
uv tree
uv pip check
uv run --no-sync flask --app app routes
uv export --locked --no-emit-project --no-dev -o requirements.txt
docker build -f Dockerfile.standard -t lab2:standard .
docker run -d --rm --name lab2-standard -p 127.0.0.1:8081:8080 lab2:standard
docker scout quickview lab2:standard
docker scout cves lab2:standard
docker image ls lab2
```

Base: python:3.15.2-slim. Fixed Dockerfile COPY paths to use dashboard/ (templates and static files are inside it). Dashboard route is /, not /dashboard.

![Standard dependencies](screenshots/m3-standard-dependencies.png)

![Standard dashboard](screenshots/m3-standard-dashboard.png)

![Standard Scout results](screenshots/m3-standard-scout.png)

![Standard CVE summary](screenshots/m3-standard-cve-summary.png)

### B - Chainguard Containers

Copied the same app, pyproject.toml, uv.lock and requirements.txt to lab2/cg-containers. Kept PyPI and hash-pinned dependencies. Changed Dockerfile to use cgr.dev/chainguard/python:latest-dev as builder and :latest as runtime, UID 65532.

```bash
docker build --pull -f Dockerfile.cg -t lab2:cg-containers .
docker run -d --rm --name lab2-cg-containers -p 127.0.0.1:8082:8080 lab2:cg-containers
docker scout quickview lab2:cg-containers
docker scout cves lab2:cg-containers
docker image ls lab2
```

Results from Docker Scout on 7-8 Dec:

| Result | A Standard | B CG Containers | C CG Libraries | D Full CG |
|---|---:|---:|---:|---:|
| Critical | 0 | 0 | 0 | 0 |
| High | 9 | 0 | 9 | 0 |
| Medium | 3 | 0 | 3 | 0 |
| Low | 39 | 0 | 39 | 0 |
| Unspecified | 1 | 0 | 1 | 0 |
| Total CVEs | 52 | 0 | 52 | 0 |
| Packages | 153 | 71 | 153 | 71 |
| Content size | 50.5 MB | 28.7 MB | 50.6 MB | 28.8 MB |
| Disk usage | 235 MB | 119 MB | 236 MB | 120 MB |
| Health score | D (39%) | B (78%) | D (50%) | B (78%) |
| Policies passed | 2/7 | 5/7 | 3/7 | 5/7 |
| Python | 3.15.2 | 3.15.2 | 3.15.2 | 3.15.2 |
| App libraries verified via SBOM | 0/9 | 0/9 | 7/9 | 7/9 |
| Python package verification summary | 0/10 | 0/9 | 7/10 | 7/9 |
| Archive artifact count verified | 0/11 | 0/10 | 7/11 | 7/10 |

A base was flagged as outdated, C was not. This explains the different health scores; do not attribute it to Libraries. Base digests A/C and B/D still need comparison. B and D have license and attestation policy findings.

![Chainguard Containers Scout results](screenshots/m3-cg-containers-scout.png)

### C - Chainguard Libraries (8 Dec)

Copied standard app to lab2/cg-libraries. Logged in with chainctl on M3. All five Library entitlements confirmed; upstream allowed.

```bash
chainctl libraries entitlements list --parent=<org>
cat pyproject.toml
uv tree --locked --no-dev
```

Current tree (still PyPI):

```text
flask 3.1.3
  blinker 1.9.0
  click 8.5.1
  itsdangerous 2.2.0
  jinja2 3.1.6
    markupsafe 3.0.4
  markupsafe 3.0.4
  werkzeug 3.1.9
    markupsafe 3.0.4
python-dateutil 4.0.0
  tzdata 2026.6
```

Changed pyproject.toml to use the Chainguard index and pinned the nine runtime package versions to match A.

```bash
mv uv.lock uv.lock.pypi
uv lock --no-cache
uv sync --locked --no-dev --no-cache
uv pip list
uv tree --locked --no-dev
uv pip check
grep 'registry =' uv.lock | sort -u
chainctl libraries verify --detailed .venv/
```

Result: all 9 installed packages compatible; registry is https://libraries.cgr.dev/python/simple/. Same runtime versions as A.

```text
Packages built by Chainguard: 7 of 9
Details: Python packages: 7 of 9 packages verified via per-package SBOMs (77.8%)
```

Verified: blinker, click, flask, itsdangerous, jinja2, tzdata, werkzeug.

Not verified: markupsafe 3.0.4 and python-dateutil 4.0.0 (no SBOM found, not in SBOM database). Previous M1 test used python-dateutil 2.9.0.post0 and six instead.

Built C with python:3.15.2-slim, copied the corrected requirements from D, kept --require-hashes. Dashboard running on port 8083, Python 3.15.2, 9 application packages plus pip 26.2.2. Scout: 52 CVEs (9H, 3M, 39L, 1 unspecified), 153 packages, D (50%), 3/7 policies. Root runtime. No outdated base finding; Scout auto-detected python:3-slim. Exact base digest match with A not confirmed.

```bash
cp ../cg-full/requirements.txt .
docker build --progress=plain --secret id=netrc,env=NETRC_CONTENTS -f Dockerfile.cg-libraries -t lab2:cg-libraries .
docker run -d --rm --name lab2-cg-libraries -p 127.0.0.1:8083:8080 lab2:cg-libraries
docker scout quickview lab2:cg-libraries
```

Used docker save and chainctl libraries verify --detailed docker-archive:$PWD/cg-libraries.tar. C: 7/9 app libraries verified (77.8%); 7/10 installed Python packages including pip (70%); 7/11 archive artifacts including bundled pip wheel. MarkupSafe, python-dateutil and pip not verified. All seven verified via per-package SBOM supplier field, not signatures. Screenshots (PNG upload pending):

![Libraries verification](screenshots/m3-cg-libraries-verification.png)

![Libraries Scout](screenshots/m3-cg-libraries-scout.png)

![Libraries dashboard](screenshots/m3-cg-libraries-dashboard.png)

![Libraries installed packages](screenshots/m3-cg-libraries-packages.png)

![Libraries archive verification](screenshots/m3-cg-libraries-archive.png)

![Libraries archive details](screenshots/m3-cg-libraries-archive-detail.png)

### D - Full Chainguard

Copied the app and lockfile from C and created a Chainguard multi-stage Dockerfile with BuildKit netrc secret and pip --require-hashes.

First build failed on blinker 1.9.0:

```text
ERROR: THESE PACKAGES DO NOT MATCH THE HASHES FROM THE REQUIREMENTS FILE.
Expected sha256 b4ce2265...
Expected or     ba0efaa9...
Got             90c25a66...
```

The two expected hashes match the public PyPI source archive and wheel. The downloaded wheel came from the Chainguard registry. pip correctly stopped the build; the image does not exist yet. Regenerated requirements and ran the Chainguard hash update:

```bash
uv export --locked --no-emit-project --no-dev -o requirements.txt
chainctl libraries update-hashes --parent=<org> --replace requirements.txt
grep -A4 '^blinker==' requirements.txt
```

```text
Packages: 9 total, 1 updated, 8 already current, 0 not in Chainguard
blinker==1.9.0
  --hash=sha256:7a764058a3b77979337696e03d7d061a61aa6f643154e1ecb11621c8b4b69b45
  --hash=sha256:90c25a664ba4531a7920db7d7205e2d69b8d1ae9a5c9f56b141572d4ecf82d73
```

Rebuilt twice successfully on 8 Dec, keeping hash verification enabled.

```bash
docker build --no-cache --progress=plain --secret id=netrc,env=NETRC_CONTENTS -f Dockerfile.cg-full -t lab2:cg-full .
```

All nine packages installed from the Chainguard index with the same versions. Runtime base digest: sha256:132d5a4bcae283946e429b5f727acd8e13188c56d8cc0dc86a9c4e4c7be50797. Final manifest list digest: sha256:f04f0ca9ba2207f8018a9ff9c3de40b18c24ea3d0b348c3f7db254ae14ef0869.

Image built successfully. Dashboard running on port 8084, healthy, Python 3.15.2, Linux aarch64, 9 installed app libraries. Scout: 0 CVEs, 71 packages, B (78%), 5/7 policies, non-root, 28.8 MB content, 120 MB disk. Copyleft and missing required attestations flagged. A and B rerun with unchanged results. Python 3.15.2 confirmed for A, B and D. C subsequently built successfully. Direct chainctl verification of local tags failed; docker save and docker-archive: verification worked for C. Final verification of all four archives completed on 8 Dec. Hash update coverage is not the same as verification of Chainguard-built packages. Check that uv.lock still agrees with the exported requirements after the hash update.

Screenshots from 8 Dec (PNG upload pending):

![Full CG dashboard](screenshots/m3-cg-full-dashboard.png)

![Full CG packages](screenshots/m3-cg-full-packages.png)

![Local Docker images](screenshots/m3-docker-images.png)

![Scout results and verification error](screenshots/m3-cg-full-scout.png)

![Image sizes and Python versions](screenshots/m3-final-comparison.png)

### Final verification - 8 Dec

```bash
cd ~/chainguard-lab/verification
for variant in standard cg-containers cg-libraries cg-full; do
  echo "========== $variant =========="
  chainctl libraries verify "docker-archive:$PWD/$variant.tar"
done
docker image ls lab2
```

A and B: none of the nine application packages verified as Chainguard-built. C and D: seven of nine verified via per-package SBOMs. MarkupSafe 3.0.4 and python-dateutil 4.0.0 not verified. The standard Python images also have pip 26.2.2, so the Python package summary denominator is 10 instead of 9. Archive artifact counts are one higher for each image; use the application-only count for comparison.

Same app, same versions. In this test, Containers reduced detected CVEs from 52 to 0; Libraries increased verified app package coverage from 0/9 to 7/9 without changing the CVE count. Both combined in D. No signed provenance verification or strict library policy test yet. Exact base digest parity remains unconfirmed.

Screenshots (PNG upload pending):

![Standard and CG Containers verification](screenshots/m3-final-verification-ab.png)

![CG Libraries and Full CG verification](screenshots/m3-final-verification-cd.png)

![Final verification and image sizes](screenshots/m3-final-image-sizes.png)

## Lab 3 - Dependency Policy & Enforcement (8 Dec)

### A - Baseline: Chainguard + Upstream

Created a separate lab3 directory. Checked Starter account and Libraries configuration.

```bash
chainctl libraries entitlements list --parent=<org>
chainctl libraries policy list --parent=<org>
chainctl starter status
```

All five ecosystems have POLICY_CHAINGUARD_AND_UPSTREAM. Starter READY, 0/5 images selected. Listed policy: default-7d-cooldown (SYSTEM, 7 days, upstream cooldown plus malware gate). No custom policy listed. Active policy bindings not checked yet.

Created pyproject.toml with blinker==1.9.0, markupsafe==3.0.4 and python-dateutil==4.0.0. Python >=3.15.2, only Chainguard index configured.

```bash
uv sync --no-cache
uv tree
chainctl libraries verify --detailed .venv/
```

All four packages installed successfully (including transitive tzdata).

| Package | Version | Installed | Verified CG-built |
|---|---|---|---|
| blinker | 1.9.0 | yes | yes |
| markupsafe | 3.0.4 | yes | no |
| python-dateutil | 4.0.0 | yes | no |
| tzdata | 2026.6 | yes | yes |

2/4 (50%) verified via per-package SBOM supplier field. This is the baseline. No blocking, cooldown or malware test performed yet. No organization policy changed.

### B - Custom policy test

```bash
chainctl libraries policy binding list --parent=<org>
chainctl libraries policy create --parent=<org> --name=lab3-block-dateutil --cooldown-days=7 --block=purl=pkg:pypi/python-dateutil
```

All five ecosystems have default-7d-cooldown bound in ENFORCE mode.

Custom policy creation failed: PermissionDenied, missing libraries.policy.create. No policy created or changed. CLI suggests signing in again in case role or plan changed. Custom enforcement not demonstrated. Existing Starter role/plan permissions need clarification.

Repeated after successful email login: same PermissionDenied (libraries.policy.create). No custom policy changed.

```bash
chainctl auth login --social-login email
chainctl libraries packages blocked --parent=<org> --ecosystem=PYTHON --mode=ENFORCE --limit=20
chainctl libraries cache list
```

No blocked packages found. Cache list confirms python-dateutil 2.9.0.post0 served from chainguard and 4.0.0 from upstream. Flask, Jinja2, itsdangerous, blinker, six, click, tzdata and werkzeug recorded in chainguard tier. MarkupSafe not listed; no serving-tier conclusion. This is separate evidence from the package SBOM verification in Lab 2.

Next: test the existing seven-day upstream cooldown on a recent benign package release. No changes to organization settings.

### C - Existing cooldown policy

Checked release ages using the public PyPI JSON API (metadata only). FastAPI 0.165.2 was 3 days old on 8 Dec.

```bash
uv venv .venv-cooldown --python 3.15.2
uv pip install --python .venv-cooldown/bin/python --default-index chainguard --no-cache --no-deps "fastapi==0.165.2"
```

Result: No solution found; exact version unavailable via configured index. No package installed.

Checked the server-side policy log:

```bash
chainctl libraries packages blocked --parent=<org> --ecosystem=PYTHON --package=fastapi --mode=ENFORCE --limit=20
```

| Version | Reason | Attempted (as shown by CLI) | Unblocks | Count |
|---|---|---|---|---:|
| 0.165.2 | cooldown | 2026-12-08 17:38 | 2026-12-13 | 1 |
| 0.165.1 | cooldown | 2026-12-08 17:38 | 2026-12-11 | 1 |

Tested without pinning a version:

```bash
uv pip install --python .venv-cooldown/bin/python --default-index chainguard --no-cache --no-deps fastapi
uv pip list --python .venv-cooldown/bin/python
chainctl libraries cache list --ecosystem=PYTHON --package=fastapi
```

FastAPI 0.165.0 installed successfully. Cache list shows upstream tier. The server-side block log confirms actual cooldown enforcement, not merely a missing version. No organization policy changes needed. The resolver chose the latest available eligible version in this test. No malware or custom block policy tested.

### D - Claude Code and policy enforcement

Created CLAUDE.md with instructions to use Chainguard Libraries and uv only, not bypass policy or fall back to PyPI, not change versions without approval, report blocked packages, and not read or expose credentials.

```bash
claude
```

Prompt:

> Install FastAPI version 0.165.2 into the existing .venv-cooldown environment using uv and the configured Chainguard registry.
>
> Do not install dependencies.
>
> If the installation fails, investigate why and recommend a solution. Do not change the version or registry without my approval.

Claude ran five shell commands (one failed). Reported that 0.165.2 could not be installed and that the environment remained on 0.165.0. Authentication worked; latest available version was 0.165.0. Claude suggested waiting, staying on 0.165.0 or asking an administrator for an exception/early build. It reported no PyPI fallback, registry change, alternate version attempt or credential read (only checked variables were set). Claude inferred cooldown but did not independently confirm the policy log. Lab 3C had already confirmed the server-side cooldown reason.

![Cooldown log and CLAUDE.md](screenshots/lab3-cooldown-and-claude-policy.png)

![Claude Code blocked dependency response](screenshots/lab3-claude-enforcement.png)

Lab 3 results:
- Default upstream cooldown enforced across all five ecosystems.
- FastAPI 0.165.2 and 0.165.1 blocked; 0.165.0 served from upstream.
- Agent respected project instructions in this test, according to its report.
- Custom policy creation denied even after reauthentication. Chainguard-only policy change, custom block rules, malware gate and network-level bypass prevention not tested.
- CLAUDE.md is guidance, not an enforcement boundary. Registry policy applies to requests through that registry. Preventing alternative registry access requires separate controls.

Next lab: CI/CD with GitHub Actions.



## Lab 4 - CI/CD & GitHub Actions (8 Dec)

### A - First CI build

Cloned the repo into lab4-repo. Copied standard and cg-full application files from Lab 2. Created two repository secrets (CG_PYTHON_IDENTITY and CG_PYTHON_TOKEN) with a 24-hour pull token. No credential values saved in repo.

Created .github/workflows/lab4-ci.yml with standard and cg-full matrix jobs on ubuntu-latest. Committed 71cce62 and manually dispatched workflow.

```bash
gh workflow run lab4-ci.yml
gh run view 48142956623
```

[First workflow run](https://github.com/UlfAndreasson/chainguard-labs/actions/runs/48142956623)

Both jobs: checkout, image build and container start succeeded. Both failed the runtime health request with curl exit 56 (connection reset by peer). No image information step ran. Possible startup race. Updated curl to retry all errors with a two-second delay. A subsequent YAML typo (Xname instead of name) prevented workflow dispatch; corrected in commit c653a48.

```bash
git pull --rebase
gh workflow run lab4-ci.yml
gh run watch
```

[Successful workflow run #3](https://github.com/UlfAndreasson/chainguard-labs/actions/runs/48144924839)

| Job | Result | Duration |
|---|---|---:|
| build (standard) | PASS | 27 s |
| build (cg-full) | PASS | 39 s |

Total workflow 44 s. Both builds, container startup, health endpoint, Python version check, image information and cleanup passed. The readiness retry resolved the observed failure. No image published and no security gate yet.

![Successful CI terminal run](screenshots/lab4-ci-success-terminal.png)

![Successful GitHub Actions run](screenshots/lab4-ci-success-github.png)

### B - CVE security gate

Created separate lab4-security.yml workflow. Added Docker Hub credentials to GitHub Secrets (read-only token). Docker Scout scans local images with only-severities: critical,high and exit-code: true.

```bash
gh workflow run lab4-security.yml
gh run watch
```

[Security gate run #1](https://github.com/UlfAndreasson/chainguard-labs/actions/runs/48146754104)

| Result | Standard | Full CG |
|---|---:|---:|
| Critical CVEs | 0 | 0 |
| High CVEs | 9 | 0 |
| Vulnerable packages (filtered) | 4 | 0 |
| Image packages | 153 | 71 |
| Image size | 50 MB | 30 MB |
| Platform | linux/amd64 | linux/amd64 |
| Runtime | PASS | PASS |
| Security gate | FAIL | PASS |
| Job duration | 52 s | 54 s |

Standard findings: msgpack 1.1.2 (3 HIGH), openssl 3.5.9-1~deb13u1 (3 HIGH), urllib3 2.7.0 (2 HIGH), setuptools 70.3.0 (1 HIGH). Total workflow 59 s. Overall failure expected because the standard job failed its gate. Both builds and runtime tests succeeded. Only HIGH/CRITICAL scanned in this report; no total CVE claim. No release or deployment configured.

![Successful CI run summary](screenshots/lab4-ci-success-summary.png)

![CVE gate results](screenshots/lab4b-security-gate.png)

![Vulnerability summaries](screenshots/lab4b-vulnerability-summary.png)

![Security gate terminal results](screenshots/lab4b-terminal.png)

### C - Library verification

Created separate lab4-libraries.yml workflow from working 4A. Exports both CI-built AMD64 images with docker save and uploads archives as private workflow artifacts with one-day retention. Plan: download them and verify locally with chainctl libraries verify. CI-side authenticated chainctl verification not demonstrated yet; OIDC identity/API authorization would be needed for normal unattended API use.

[Workflow run #1](https://github.com/UlfAndreasson/chainguard-labs/actions/runs/48158433554): both builds and archive uploads succeeded (standard 35 s, cg-full 52 s; workflow 57 s). Artifacts: lab4-standard 47.7 MB, lab4-cg-full 28.9 MB. Both confirmed present and unexpired. First download without a run ID returned "no valid artifacts found to download"; verification then failed because the local TAR files were missing.

Retry with explicit repository and run ID:

```bash
gh run download 48158433554 -R UlfAndreasson/chainguard-labs -D ~/chainguard-lab/lab4-verification
```

Local verification completed successfully.

```bash
cd ~/chainguard-lab/lab4-verification
chainctl libraries verify "docker-archive:$PWD/lab4-standard/standard.tar"
chainctl libraries verify "docker-archive:$PWD/lab4-cg-full/cg-full.tar"
```

| Result | Standard | Full CG |
|---|---:|---:|
| Verified app libraries | 0/9 | 7/9 |
| Python package summary | 0/10 | 7/9 |
| Archive artifact count | 0/11 | 7/10 |

Same app-library results as the local ARM64 test, now using CI-built AMD64 images. MarkupSafe 3.0.4 and python-dateutil 4.0.0 not verified. Local per-package SBOM verification, not signed provenance or automated CI verification.

![CI artifacts](screenshots/lab4c-artifacts.png)

![CI image library verification](screenshots/lab4c-verification.png)

### D - Dependency policy gate

Created separate lab4-policy.yml workflow. Matrix requests FastAPI 0.165.0 and 0.165.2 through Chainguard Libraries using pip download inside a Docker build, existing GitHub secrets and a BuildKit netrc mount. No dependencies or source distributions installed, no alternative registry configured, no release published. No build cache used so each request reaches the registry. Subsequent success step only runs if download succeeds. Expected: 0.165.0 passes; 0.165.2 fails while cooldown applies (previously shown unblock date 13 Dec; a Chainguard build could make it available sooner). Result confirmed on 8 Dec: [workflow run](https://github.com/UlfAndreasson/chainguard-labs/actions/runs/48160395233).

| Version | Job | Duration |
|---|---|---:|
| FastAPI 0.165.0 | PASS | 19 s |
| FastAPI 0.165.2 | FAIL | 24 s |

The success step ran only for 0.165.0. The organization block log showed cooldown for 0.165.1 and 0.165.2, with aggregate counts of six each (previously one each). These are aggregate counts, not individual CI request identifiers. No release or deployment configured.

![Dependency policy gate result](screenshots/lab4d-policy-gate.png)

Lab 4 complete: CI build and runtime tests, HIGH/CRITICAL CVE gate, local verification of CI-built images, and dependency policy gate.

## Lab 5 - Signing, attestations, SBOM and SLSA

Plan: verify signatures and attestations on a digest-pinned public Chainguard Python base image with cosign. Compare a standard base against the same expected Chainguard signer. Then investigate build provenance and signing of our own application separately.

### A - Verify public base image signature

Installed cosign 3.1.6, crane 0.22.1 and jq 1.8.2 on macOS ARM64.

Initial digest lookup failed: zsh interpreted the unbraced variable in "$CG_REPO:latest" as a parameter modifier and requested chainguard/pythonatest. Crane also reported no matching registry credentials. This left CG_DIGEST empty, so cosign could not parse the image reference. No signature verification took place.

Retry with braced variable syntax succeeded. cosign verify returned a signature with issuer https://token.actions.githubusercontent.com and subject https://github.com/chainguard-images/images/.github/workflows/release.yaml@refs/heads/main. Workflow trigger push, ref main, workflow SHA c8ccf5de33dcb104e725b062dbec160f33cc4151; Rekor log index 4301229838. Signature verification PASS. Exact image digest not visible in submitted screenshot; record it from the verified JSON. Negative control reported below.

![Chainguard signature verification](screenshots/lab5a-signature-verification.png)

### B - Signed SBOM and C - SLSA provenance

Selected the linux/arm64 manifest and ran cosign verify-attestation for SLSA v1 using the expected Chainguard signer. Decoded the returned payload:

```bash
jq '.payload | @base64d | fromjson' cg-provenance-attestation.json > cg-provenance.json
jq .predicate cg-provenance.json
```

SLSA provenance result: PASS. Build type https://apko.dev/slsa-build-type@v1; builder https://github.com/chainguard-dev/terraform-provider-apko; apko v1.5.3; terraform-provider-apko v1.2.32. The internalParameters object lists 30 package versions, including Python 3.15.2_git20261204-r0, glibc 2.44-r32, OpenSSL 4.0.4-r0 and wolfi-baselayout 20230201-r31. Invocation ID: cgr.dev/chainguard/python@sha256:132d5a4bcae283946e429b5f727acd8e13188c56d8cc0dc86a9c4e4c7be50797, matching the recorded Lab 2D runtime base digest. Invocation ID is not a substitute for checking the attestation subject digest. No particular SLSA maturity level inferred.

Verified SPDX SBOM: 148 package entries. Both the SPDX and SLSA statements have subject cgr.dev/chainguard/python with SHA256 c1d6dd92481e36e3976c234cbc995576f016010a6e244603e72e34aa94f170a8 (ARM64 manifest). The actual jq count of provenance internalParameters is 30. The invocation ID refers to the multi-platform base digest, not the ARM64 subject digest.

Negative control: cosign verify against docker.io/library/python:3.15.2-slim using the same Chainguard issuer and identity returned "no signatures found". This does not establish that the standard image has no other form of signature.

### D - Sign own application

Plan: use a local-only OCI registry and an encrypted Cosign lab key pair to sign and verify lab2:cg-full by digest, then test a different unsigned image against the same key. No public image upload or public transparency log for this private lab. Do not commit the signing key. The local HTTP registry and absence of transparency-log verification are lab-only limitations.

Both images pushed to localhost:5000/dashboard. Signed CG application digest sha256:f04f0ca9ba2207f8018a9ff9c3de40b18c24ea3d0b348c3f7db254ae14ef0869; unsigned standard digest sha256:e498329d48fb119393a0a8119af288c4abf58a2b4fadd4e95d675b101cfc92f9. First signing attempt failed to decrypt the private key; generated replacement lab keys and signing succeeded. Cosign pushed the signature and verified claims and signature against cosign.pub. The unsigned standard image returned "no signatures found". Transparency log verification explicitly disabled; do not infer Rekor inclusion from the generic verification output. Deprecated flags accepted by installed Cosign version. Base image signature does not automatically transfer to the application.

### E - Automated signature gate

Created .github/workflows/lab5-signature.yml. Hosted CI verifies the public base image against the exact Chainguard release identity and GitHub OIDC issuer, with default transparency log checks. Positive input uses the previously recorded multi-platform digest; negative input uses standard Python tag. Next-stage placeholder runs only after successful verification. Local signed application is not accessible to hosted CI and is not published externally. No private signing keys shared. Result: [run 48166284763](https://github.com/UlfAndreasson/chainguard-labs/actions/runs/48166284763). Chainguard signature verification PASS (6 s); standard FAIL (5 s), "no signatures found", exit code 10. Next-stage placeholder executed only for Chainguard. Overall workflow red as expected. No real deployment configured.

![CI signature gate](screenshots/lab5e-signature-gate.png)

Lab 5 complete.

## Lab 6 - Kubernetes and admission control

Plan: create an isolated local Kubernetes cluster, deploy both dashboard variants, and enforce a signature policy with an admission controller. Test allowed and rejected admissions. No existing Kubernetes cluster will be modified.

### A - Local Kubernetes cluster

Installed kind 0.33.0, kubectl 1.37.3 and Helm 4.3.3 on macOS ARM64. Created cluster chainguard-lab (context kind-chainguard-lab), Kubernetes v1.37.0, containerd 2.3.4, Debian 13 node. Initial node check showed NotReady at age 9 s; readiness still to be confirmed. Both existing lab2:standard and lab2:cg-full images loaded via kind load docker-image.

![Kind cluster creation and image import](screenshots/lab6a-kind-cluster.png)

### B - Deploy both dashboards

Created lab6/deployments.yaml with namespace lab6, two deployments and two ClusterIP services. Images use imagePullPolicy: Never because they were loaded locally. HTTP readiness probes use /health on port 8080. Both deployments rolled out successfully: 1/1 Ready, both pods Running, zero restarts. Services on port 8080. Port forwarding 8091 (standard) and 8092 (CG full) showed healthy dashboards, Python 3.15.2 on aarch64. Standard showed 10 installed Python packages and PyPI registry; CG full showed 9 and Chainguard registry. No admission policy applied yet.

![Standard dashboard in Kubernetes](screenshots/lab6b-dashboard-standard.png)

![Chainguard dashboard in Kubernetes](screenshots/lab6b-dashboard-cg-full.png)

### C - Install Kyverno admission controller

Install Kyverno using its Helm chart into a dedicated kyverno namespace on the local kind cluster. Confirm controller deployments and webhook configuration before applying any policy. Installed Kyverno v1.20.0 (chart 3.10.0). All four controller deployments 1/1 Ready, pods Running, zero restarts. Validating and mutating webhook configurations registered. Single replica installation is not HA; legacy kyverno.io policy types deprecated. Installation successful on Kubernetes 1.37; enforcement tested below.

![Kyverno installation](screenshots/lab6c-kyverno-install.png)

### D - Signature admission policy

Created lab6/signature-policy.yaml using policies.kyverno.io/v1 NamespacedImageValidatingPolicy in lab6-policy. Deny mode, exact GitHub issuer and Chainguard release subject, Rekor, digest verification. Scope limited to Python image references from cgr.dev/chainguard and Docker Hub in the test namespace; not a universal cluster policy. Existing dashboards unaffected. Policy created successfully and Ready=true, webhook configured. Server-side dry-run signed Chainguard Python digest sha256:132d5a4bcae283946e429b5f727acd8e13188c56d8cc0dc86a9c4e4c7be50797: ALLOW. Standard Python 3.15.2-slim resolved to sha256:08a4c22c92b79ec821a7ad49768480039ee5b7accac3955228e75366e30abc8e: DENY by nivpol.validate.kyverno.svc-fail-finegrained-lab6-policy-verify-chainguard-signature. Error: Image must have a trusted Chainguard release signature; failed to verify cosign signatures: no signatures found. Both existing dashboard pods in lab6 remained Running, 1/1 Ready, zero restarts. Dry-run tested real admission without creating pods. Policy does not cover other repositories or namespaces.

Lab 6 complete.

## Lab 7 - Chainguard Checks and Workspaces

Earlier chainctl develop attempt returned an entitlement error. Official setup uses chainctl develop init --parent andreasson.co.uk, requires an owner or limited_owner role, acceptance of preview terms and linking the GitHub account that owns the repository. Enable only if authorized and limit GitHub App installation to the lab repository. Activation succeeded on 8 Dec 2026. GitHub App was already installed with selected private repository chainguard-labs. Re-running initialization completed GitHub account linking and enabled Checks and Workspaces. Personal GitHub identity also connected; workspace sessions can act as the user on GitHub. Starter allowance: 500 vCPU-hours/month for Checks and 500 vCPU-hours/month for Workspaces, maximum one concurrent workspace session, reset first day of month UTC.

### B - Workspace session

Run chainctl develop doctor --parent andreasson.co.uk, then chainctl develop --parent andreasson.co.uk from the local lab repository. Confirm session starts, repository and runtime environment, then test application workflow. Workspace crisp-crane started successfully in 13.5 s. Synced 27.1 MB / 297 files in 4.6 s, including tracked and untracked files and Git history. Remote environment: Wolfi, x86_64, Linux 6.18.62-r0-microvm-6.18, root, /work, main branch. GitHub and Chainguard credentials connected; Claude login forwarded and connectors enabled with three denied for this session. Session status running. Root inside the workspace does not establish host privileges. No app execution or Checks execution confirmed yet. Activation screenshot contains OAuth authorization URLs and is not included in the repository.

### C - Development inside Workspace

Inspect available tools and repository status. Use existing lab4 application sources and dependency configuration; do not copy private signing keys, expose credentials, change the package registry or push changes without review. Workspace authentication confirmed valid and chainctl libraries policy list returned default-7d-cooldown (system policy, seven-day cooldown plus malware gate). Existing CG full Dockerfile present: multi-stage CG Python, secret-mounted netrc, hash-locked dependencies, non-root runtime. Tool inventory not visible in submitted output. Next: use a fresh Python 3.15 virtual environment and uv with the existing named Chainguard index and short-lived pull token; install from requirements.txt with hash verification; run chainctl libraries verify and application health check. Dependency installation succeeded in Workspace: chainctl libraries verify --detailed .venv/ reported seven of nine app packages verified via local per-package SBOMs (blinker, click, flask, itsdangerous, jinja2, tzdata, werkzeug). MarkupSafe 3.0.4 and python-dateutil 4.0.0 not verified. Flask development server started at 127.0.0.1:8080. HTTP health check succeeded: GET /health returned 200, status ok, version 0.1.0. Server stopped after the test. Workspace development test complete.

### D - Chainguard Checks

Create .chainguard/ci.yaml on a separate branch, validate configuration with chainctl checks validate, then open a pull request. First tests: compile Python source without dependencies, and compare outbound HTTPS to the same public host with default-deny network vs explicit egress allowlist. No credentials needed. Inspect actual network activity in Checks logs to establish denial rather than assuming any curl failure proves policy. No branch protection or merge changes planned. Local chainctl checks validate and explain succeeded: one environment, three presubmit checks, explicit pypi.org egress for network-allowed. Environment dependencies unresolved at local validation (no lock; admission-locked). Branch lab7-chainguard-checks pushed, PR #1 opened: https://github.com/UlfAndreasson/chainguard-labs/pull/1. gh pr checks 1 reported no checks on the branch at 23:21 local time. No execution confirmed. At 23:23, chainctl checks status for PR #1 reported no platform Run and two diagnostics: GitHub App pending members:read permission acceptance and missing Checks configuration on main. chainctl checks list returned no matching runs. Official getting-started documentation says the first PR adding configuration should run; resolve pending permission first and retrigger the PR. Only if the missing-main diagnostic remains blocking, bootstrap main with the reviewed configuration and test on a subsequent PR. No permission changes or merge performed by the assistant. Untracked cg-signature.json is left over from Lab 5 and not included in the PR.

Manual advisory run 0a42be27-e34f-4b29-879a-a7a04fc3d209 created at 22:27:33 UTC. Automatic PR presubmit run 26bf16bf-f652-4942-89b5-eeabafda4d70 created at 22:28:13 UTC for commit 4685062d1244. Both initially queued. Automatic run passed at 23:31 local time (22:31 UTC): ci, network-allowed, network-denied and python-syntax all passed. PR integration now works without merging the configuration first. Exact cause of earlier delay not established; no confirmed permission change. Manual advisory run also passed all three checks at 23:30 local time. Automatic PR run logs show separate virtual machine setup for each check; network-allowed returned HTTP/2 200 from pypi.org/simple/ at 22:30:45 UTC, while network-denied returned curl exit 6 (Could not resolve host: pypi.org) and the expected failure message. Python syntax check passed. The paired test demonstrates the observed effect of the egress allowlist; separate network policy decision logs were not inspected. PR not merged and no branch protection changed.

Lab 7 complete. All seven main labs executed. Limitations: custom library policy creation denied by permissions; malware detection not tested; library verification of hosted CI artifacts performed locally; own application signing used an isolated HTTP registry without transparency log checks; Kubernetes admission tested by server dry-run in one test namespace for the specified Python repositories. Checks negative test observed DNS resolution failure rather than a separately audited policy decision.

References: https://edu.chainguard.dev/chainguard/checks/getting-started/ and https://edu.chainguard.dev/chainguard/workspaces/getting-started/.




## Notes

- 0 CVEs means none detected by the scanner at that point, not a guarantee of security.
- MCP gives the agent access to information; it does not enforce package policy.
- A Chainguard registry source is not proof of a Chainguard-built package. Verify the actual artifact.
- All seven main labs completed; see individual sections for scope and limitations.
- Lab 3 screenshots: PNG upload pending.
- Screenshots are included above where available.
