import sys
import time


class HelloWorldPrinter:
    def get_hello_message(self) -> str:
        return "Hello, World!"

    def print_hello_world(self) -> None:
        print(self.get_hello_message())


def greet(name: str) -> None:
    print(f"Hello, {name}!")


def repeat(count: int) -> None:
    for _ in range(count):
        HelloWorldPrinter().print_hello_world()


def soak(times: int = 7200, interval: float = 1.0) -> bool:
    with open("soak_record.txt", "a", encoding="utf-8") as record:
        record.write("開始\n")
        record.flush()
        passed = True
        for _ in range(times):
            passed = HelloWorldPrinter().get_hello_message() == "Hello, World!" and passed
            time.sleep(interval)
        record.write("合格\n" if passed else "不合格\n")
    return passed


def main(argv) -> int:
    if not argv:
        HelloWorldPrinter().print_hello_world()
    elif argv[0] == "--name" and len(argv) == 2:
        greet(argv[1])
    elif argv[0] == "--count" and len(argv) == 2 and argv[1].isdigit():
        repeat(int(argv[1]))
    elif argv == ["--soak"]:
        passed = soak()
        print("検査が終わりました")
        return 0 if passed else 1
    else:
        print("使い方: hello.py [--name 名前 | --count 回数 | --soak]", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
