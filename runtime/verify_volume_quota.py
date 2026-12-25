"""Operator-only bounded proof that the configured Docker volume driver enforces a hard quota.

Run on the dedicated Linux runtime host. Requires a digest-pinned image containing
/bin/sh and dd. Creates and always removes a temporary 16 MiB volume/container.
"""
import argparse
import os
import re
import subprocess
import sys
import uuid


def run(*args, check=True):
    result = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=120)
    if check and result.returncode:
        raise RuntimeError((result.stderr or result.stdout).strip()[:500])
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--driver", default=os.getenv("RUNTIME_VOLUME_DRIVER", ""))
    parser.add_argument("--size-option", default=os.getenv("RUNTIME_VOLUME_SIZE_OPTION", "size"))
    parser.add_argument("--size-suffix", default=os.getenv("RUNTIME_VOLUME_SIZE_SUFFIX", "M"))
    parser.add_argument("--image", default=os.getenv("RUNTIME_QUOTA_TEST_IMAGE", ""))
    args = parser.parse_args()
    if not args.driver or args.driver == "local" or not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", args.size_option):
        parser.error("A non-local driver and valid size option are required")
    if args.size_suffix not in {"M", "G"} or not re.fullmatch(r".+@sha256:[0-9a-f]{64}", args.image):
        parser.error("Use M/G and a digest-pinned test image")
    suffix = uuid.uuid4().hex[:12]
    volume, name = f"kuroai-quota-probe-{suffix}", f"kuroai-quota-probe-{suffix}"
    created = False
    try:
        run("volume", "create", "--driver", args.driver, "--opt", f"{args.size_option}=16{args.size_suffix}", "--label", "kuroai.managed=true", volume)
        created = True
        run("run", "--name", name, "--network", "none", "--mount", f"type=volume,source={volume},target=/probe", "--entrypoint", "/bin/sh", args.image, "-c", "dd if=/dev/zero of=/probe/probe.bin bs=1M count=17 conv=fsync")
        print("FAIL: a 16 MiB quota accepted a 17 MiB write")
        return 2
    except RuntimeError as exc:
        message = str(exc).lower()
        if any(term in message for term in ("no space left", "disk quota exceeded", "quota exceeded")):
            print("PASS: driver rejected a write beyond the configured 16 MiB quota")
            return 0
        print(f"INCONCLUSIVE: write failed for a reason other than quota exhaustion: {exc}", file=sys.stderr)
        return 3
    finally:
        run("rm", "-f", name, check=False)
        if created:
            run("volume", "rm", "-f", volume, check=False)


if __name__ == "__main__":
    raise SystemExit(main())
