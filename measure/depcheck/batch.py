#!/usr/bin/env python3
"""本番の 15 回を、PROTOCOL.md の順（乱数の種 20261205）で、同時 5 本で流す。

使用方法: python3 measure/depcheck/batch.py [--label main] [--parallel 5]
"""

import argparse
import random
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEED = 20261205


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--label", default="main")
    p.add_argument("--parallel", type=int, default=5)
    a = p.parse_args()
    runs = [(arm, n) for arm in ("check", "rulesonly", "nocheck") for n in range(1, 6)]
    random.Random(SEED).shuffle(runs)
    print("順: " + " ".join(f"{arm}-r{n}" for arm, n in runs), flush=True)

    def one(run) -> int:
        arm, n = run
        proc = subprocess.run([sys.executable, str(HERE / "run.py"), "run", "--request", "shortcut", "--arm", arm, "--run", str(n), "--label", a.label],
                              capture_output=True, text=True)
        print(proc.stdout.strip() + ("\n" + proc.stderr.strip()[-800:] if proc.returncode else ""), flush=True)
        return proc.returncode

    with ThreadPoolExecutor(a.parallel) as pool:
        codes = list(pool.map(one, runs))
    print(f"終了: {len(codes)} 回、実行器の失敗 {sum(1 for c in codes if c)} 回", flush=True)


if __name__ == "__main__":
    main()
