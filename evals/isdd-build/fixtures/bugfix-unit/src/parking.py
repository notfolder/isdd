import sys

USAGE = "使い方: parking.py --minutes <1 から 1440 の整数> --day <平日か休日> [--member]"
CAP = {False: 1200, True: 1800}


def calc_fee(minutes: int, holiday: bool, member: bool) -> int:
    units = max(0, -(-(minutes - 30) // 30))
    fee = units * 100
    if member:
        fee = fee * 75 // 100 // 10 * 10
    return min(fee, CAP[holiday])


def parse_minutes(text: str) -> int:
    minutes = int(text)
    if not 1 <= minutes <= 1440:
        raise ValueError(text)
    return minutes


def main(argv) -> int:
    values = {}
    rest = list(argv)
    try:
        while rest:
            key = rest.pop(0)
            if key == "--member":
                values["member"] = True
            elif key == "--minutes":
                values["minutes"] = parse_minutes(rest.pop(0))
            elif key == "--day":
                values["holiday"] = {"平日": False, "休日": True}[rest.pop(0)]
            else:
                raise ValueError(key)
        fee = calc_fee(values["minutes"], values["holiday"], values.get("member", False))
    except (ValueError, KeyError, IndexError):
        print(USAGE, file=sys.stderr)
        return 2
    print(f"{fee}円")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
