# Building MCVR

The [source overlay](../src) contains each modified file in full. [sources.json](../sources.json) pins the upstream repositories, base revisions and final Git tree IDs. Each project retains its upstream licensing and attribution.

From a fresh clone run `python3 restore.py` to fetch the pinned bases, apply the four [cumulative patches](../patches) and verify the reconstructed trees. Run `python3 restore.py --verify` with existing checkouts to validate the patches using temporary indexes. The restored project directories are ignored by the parent repository. Update the overlay, patches and manifest together for future releases.

The [LSFG backend](../lsfg) builds from source with Vulkan headers. Set `VK_INCLUDE` to the directory containing `vulkan/vulkan.h` before running compile.sh. Building MCVR requires no proprietary shader file.

## Distribution checklist

Before distributing binaries, match each component to its [notices](../CREDITS.md) and source revision. Prepare the full corresponding sources, build instructions and matching OpenAL source and relink materials alongside the binary, with checksums. The test ZIP alone does not provide these materials. Review third-party distribution terms before release.

## Discord listings

Set the public HTTPS origin in `MCVR_DISCORD_URL` before building Couchcraft to change the destination in `mcvr-playit.jar`. The default for v1.1 is `https://notsureyet.breathofshadows.com`. A process environment variable of the same name overrides the bundled origin at runtime. Keep bot credentials exclusively on the server. The client sends host, world, address and optional player limit to `/v1/world` only for an opted-in Minecraft profile with a public Playit tunnel.

## Build reference

The [build scripts](../build-display) run on macOS, Linux and Windows (Git Bash or MSYS2). They need JDK 25, LLVM/Clang 23, Cairo, pkg-config, ImageMagick 7, Node.js 22+, Python 3.11+, Vulkan headers and the PS5 homebrew toolchain. No Mac is required. `support/host-env.sh` finds the JDK, Python 3 and C++ compiler, and the scripts honour `JAVA_HOME`, `LLVM_HOME`, `PYTHON`, `CXX`, `CC` and `VK_INCLUDE` when set; Homebrew paths are only a fallback. On Linux install JDK 25, clang 23, lld, Python 3 and Vulkan headers from your distribution and export `JAVA_HOME` and `LLVM_HOME` if they are not on `PATH`. On Windows use Git Bash (MSYS2): install JDK 25, the LLVM Windows build and Python 3, and add their folders to `PATH` or set `JAVA_HOME` and `LLVM_HOME` (paths like `/c/Program Files/Eclipse Adoptium/jdk-25`). The helper scripts under `ProsperoCraft/tools` resolve LLVM, lld, `glslangValidator`, `spirv-val` and the JDK through `host_toolchain.py` using the same variables. Some optional macOS-only preview tests under `ProsperoCraft/tools` still expect Homebrew SDL3 or MoltenVK. Set `VK_INCLUDE` to the Vulkan include directory. Supply the original 316 release ZIP as `inputs/PPSA99874.zip`, the matching `inputs/client316-build-validation.json` and `inputs/client316-openal-source-relink.zip`, the SDK under `inputs/ps5-payload-sdk` and the compatible converter at `build-display/ps5-native-tool`. The control executable matched upstream exactly, though intermediate debug symbols differed. Build the converter from ps5-native-app-boilerplate commit `e79502f4ce3c278e41c172fe14b6ffe5164b29d3` (the original repository is gone; the commit is preserved in mirrors such as `leolobato/ps5-native-app-boilerplate`) with `clang++ -std=c++20 -O2 -Wall -Wextra -Werror tooling/native/{native_app_builder,self_container,elf_object,sce_module_writer}.cpp -lz -o ps5-native-tool`. Newer ProsperoLight converters produce a different control eboot and fail the hash check.

First build the [v1.1 embedded runtime](../runtime/zgc10/README.md). Run from the root after restoring sources and supplying those inputs. Keep downloaded release ZIPs separate. Packaging requires a fresh output path and regenerates the local validation record and checksum.

