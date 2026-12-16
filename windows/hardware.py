"""Small, dependency-free hardware probe used before and after installing PyTorch."""
import ctypes
import json
import os
import shutil
import subprocess
import sys


def memory_gib():
    if os.name == "nt":
        class Memory(ctypes.Structure):
            _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
                (name, ctypes.c_uint64) for name in
                ("physical", "available", "page", "freepage", "virtual", "freevirtual", "extended")
            ]
        status = Memory()
        status.length = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return round(status.physical / (1024**3))
    return 0


def choose(ram, gpu, vram, cuda):
    # Some drivers report slightly less than the nominal 12 GiB.
    standard = cuda and ram >= 30 and vram >= 11500
    video_ai = cuda and vram >= 5600 and ram >= 15
    return dict(ram=ram, gpu=gpu, vram=vram, cuda=cuda,
                profile="standard" if standard else "lite",
                brain_model="gemma3:12b" if standard else "gemma3:4b",
                motion_mode="ai" if video_ai else "fast", video_ai=video_ai)


def detect(bootstrap=False):
    ram = memory_gib()
    name, vram, cuda = "", 0, False
    smi = shutil.which("nvidia-smi")
    if smi:
        try:
            lines = subprocess.check_output([smi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                                            timeout=10, text=True, errors="replace", stderr=subprocess.DEVNULL)
            name, amount = lines.splitlines()[0].rsplit(",", 1)
            vram = int(amount.strip())
        except (ValueError, OSError, IndexError, subprocess.SubprocessError):
            pass
    if not bootstrap:
        try:
            import torch
            if torch.cuda.is_available():
                card = torch.cuda.get_device_properties(0)
                # A driver alone does not guarantee working CUDA kernels.
                (torch.ones(1, device="cuda") + 1).item()
                name, vram, cuda = card.name, card.total_memory // 1048576, True
        except (ImportError, RuntimeError, OSError, AssertionError):
            pass
    return choose(ram, name, vram, cuda)


if __name__ == "__main__":
    print(json.dumps(detect("--bootstrap" in sys.argv)))
