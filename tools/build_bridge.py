"""Build libmobixpy.so (the C bridge to Python) for each CPU type, with the Android NDK.

Mobix's release attaches these files, so `mobix build apk` on your computer needs no NDK and
no CMake (a download of more than 1 GB). Run by CI:

    python tools/build_bridge.py out/          # needs ANDROID_NDK_HOME (or ANDROID_NDK_LATEST_HOME)

Writes out/libmobixpy-py3.14-arm64-v8a.so and out/libmobixpy-py3.14-x86_64.so.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mobix.build_native import ABIS, PYTHON_VERSION, client_source, stage_python  # noqa: E402


def main(out: Path) -> None:
    ndk = os.environ.get("ANDROID_NDK_HOME") or os.environ.get("ANDROID_NDK_LATEST_HOME") or os.environ.get("ANDROID_NDK")
    if not ndk:
        sys.exit("Set ANDROID_NDK_HOME to the Android NDK.")
    cmake = shutil.which("cmake")
    if not cmake:
        sys.exit("cmake is needed.")
    py = ".".join(PYTHON_VERSION.split(".")[:2])
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        client = Path(tmp) / "client"
        shutil.copytree(client_source() / "android", client / "android")
        for abi in ABIS:
            stage_python(client, abi)
            src = client / "android" / "app" / "src" / "main" / "cpp"
            work = Path(tmp) / f"build-{abi}"
            subprocess.run([cmake, "-S", str(src), "-B", str(work), "-DCMAKE_BUILD_TYPE=Release",
                            f"-DCMAKE_TOOLCHAIN_FILE={ndk}/build/cmake/android.toolchain.cmake",
                            f"-DANDROID_ABI={abi}", "-DANDROID_PLATFORM=android-24"], check=True)
            subprocess.run([cmake, "--build", str(work)], check=True)
            built = work / "libmobixpy.so"
            data = built.read_bytes()
            if b"Py_InitializeFromConfig" not in data:
                sys.exit(f"{abi}: the empty bridge was built (Python was not staged)")
            dest = out / f"libmobixpy-py{py}-{abi}.so"
            strip = next(Path(ndk).glob("toolchains/llvm/prebuilt/*/bin/llvm-strip*"))
            subprocess.run([str(strip), "--strip-unneeded", "-o", str(dest), str(built)], check=True)
            print(f"{dest}  {dest.stat().st_size} bytes")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "out"))
