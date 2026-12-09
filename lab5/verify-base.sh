#!/usr/bin/env bash
set -euo pipefail
mkdir -p output
CG_REPO=cgr.dev/chainguard/python
CG_IMAGE="${CG_REPO}@$(crane digest "${CG_REPO}:latest")"
ISSUER=https://token.actions.githubusercontent.com
SIGNER=https://github.com/chainguard-images/images/.github/workflows/release.yaml@refs/heads/main

cosign verify --certificate-oidc-issuer="$ISSUER" --certificate-identity="$SIGNER" "$CG_IMAGE" > output/cg-signature.json

CG_ARM_IMAGE="${CG_REPO}@$(crane digest --platform=linux/arm64 "$CG_IMAGE")"
cosign verify-attestation --type https://spdx.dev/Document --certificate-oidc-issuer="$ISSUER" --certificate-identity="$SIGNER" "$CG_ARM_IMAGE" > output/cg-sbom.json
cosign verify-attestation --type https://slsa.dev/provenance/v1 --certificate-oidc-issuer="$ISSUER" --certificate-identity="$SIGNER" "$CG_ARM_IMAGE" > output/cg-provenance.json

jq '.payload | @base64d | fromjson' output/cg-sbom.json
jq '.payload | @base64d | fromjson' output/cg-provenance.json

# Negative control; do not treat unrelated failures as proof of unsigned image.
cosign verify --certificate-oidc-issuer="$ISSUER" --certificate-identity="$SIGNER" docker.io/library/python:3.15.2-slim
