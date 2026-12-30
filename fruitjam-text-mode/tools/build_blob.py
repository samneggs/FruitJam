#!/usr/bin/env python3
"""Build a position-independent Cortex-M33 image callable from MicroPython.

  build_blob.py -o engine.bin engine.cpp kernels.s [-O2] [-DNAME=1] [-Iinclude]

Writes engine.bin, engine.elf, engine.lst. Fails if the image has .data, .bss,
.got or static constructors, if entry() is not at offset 0, or if linking at two
addresses gives different bytes (an absolute address is embedded). libc is linked
only for the memcpy/memset calls GCC emits itself.
Prints size, SHA-256 and the largest stack frames.
"""
import argparse, hashlib, pathlib, re, subprocess, sys, tempfile

T = "arm-none-eabi-"
CPU = "-mcpu=cortex-m33 -mthumb -mfloat-abi=hard -mfpu=fpv5-sp-d16".split()
CC = ("-ffreestanding -fpie -fno-common -ffunction-sections -fstack-usage "
      "-Wall -Wextra").split()
CXX = "-std=c++17 -fno-exceptions -fno-rtti -fno-threadsafe-statics -fno-use-cxa-atexit".split()
BASES = ("0", "0x11112000")


def run(*cmd):
    p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if p.stderr:
        sys.stderr.write(p.stderr)
    if p.returncode:
        sys.exit("FAILED: " + " ".join(map(str, cmd)))
    return p.stdout


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sources", nargs="+")
    ap.add_argument("-o", "--out", default="engine.bin")
    a, flags = ap.parse_known_args()
    if not any(f.startswith("-O") for f in flags):
        flags.append("-O2")
    out = pathlib.Path(a.out)
    ld = pathlib.Path(__file__).with_name("blob.ld")

    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d)
        objs = []
        for i, s in enumerate(a.sources):
            o = d / f"{i}_{pathlib.Path(s).stem}.o"
            asm = s.endswith((".s", ".S"))
            cxx = s.endswith((".cpp", ".cc"))
            run(T + ("g++" if cxx else "gcc"), *CPU, *([] if asm else CC),
                *(CXX if cxx else []), *flags, "-c", s, "-o", o)
            objs.append(o)
        images = []
        for n, base in enumerate(BASES):
            elf = d / f"{n}.elf"
            run(T + "gcc", *CPU, "-nostdlib", "-static", "-Wl,--gc-sections",
                "-Wl,--no-warn-rwx-segments", f"-Wl,-Ttext={base}", "-T", ld, *objs,
                "-lc", "-lgcc", "-o", elf)
            for line in run(T + "size", "-A", elf).splitlines():
                m = re.match(r"\.(data|bss|got)\S*\s+(\d+)", line)
                if m and int(m[2]):
                    sys.exit(f"FAILED: .{m[1]} holds {m[2]} bytes; "
                             "writable globals belong in the context; pointer tables need offsets or a switch")
            run(T + "objcopy", "-O", "binary", "-j", ".text", elf, d / f"{n}.bin")
            images.append((d / f"{n}.bin").read_bytes())
        if images[0] != images[1]:
            sys.exit("FAILED: image depends on its link address (look for pointer tables)")
        entry = [l for l in run(T + "nm", d / "0.elf").splitlines() if l.endswith(" entry")]
        if not entry or int(entry[0].split()[0], 16) & ~1:
            sys.exit('FAILED: entry() is not at offset 0; put it in section ".first"')
        out.write_bytes(images[0])
        out.with_suffix(".elf").write_bytes((d / "0.elf").read_bytes())
        out.with_suffix(".lst").write_text(run(T + "objdump", "-dC", d / "0.elf"))
        frames = sorted(((int(f[1]), f[0].split(":")[-1], f[2])
                         for u in d.glob("*.su")
                         for f in (l.split("\t") for l in u.read_text().splitlines())),
                        reverse=True)

    print(f"{out}: {len(images[0])} bytes")
    print("sha256", hashlib.sha256(images[0]).hexdigest())
    for n, name, kind in frames[:3]:
        print(f"stack {n:5} {kind:8} {name}")


if __name__ == "__main__":
    main()
