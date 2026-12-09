#!/usr/bin/env bash
set -euo pipefail
# Lab only: local HTTP registry, no transparency log.
# Requires lab2:standard and lab2:cg-full locally.
docker image inspect lab2:standard lab2:cg-full >/dev/null
if ! docker container inspect lab5-registry >/dev/null 2>&1; then
  docker run -d --restart unless-stopped --name lab5-registry -p 127.0.0.1:5000:5000 registry:3
else
  docker start lab5-registry >/dev/null
fi
docker tag lab2:cg-full localhost:5000/dashboard:chainguard
docker push localhost:5000/dashboard:chainguard
docker tag lab2:standard localhost:5000/dashboard:standard
docker push localhost:5000/dashboard:standard

APP_IMAGE="localhost:5000/dashboard@$(crane digest --insecure localhost:5000/dashboard:chainguard)"
STD_IMAGE="localhost:5000/dashboard@$(crane digest --insecure localhost:5000/dashboard:standard)"
mkdir -p keys
if [[ ! -e keys/cosign.key && ! -e keys/cosign.pub ]]; then
  (cd keys && cosign generate-key-pair)
fi
test -f keys/cosign.key && test -f keys/cosign.pub
cosign sign --key keys/cosign.key --allow-http-registry --use-signing-config=false --tlog-upload=false "$APP_IMAGE"
cosign verify --key keys/cosign.pub --allow-http-registry --insecure-ignore-tlog=true "$APP_IMAGE"

# Negative control (expected to fail if the standard image is unsigned).
cosign verify --key keys/cosign.pub --allow-http-registry --insecure-ignore-tlog=true "$STD_IMAGE"
