#!/usr/bin/env python3
"""Build build-display/graphics-present.o with the VideoOut present modes.

The 316 relink kit's inputs/119-graphics-support.o was built before
client/ports/mesa/0012-videoout-present-modes.patch. This rebuilds only the
patched wsi_common_videoout.c from the pinned PS5_Mesa source and links it
ahead of the kit object with ld.lld -r --allow-multiple-definition, so every
caller of the VideoOut WSI entry points binds to the present-mode code.
The pinned Mesa checkout and the graphics SDK are not modified.
"""
import argparse, hashlib, json, re, shutil, subprocess, sys
from pathlib import Path
from zipfile import ZipFile

REPO = Path(__file__).resolve().parents[1]
ROOT = REPO / 'ProsperoCraft'
LOCK = json.loads((ROOT / 'client/graphics/sources.json').read_text())
PATCH_DIR = ROOT / 'client/ports/mesa'
PATCHES = ['0001-videoout-checkpoints', '0002-videoout-open-retry', '0003-videoout-resources',
           '0004-videoout-early-owner', '0005-videoout-present-progress', '0006-videoout-menu-cursor',
           '0007-videoout-keyboard-overlay', '0008-videoout-reserved-worker', '0009-input-present-checkpoints',
           '0012-videoout-present-modes']
HEADERS = ['keyboard_overlay.h', 'keyboard_layout.h']
MARKERS = [b'WSI present mode selected', b'present mode (requested', b'wsi/videoout: %s present mode',
           b'MCVR_PRESENT_MODE']
