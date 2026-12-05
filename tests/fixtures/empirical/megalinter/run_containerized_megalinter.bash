#!/usr/bin/env bash

set -euo pipefail

MEGALINTER_IMAGE="${MEGALINTER_IMAGE:-ghcr.io/oxsecurity/megalinter-security:v10.2.0}"

# shellcheck disable=SC2046
docker run --rm -i "$([ -t 0 ] && echo "-t")" -v "${PWD}:/tmp/lint" --entrypoint=/entrypoint.sh  "${MEGALINTER_IMAGE}"  | sed -Ee "s|/tmp/lint|${PWD}|g"
