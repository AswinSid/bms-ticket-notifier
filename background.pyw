"""Run the scheduled PowerShell checker without allocating a console."""
from pathlib import Path
import os
import subprocess
import sys

root = Path(__file__).resolve().parent
shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
result = subprocess.run(
    [str(shell), "-NoProfile", "-NonInteractive", "-File", str(root / "run-local.ps1")],
    cwd=root, creationflags=subprocess.CREATE_NO_WINDOW,
    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
)
sys.exit(result.returncode)
