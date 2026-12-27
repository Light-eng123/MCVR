#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
. support/host-env.sh
mcvr_require clang++
if [ -z "${VK_INCLUDE:-}" ]; then
 echo "Missing Vulkan headers. Set VK_INCLUDE to the directory containing vulkan/vulkan.h." >&2
 exit 1
fi
sdk=inputs/ps5-payload-sdk
w=build-display/lsfg30
mkdir -p "$w"
flags=(-target x86_64-sie-ps5 -fvisibility-nodllstorageclass=default -isysroot "$sdk" -isystem "$sdk/target/include/c++/v1" -isystem "$sdk/target/include" -march=x86-64 -mno-avx -mno-avx2 -mno-fma -O2 -fno-stack-protector -fno-plt -femulated-tls -ffunction-sections -fdata-sections -std=c++20 -fno-exceptions -fno-rtti -I"$VK_INCLUDE")
for src in lsfg/ps5sx2/*.cpp lsfg/probe.cpp; do
    obj="$w/$(basename "$src").o"
    clang++ "${flags[@]}" -c "$src" -o "$obj"
done
