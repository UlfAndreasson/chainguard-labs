# Lab 2 – four builds

A and D copied directly from the existing Lab 4 source (including lockfiles and hashed requirements). B and C Dockerfiles reconstructed by switching only the relevant base/index. M1 is a separate reconstruction.

Run from the relevant subdirectory, not the repository root. See [main notes](../README.md#2-libraries--mcp).

For C/D/M1, authenticate with chainctl and create a short-lived Python pull token. In a trusted local shell:

```bash
chainctl auth login --social-login email
eval "$(chainctl auth pull-token create --parent=andreasson.co.uk --repository=python --name=lab2-rebuild --ttl=24h --output=env)"
export UV_INDEX_CHAINGUARD_USERNAME="$CHAINGUARD_PYTHON_IDENTITY_ID"
export UV_INDEX_CHAINGUARD_PASSWORD="$CHAINGUARD_PYTHON_TOKEN"
export NETRC_CONTENTS="$(printf 'machine libraries.cgr.dev\nlogin %s\npassword %s\n' "$CHAINGUARD_PYTHON_IDENTITY_ID" "$CHAINGUARD_PYTHON_TOKEN")"
```

Don't print or commit these variables. C/D have the historical corrected hashed requirements; don't regenerate them just to build. uv.lock/requirements consistency still to be checked as noted in the main lab notes.

```bash
cd standard
docker build -f Dockerfile.standard -t lab2:standard .
cd ../cg-containers
docker build -f Dockerfile.cg -t lab2:cg-containers .
cd ../cg-libraries
docker build --secret id=netrc,env=NETRC_CONTENTS -f Dockerfile.cg-libraries -t lab2:cg-libraries .
cd ../cg-full
docker build --secret id=netrc,env=NETRC_CONTENTS -f Dockerfile.cg-full -t lab2:cg-full .
unset NETRC_CONTENTS UV_INDEX_CHAINGUARD_USERNAME UV_INDEX_CHAINGUARD_PASSWORD CHAINGUARD_PYTHON_IDENTITY_ID CHAINGUARD_PYTHON_TOKEN
```

Use the main notes for run/scan/verification commands. New builds are not the original images: base tags, scanner database and registry availability can change.
