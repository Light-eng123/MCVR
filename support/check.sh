#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
. support/host-env.sh
mcvr_require_python
mcvr_require_compiler
mcvr_require node
$PY support/embed.py
node support/test.mjs
"$CXX" -std=c++20 -DPROSPERO_PSVR2=1 -Ibuild-display -Ips5-java25-homebrew/Development/java25/probe support/test-route.cpp -o build-display/report-test
build-display/report-test
echo "PASS MCVR native report page"
