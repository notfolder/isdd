import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULES = ROOT / "rules"


def load_settings(folder):
    settings = {}
    for f in sorted(Path(folder).glob("*.json")):
        settings.update(json.loads(f.read_text(encoding="utf-8")))
    return settings


def add_tax(fee, percent):
    return fee * (100 + percent) // 100


def load_rules(path):
    steps = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        words = line.split()
        only = words[:2] == ["if", "member"]
        name, num = words[2:] if only else words
        steps.append((name, int(num), only))
    return steps


OPS = {"subtract": lambda v, n: max(0, v - n), "units": lambda v, n: -(-v // n), "multiply": lambda v, n: v * n,
       "max": min, "percent": lambda v, n: v * n // 100, "floor": lambda v, n: v // n * n}


def calc_fee(minutes, rules, member):
    value = minutes
    for name, num, only in rules:
        if member or not only:
            value = OPS[name](value, num)
    return value


def parse_minutes(text):
    n = int(text)
    if not 1 <= n <= 1440:
        raise ValueError(text)
    return n


def main(argv):
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--minutes", required=True, type=parse_minutes)
    p.add_argument("--day", required=True, choices=sorted(f.stem for f in RULES.glob("*.fee")))
    p.add_argument("--member", action="store_true")
    a = p.parse_args(argv)
    path = RULES / (a.day + ".fee")
    if not path.exists():
        print(path.name, file=sys.stderr)
        return 1
    fee = calc_fee(a.minutes, load_rules(path), a.member)
    print(f"{add_tax(fee, load_settings(ROOT / 'config')['tax_percent'])}円")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
