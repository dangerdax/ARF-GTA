"""Local evaluator: runs tests, language interop demo and small benchmark."""
import subprocess
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
for args in [
    [sys.executable,"-m","unittest","discover","-s","tests","-v"],
    [sys.executable,"-m","relayfabric.demo"],
    [sys.executable,"-m","relayfabric.benchmark","--nodes","512","--workloads","telemetry","compressible","high_alert","full_retrieval","small_records"],
]:
    subprocess.run(args,cwd=ROOT,check=True)