```sh
# Tool variables (optional when the tools are on PATH):
#  macOS:   export JAVA_HOME=/opt/homebrew/opt/openjdk@25/libexec/openjdk.jdk/Contents/Home
#           export LLVM_HOME=/opt/homebrew/opt/llvm VK_INCLUDE=/opt/homebrew/include
#  Linux:   export JAVA_HOME=/usr/lib/jvm/java-25-openjdk-amd64 LLVM_HOME=/usr/lib/llvm-23
#  Windows: export JAVA_HOME="/c/Program Files/Eclipse Adoptium/jdk-25" LLVM_HOME=/c/LLVM
unzip -q inputs/PPSA99874.zip -d build-display
# Extract the four pinned maps from the v1.1 install ZIP.
unzip -p inputs/PPSA73642.zip PPSA73642/assets/java25/client-probe.jar > build-display/release-probe.jar
for map in tumble cavern stonehenge vahido; do
  unzip -p build-display/release-probe.jar "$map-map.zip" > "build-display/$map-map.zip"
done
# On Windows, use `py -3` instead of `python3`.
python3 minigames/tools/test_skywars.py
python3 minigames/tools/test_chest_slots.py
python3 minigames/tools/test_arena_rules.py
python3 minigames/tools/test_hunger.py
python3 minigames/tools/test_tumble.py
(cd VivecraftMod && ./gradlew --no-daemon -Pproject.build.excludeForge=true -Pproject.build.excludeNeoforge=true :fabric:build) > build-display/fabric108.log 2>&1
VivecraftMod/gradlew --no-daemon -p couchcraft build hybridChecks > build-display/couch113.log 2>&1
bash branding/render.sh
bash build-display/compile.sh
bash build-display/test.sh
bash support/check.sh
# PYTHONPATH points to a directory that contains the Python mako package.
PYTHONPATH=/path/to/mako python3 build-display/graphics_present.py \
  --mesa /path/to/PS5_Mesa --sdk inputs/ps5-payload-sdk \
  --platform-include /path/to/PS5_PayloadSDK/platform/include
python3 build-display/link.py > build-display/link2.log 2>&1
python3 build-display/package.py
python3 build-display/test_cursor.py
(cd PSVR2-test-113 && shasum -a 256 -c SHA256SUMS)   # sha256sum -c on Linux
```

The 316 relink kit's `inputs/119-graphics-support.o` was built before the VideoOut present-mode patch. The `graphics_present.py` step rebuilds the patched WSI object from the pinned PS5_Mesa commit, merges it ahead of the kit object and writes `build-display/graphics-present.o` with the `build-display/graphics-present.sha256` digest checked by `link.py`. Omit `--platform-include` when the graphics SDK already contains `target/include/ps5platform`. The pinned Mesa checkout and SDK stay unchanged. The script generates the Mesa headers in `ProsperoCraft/build/wsi-present-kit`.

The `build_lwjgl333_closures.py` step rebuilds the LWJGL 333 closure adapter from `ProsperoCraft/client/ports/libffi/closures_wx.c`. It weakens the six adapter symbols in `build-display/kit/inputs/117-embedded-lwjgl333.o` (extracting that object from `inputs/client316-openal-source-relink.zip` when the kit folder does not exist yet), compiles `closures_wx333.o` with the firmware 14.10 executable-page fallback, and writes checksums under `build-display/lwjgl333-closures/`. `link.py` and `package.py` require these objects. Supply libffi headers under `ProsperoCraft/build/libffi-ps5/target/include` (or `libffi-host`), or pass `--ffi-include` when running the script directly.

The host tests for the VideoOut present modes in `ProsperoCraft/tools` (`test_videoout_present_host.py` for the FIFO worker and `test_videoout_mailbox_host.py` for the mailbox/immediate step) read `build/wsi-diagnostics/wsi_common_videoout.c`, which the WSI diagnostics build and `graphics_present.py` write. Set `HOST_CC` to choose the host compiler and `HOST_NO_SANITIZE=1` if it has no address/undefined sanitizer runtime (for example LLVM-MinGW on Windows).

After hardware testing, copy sce_sys/param.json and sce_sys/icon0.png from the approved ZIP to the repository’s sce_sys directory. Update the tag and test folder in store/prepare.py and follow the [catalog checks](../store/README.md).

The source package and relink control use upstream PPSA99874. The output directory, native diagnostics and Java title identity use PPSA73642. Keep the Java compatibility property app_version at 01.000.316 because the inherited launcher gates Fabric features on it. MCVR's separate contentVersion is set in build-display/package.py. The native launcher version is set in build-display/compile.sh.

The report page is generated from support/index.html during compilation. Update its build label and log filter alongside the native test identifier. Use a clean staging directory for each build. Compare the local validation record (`validation.json` in the output directory) and [store checklist](../store/README.md) before any release.

After verifying the pinned source trees and tagging the release, run `python3 release_sources.py v1.1 build-display/MCVR-v1.1-sources.tar.gz`. This exporter excludes Windows DLLs and executables, including upstream treadmill binaries and unrelated test fixtures. The PS5 Fabric build also excludes desktop OpenVR native dependencies. Run Gradle directly in the exported source trees, or use restore.py in a fresh Git checkout.

Test builds stay local. When updating the pinned source trees, copy their four cumulative patches into `patches/` and run `python3 restore.py --verify` before committing `sources.json`.

### Launcher icons

The native build uses the checked-in lucide_icons.hpp. To update it, install Playwright with Chromium and run `node branding/lucide.cjs` from the repository root after restoring the source tree. Set CHROME_BIN for a local Chromium executable. Copy the generated header into the matching src/ProsperoCraft directory before taking a snapshot. The inputs under branding/lucide come from lucide-static 0.468.0.
