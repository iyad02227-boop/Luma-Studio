#!/bin/bash
set -eu
cd -- "$(dirname "$(realpath "$0")")"
[[ -f components.sha256 && -f AndroidManifest.xml && ! -L .tools ]] || exit 1
rm -rf -- ./.tools
echo 'Local tools removed. Project, dist/ and signing/ retained.'
