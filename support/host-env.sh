# Shared host tool discovery for the build and test scripts.
# Source from the repository root: . support/host-env.sh
# Works with bash on macOS, Linux and Windows (Git Bash or MSYS2).
# Honour existing JAVA_HOME, LLVM_HOME, PYTHON, CXX, CC and VK_INCLUDE values.
if [ -z "${JAVA_HOME:-}" ]; then
  for candidate in \
    /opt/homebrew/opt/openjdk@25/libexec/openjdk.jdk/Contents/Home \
    /usr/local/opt/openjdk@25/libexec/openjdk.jdk/Contents/Home \
    /usr/lib/jvm/java-25-openjdk /usr/lib/jvm/java-25-openjdk-amd64 \
    /usr/lib/jvm/temurin-25-jdk /usr/lib/jvm/temurin-25-jdk-amd64 \
    /usr/lib/jvm/java-25* /usr/lib/jvm/jdk-25*; do
    if [ -x "$candidate/bin/javac" ]; then JAVA_HOME=$candidate; break; fi
  done
fi
if [ -z "${JAVA_HOME:-}" ] && command -v javac >/dev/null 2>&1; then
  JAVA_HOME=$(cd "$(dirname "$(command -v javac)")/.." && pwd)
fi
if [ -n "${LLVM_HOME:-}" ]; then PATH="$LLVM_HOME/bin:$PATH"; fi
if [ -n "${JAVA_HOME:-}" ]; then PATH="$JAVA_HOME/bin:$PATH"; export JAVA_HOME; fi
export PATH
if [ -z "${PYTHON:-}" ]; then
  if command -v python3 >/dev/null 2>&1; then PYTHON=python3
  elif command -v python >/dev/null 2>&1; then PYTHON=python
  elif command -v py >/dev/null 2>&1; then PYTHON="py -3"
  fi
fi
PY=${PYTHON:-}
if [ -z "${CXX:-}" ]; then
  if command -v c++ >/dev/null 2>&1; then CXX=c++
  elif command -v clang++ >/dev/null 2>&1; then CXX=clang++
  elif command -v g++ >/dev/null 2>&1; then CXX=g++
  fi
fi
if [ -z "${CC:-}" ]; then
  if command -v cc >/dev/null 2>&1; then CC=cc
  elif command -v clang >/dev/null 2>&1; then CC=clang
  elif command -v gcc >/dev/null 2>&1; then CC=gcc
  fi
fi
if [ -z "${VK_INCLUDE:-}" ]; then
  for candidate in \
    "$HOME/Downloads/longshot_oberon/deps/cpm/vulkanheaders/v1.4.345/include" \
    /opt/homebrew/include /usr/local/include /usr/include; do
    if [ -f "$candidate/vulkan/vulkan.h" ]; then VK_INCLUDE=$candidate; break; fi
  done
fi
export PY CXX CC
if [ -n "${VK_INCLUDE:-}" ]; then export VK_INCLUDE; fi
# Fail with one clear message when a required tool is still missing.
mcvr_require() {
  for tool in "$@"; do
    command -v "$tool" >/dev/null 2>&1 || {
      echo "Missing $tool. Install it, or set JAVA_HOME (JDK 25), LLVM_HOME, PYTHON or CXX." >&2
      exit 1
    }
  done
}
mcvr_require_python() {
  [ -n "$PY" ] || { echo "Missing Python 3. Install Python 3 or set PYTHON." >&2; exit 1; }
}
mcvr_require_compiler() {
  [ -n "${CXX:-}" ] || { echo "Missing C++ compiler. Install one or set CXX." >&2; exit 1; }
}