SOURCE_SHA256 = {
    'src/vulkan/wsi/wsi_common_videoout.c': 'a8347cdbd73959b7c5cccf4dd3047434933c44250964306c42f1b776f6dbcea3',
    'src/vulkan/wsi/wsi_common.h': '40976301f349f81a36a72edebf06fb7c0b9f50bf92bf99bb0d48169acec66d47',
    'src/vulkan/wsi/wsi_common_private.h': 'c629390de12b4911108041c3e59465799c0023930951431cf4f32467040bd3e4',
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(*args, **kw):
    subprocess.run(list(map(str, args)), check=True, **kw)


def generate(mesa, gen):
    xml = mesa / 'src/vulkan/registry/vk.xml'
    vu = mesa / 'src/vulkan/util'
    spirv = mesa / 'src/compiler/spirv'
    (gen / 'compiler/spirv').mkdir(parents=True, exist_ok=True)
    targets = [
        (gen / 'wsi_common_entrypoints.h', [vu / 'vk_entrypoints_gen.py', '--xml', xml, '--proto', '--weak', '--out-h', gen / 'wsi_common_entrypoints.h', '--out-c', gen / 'wsi_common_entrypoints.c', '--prefix', 'wsi', '--beta', 'false']),
        (gen / 'vk_common_entrypoints.h', [vu / 'vk_entrypoints_gen.py', '--xml', xml, '--proto', '--weak', '--out-h', gen / 'vk_common_entrypoints.h', '--out-c', gen / 'vk_common_entrypoints.c', '--prefix', 'vk_common', '--beta', 'false']),
        (gen / 'vk_dispatch_table.h', [vu / 'vk_dispatch_table_gen.py', '--xml', xml, '--out-c', gen / 'vk_dispatch_table.c', '--out-h', gen / 'vk_dispatch_table.h', '--beta', 'false']),
        (gen / 'vk_enum_defines.h', [vu / 'gen_enum_to_str.py', '--xml', xml, '--out-c', gen / 'vk_enum_to_str.c', '--out-h', gen / 'vk_enum_to_str.h', '--out-d', gen / 'vk_enum_defines.h', '--beta', 'false']),
        (gen / 'vk_struct_type_cast.h', [vu / 'vk_struct_type_cast_gen.py', '--xml', xml, '--out', gen / 'vk_struct_type_cast.h', '--beta', 'false']),
        (gen / 'vk_physical_device_features.h', [vu / 'vk_physical_device_features_gen.py', '--xml', xml, '--out-c', gen / 'vk_physical_device_features.c', '--out-h', gen / 'vk_physical_device_features.h', '--beta', 'false']),
        (gen / 'vk_physical_device_properties.h', [vu / 'vk_physical_device_properties_gen.py', '--xml', xml, '--out-c', gen / 'vk_physical_device_properties.c', '--out-h', gen / 'vk_physical_device_properties.h', '--beta', 'false']),
        (gen / 'vk_cmd_queue.h', [vu / 'vk_cmd_queue_gen.py', '--xml', xml, '--out-c', gen / 'vk_cmd_queue.c', '--out-h', gen / 'vk_cmd_queue.h', '--beta', 'false']),
        (gen / 'vk_extensions.h', [vu / 'vk_extensions_gen.py', '--xml', xml, '--out-h', gen / 'vk_extensions.h', '--out-c', gen / 'vk_extensions.c']),
        (gen / 'compiler/spirv/spirv_info.h', [spirv / 'spirv_info_gen.py', '--json', spirv / 'spirv.core.grammar.json', '--out-h', gen / 'compiler/spirv/spirv_info.h', '--out-c', gen / 'compiler/spirv/spirv_info.c']),
        (gen / 'compiler/spirv/vtn_generator_ids.h', [spirv / 'vtn_generator_ids_h.py', spirv / 'spir-v.xml', gen / 'compiler/spirv/vtn_generator_ids.h']),
    ]
    for output, command in targets:
        if not output.exists():
            run(sys.executable, *command)


def nm(path, *flags):
    return subprocess.run(['llvm-nm', *flags, str(path)], capture_output=True, text=True, check=True).stdout


def extern_sizes(path):
    sizes = {}
    for line in nm(path, '--defined-only', '--extern-only', '-S').splitlines():
        parts = line.split()
        if len(parts) == 4:
            try:
                sizes[parts[3]] = int(parts[1], 16)
            except ValueError:
                pass
    return sizes


def undefined(path):
    return {line.split()[-1] for line in nm(path, '-u').splitlines() if line.strip()}


def disassembly(path, symbol):
    output = subprocess.run(['llvm-objdump', '-d', '--no-show-raw-insn', f'--disassemble-symbols={symbol}', str(path)],
                            capture_output=True, text=True, check=True).stdout
    return [line.strip() for line in output.splitlines() if re.match(r'^\s*[0-9a-f]+:\s', line)]


def merge(args, work, gen, platform_include):
    mesa = args.mesa
    source = work / 'wsi_common_videoout.c'
    obj = args.work / 'wsi_common_videoout.c.o'
    flags = [
        args.clang, '-target', 'x86_64-sie-ps5',
        '-isysroot', args.sdk, '-isystem', args.sdk / 'target/include',
        f'-I{mesa / "include"}', f'-I{mesa / "src"}', f'-I{mesa / "src/util"}',
        f'-I{mesa / "src/vulkan/util"}', f'-I{mesa / "src/vulkan/runtime"}',
        f'-I{mesa / "src/vulkan/wsi"}', f'-I{mesa / "src/vulkan/registry"}',
        f'-I{mesa / "src/compiler"}', f'-I{gen}', f'-I{platform_include}',
        '-DHAVE_PTHREAD', '-DHAVE_STRUCT_TIMESPEC', '-D_GNU_SOURCE', '-DMESA_WSI_VIDEOOUT',
        '-march=x86-64', '-msse2', '-mno-avx', '-mno-avx2', '-mno-fma', '-O2', '-DNDEBUG',
        '-fPIC', '-fno-plt', '-fno-stack-protector', '-femulated-tls', '-fno-exceptions',
        '-ffunction-sections', '-fdata-sections', '-fvisibility=hidden',
        '-c', source, '-o', obj,
    ]
    run(*flags)
    merged = args.work / 'graphics-present.o'
    run(args.ld, '-r', obj, args.kit, '--allow-multiple-definition', '-o', merged)
    new_sizes, kit_sizes, out_sizes = extern_sizes(obj), extern_sizes(args.kit), extern_sizes(merged)
    defined = [line.split()[-1] for line in nm(merged, '--defined-only', '--extern-only').splitlines() if len(line.split()) == 3]
    assert len(defined) == len(set(defined)), 'duplicate global definitions after merge'
    for symbol, size in new_sizes.items():
        assert symbol in out_sizes, symbol
        if symbol in kit_sizes and kit_sizes[symbol] != size:
            assert out_sizes[symbol] == size, f'kit definition of {symbol} was kept'
    for symbol in sorted(set(new_sizes) & set(kit_sizes)):
        rebuilt, merged_code = disassembly(obj, symbol), disassembly(merged, symbol)
        assert rebuilt and merged_code[:len(rebuilt)] == rebuilt, f'kit definition of {symbol} was kept'
    assert undefined(merged) == undefined(args.kit), 'undefined symbols changed'
    data = merged.read_bytes()
    for marker in MARKERS:
        assert marker in data, marker
    return obj, merged


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mesa', type=Path, default=ROOT / '.tools/PS5_Mesa', help='pinned PS5_Mesa source checkout')
    parser.add_argument('--sdk', type=Path, default=ROOT / '.tools/graphics-sdk', help='graphics SDK sysroot')
    parser.add_argument('--platform-include', type=Path, help='directory containing ps5platform headers (default: SDK target include)')
    parser.add_argument('--kit', type=Path, default=REPO / 'build-display/kit/inputs/119-graphics-support.o')
    parser.add_argument('--out', type=Path, default=REPO / 'build-display/graphics-present.o')
    parser.add_argument('--work', type=Path, default=ROOT / 'build/wsi-present-kit')
    parser.add_argument('--clang', default='clang')
    parser.add_argument('--ld', default='ld.lld')
    args = parser.parse_args()
    args.mesa, args.sdk = args.mesa.resolve(), args.sdk.resolve()
    args.kit, args.out, args.work = args.kit.resolve(), args.out.resolve(), args.work.resolve()
    platform_include = (args.platform_include or (args.sdk / 'target/include')).resolve()
    pin = LOCK['mesa']['commit']
    relative = 'src/vulkan/wsi/wsi_common_videoout.c'
    if (args.mesa / '.git').exists():
        head = subprocess.check_output(['git', '-C', str(args.mesa), 'rev-parse', 'HEAD'], text=True).strip()
        assert head == pin, f'PS5_Mesa checkout is {head}, expected {pin}'
        assert subprocess.check_output(['git', '-C', str(args.mesa), 'show', f'{pin}:{relative}']) == (args.mesa / relative).read_bytes(), 'PS5_Mesa WSI input is modified'
    for name, expected in SOURCE_SHA256.items():
        if (args.mesa / '.git').exists():
            data = subprocess.check_output(['git', '-C', str(args.mesa), 'show', f'{pin}:{name}'])
        else:
            data = (args.mesa / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == expected, f'PS5_Mesa {name} does not match the pinned WSI source'
    original = (args.mesa / relative).read_bytes()
    if not args.kit.exists() and args.kit.name == '119-graphics-support.o':
        archive = REPO / 'inputs/client316-openal-source-relink.zip'
        if archive.exists():
            args.kit.parent.mkdir(parents=True, exist_ok=True)
            with ZipFile(archive) as z:
                args.kit.write_bytes(z.read('inputs/' + args.kit.name))
    assert args.kit.exists(), f'Missing kit object {args.kit}'
    work, gen = args.work / 'wsi', args.work / 'gen'
    work.mkdir(parents=True, exist_ok=True)
    source = work / 'wsi_common_videoout.c'
    source.write_bytes(original)
    for name in HEADERS:
        shutil.copy2(PATCH_DIR / name, work / name)
    for name in PATCHES:
        run('git', 'apply', '--unsafe-paths', f'--directory={work}', PATCH_DIR / f'{name}.patch', cwd=ROOT)
    if 'MCVR_PRESENT_MODE' not in source.read_text():
        raise SystemExit('present-mode patch did not apply')
    generate(args.mesa, gen)
    obj, merged = merge(args, work, gen, platform_include)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(merged, args.out)
    digest = sha(args.out)
    args.out.with_suffix('.sha256').write_text(digest + '\n')
    host = ROOT / 'build/wsi-diagnostics'
    host.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, host / 'wsi_common_videoout.c')
    print('PASS graphics present support', args.out, digest, 'wsi object', sha(obj))


if __name__ == '__main__':
    main()
