#!/usr/bin/env python3
"""Build the LWJGL 333 closure wrapper and weaken the kit's old adapter.

The kit object 117-embedded-lwjgl333.o defines the six lwjgl333_ wrapper
symbols with the old RX-only policy. Weaken those definitions in a copy and
compile closures_wx.c with the same symbol prefix so the new strong
definitions win at link time.
"""
from pathlib import Path
from zipfile import ZipFile
import argparse
import hashlib
import json
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
KIT_OBJECT = 'inputs/117-embedded-lwjgl333.o'
DEFAULT_KIT = ROOT / 'build-display/kit' / KIT_OBJECT
SYMBOLS = (
    'lwjgl333_ffi_closure_alloc',
    'lwjgl333_ffi_closure_free',
    'lwjgl333_ffi_data_to_code_pointer',
    'lwjgl333_ffi_prep_closure_loc',
    'lwjgl333_ffi_tramp_is_present',
    'lwjgl333_prospero_ffi_reserve_prime',
)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def find_tool(name, llvm_home):
    if llvm_home:
        path = Path(llvm_home) / 'bin' / name
        if path.is_file():
            return str(path)
    found = shutil.which(name)
    if found:
        return found
    clang = shutil.which('clang')
    if clang:
        path = Path(clang).resolve().parent / name
        if path.is_file():
            return str(path)
    raise SystemExit('Missing tool: ' + name + ' (set LLVM_HOME or --llvm-home)')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ffi-include', type=Path)
    parser.add_argument('--llvm-home', type=Path)
    parser.add_argument('--kit-obj', type=Path,
                        default=ROOT / 'build-display/kit' / KIT_OBJECT)
    parser.add_argument('--source', type=Path,
                        default=ROOT / 'ProsperoCraft/client/ports/libffi/closures_wx.c')
    parser.add_argument('--sdk', type=Path, default=ROOT / 'inputs/ps5-payload-sdk')
    parser.add_argument('--output-dir', type=Path,
                        default=ROOT / 'build-display/lwjgl333-closures')
    args = parser.parse_args()

    kit = args.kit_obj.resolve()
    if not kit.exists() and kit == DEFAULT_KIT.resolve():
        archive = ROOT / 'inputs/client316-openal-source-relink.zip'
        if archive.exists():
            with ZipFile(archive) as z:
                kit.parent.mkdir(parents=True, exist_ok=True)
                kit.write_bytes(z.read(KIT_OBJECT))
    if not kit.exists():
        raise SystemExit('Missing kit object ' + str(kit))
    manifest_path = kit.parent.parent / 'manifest.json'
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        row = next(f for f in manifest['files'] if f['path'] == KIT_OBJECT)
        if sha(kit) != row['sha256']:
            raise SystemExit('Kit object does not match manifest: ' + str(kit))

    include = args.ffi_include
    if include is None:
        for candidate in (ROOT / 'ProsperoCraft/build/libffi-ps5/target/include',
                          ROOT / 'ProsperoCraft/build/libffi-host/target/include'):
            if all((candidate / n).is_file() for n in ('ffi.h', 'ffitarget.h')):
                include = candidate
                break
        if include is None:
            raise SystemExit('Missing ffi.h and ffitarget.h; pass --ffi-include')
    include = include.resolve()
    for name in ('ffi.h', 'ffitarget.h'):
        if not (include / name).is_file():
            raise SystemExit('Missing ' + name + ' in ' + str(include))

    clang = find_tool('clang', args.llvm_home)
    objcopy = find_tool('llvm-objcopy', args.llvm_home)
    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)

    weakened = out / '117-weakened.o'
    command = [objcopy]
    for symbol in SYMBOLS:
        command.append('--weaken-symbol=' + symbol)
    command += [str(kit), str(weakened)]
    subprocess.run(command, check=True)
    (out / '117-weakened.sha256').write_text(sha(weakened) + '\n')

    wrapper = out / 'closures_wx333.o'
    flags = [
        '-std=c11', '-D_GNU_SOURCE', '-O2', '-fPIC', '-fno-plt',
        '-target', 'x86_64-sie-ps5', '-march=x86-64', '-msse2',
        '-mno-avx', '-mno-avx2', '-mno-fma',
        '-fvisibility-nodllstorageclass=default', '-fno-stack-protector', '-femulated-tls',
        '-isysroot', str(args.sdk.resolve()),
        '-isystem', str((args.sdk / 'target/include').resolve()),
        '-I', str(include), '-DPROSPERO_FFI_RESERVE_COUNT=512',
    ]
    for local, prefixed in (
        ('ffi_closure_alloc', 'lwjgl333_ffi_closure_alloc'),
        ('ffi_closure_free', 'lwjgl333_ffi_closure_free'),
        ('ffi_prep_closure_loc', 'lwjgl333_ffi_prep_closure_loc'),
        ('ffi_data_to_code_pointer', 'lwjgl333_ffi_data_to_code_pointer'),
        ('ffi_tramp_is_present', 'lwjgl333_ffi_tramp_is_present'),
        ('prospero_ffi_reserve_prime', 'lwjgl333_prospero_ffi_reserve_prime'),
    ):
        flags.append('-D' + local + '=' + prefixed)
    subprocess.run([clang, *flags, '-c', str(args.source.resolve()), '-o', str(wrapper)], check=True)
    (out / 'closures_wx333.sha256').write_text(sha(wrapper) + '\n')

    print('Built', weakened, sha(weakened))
    print('Built', wrapper, sha(wrapper))


if __name__ == '__main__':
    main()
