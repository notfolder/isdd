"""source_scanner.py の単体テスト。言語ごとの見本から、型・関数・メソッドの定義と、非公開の区別を取り出せることを確かめる。

期待値の書き方: 「c:型」「f:型の外の関数」「m:型.メソッド」。先頭の「-」は非公開。
"""

import sys
import unittest

from helpers import SCRIPTS

sys.path.insert(0, str(SCRIPTS))
import source_scanner  # noqa: E402


def describe(content: str, ext: str) -> str:
    result = source_scanner.scan(content, ext)
    return " ".join(("" if d.public else "-") + d.kind[0] + ":" + (d.owner + "." if d.owner else "") + d.name for d in result.defs)


SAMPLES = {
    'a.cs': (
        'using System;\nnamespace Shop.Orders\n{\n    // class Fake { void Nope() {} }\n    public class OrderService : IOrderService\n    {\n        private readonly string _name = "class Str { }";\n        public OrderService(IRepo repo) { _repo = repo; }\n        public async Task<Order> PlaceOrder(int id, string note = "x")\n        {\n            if (id > 0) { return await Load(id); }\n            foreach (var x in items) { Console.WriteLine(x); }\n            var f = new Foo(1);\n            return null;\n        }\n        public int Count => _items.Count;\n        public string Describe() => $"n={_name}";\n        private void Hidden() { }\n        void DefaultPrivate() { }\n        internal static List<Dictionary<string, int>> Build(\n            int a,\n            int b)\n        {\n            return null;\n        }\n        public class Inner { public void Go() { } }\n    }\n    public interface IOrderService { Task<Order> PlaceOrder(int id, string note); }\n    public record Money(decimal Amount);\n    public enum Kind { A, B }\n    public struct Point { public int X; public int Len() { return 1; } }\n}\n',
        'c:OrderService m:OrderService.PlaceOrder m:OrderService.Describe -m:OrderService.Hidden -m:OrderService.DefaultPrivate m:OrderService.Build c:Inner m:Inner.Go c:IOrderService m:IOrderService.PlaceOrder c:Money c:Kind c:Point m:Point.Len',
        'Shop.Orders',
    ),
    'b.kt': (
        'package shop.orders\nimport okhttp3.OkHttpClient\ndata class Order(val id: Int)\nclass OrderService(private val repo: Repo) {\n    fun place(id: Int): Order {\n        val x = listOf(1).map { it + 1 }\n        if (x.isEmpty()) { return Order(0) }\n        return Order(id)\n    }\n    private fun hidden() = 1\n    fun short() = repo.count()\n    companion object {\n        fun create(): OrderService = OrderService(Repo())\n    }\n}\nfun String.shout(): String = uppercase()\nfun topLevel() { }\nobject Registry { fun get(): Int = 1 }\ninterface Repo { fun count(): Int }\n',
        'c:Order c:OrderService m:OrderService.place -m:OrderService.hidden m:OrderService.short m:OrderService.create f:shout f:topLevel c:Registry m:Registry.get c:Repo m:Repo.count',
        'shop.orders',
    ),
    'c.swift': (
        'import Foundation\nstruct Order { let id: Int }\nfinal class OrderService {\n    static let shared = OrderService()\n    class func make() -> OrderService { return OrderService() }\n    func place(id: Int) -> Order {\n        let s = "struct Fake { }"\n        items.forEach { print($0) }\n        return Order(id: id)\n    }\n    private func hidden() { }\n    init() { }\n}\nextension OrderService {\n    func extra() { }\n}\nprotocol Repo { func count() -> Int }\nenum Kind { case a, b; func label() -> String { return "" } }\nfunc topLevel() { }\n',
        'c:Order c:OrderService m:OrderService.make m:OrderService.place -m:OrderService.hidden m:OrderService.extra c:Repo m:Repo.count c:Kind m:Kind.label f:topLevel',
        '',
    ),
    'd.ts': (
        "import { x } from './x';\nexport class OrderService {\n  private repo: Repo;\n  constructor(repo: Repo) { this.repo = repo; }\n  async place(id: number): Promise<Order> {\n    if (id > 0) { return this.load(id); }\n    const f = () => { return 1; };\n    items.forEach((i) => { console.log(i); });\n    return null;\n  }\n  private hidden(): void {}\n  static build<T>(a: T): T { return a; }\n  handler = async (e: Event) => { };\n  get count(): number { return 1; }\n}\nexport function topLevel(a: number) { return a; }\nexport const arrow = (a: number) => a;\nconst obj = { method() { return 1; } };\nexport default function main() {}\n",
        'c:OrderService m:OrderService.place -m:OrderService.hidden m:OrderService.build m:OrderService.handler m:OrderService.count f:topLevel f:arrow f:main',
        '',
    ),
    'e.java': (
        'package shop.orders;\nimport java.util.List;\npublic class OrderService implements Svc {\n    private final Repo repo = new Repo();\n    public OrderService(Repo r) { }\n    @Override\n    public Order place(int id) throws Exception {\n        if (id > 0) { return load(id); }\n        for (int i = 0; i < 3; i++) { run(i); }\n        return null;\n    }\n    private void hidden() { }\n    static <T> List<T> build(T a) { return null; }\n    interface Svc { Order place(int id) throws Exception; }\n}\nenum Kind { A, B; String label() { return ""; } }\n',
        'c:OrderService m:OrderService.place -m:OrderService.hidden m:OrderService.build c:Svc m:Svc.place c:Kind m:Kind.label',
        'shop.orders',
    ),
    'f.go': (
        'package orders\nimport "net/http"\ntype OrderService struct { repo Repo }\ntype Repo interface { Count() int }\nfunc NewOrderService() *OrderService { return &OrderService{} }\nfunc (s *OrderService) Place(id int) (Order, error) {\n\tif id > 0 { return s.load(id) }\n\tf := func() { }\n\treturn Order{}, nil\n}\nfunc helper() {}\n',
        'c:OrderService c:Repo f:NewOrderService m:OrderService.Place f:helper',
        'orders',
    ),
    'g.rs': (
        "use std::fmt;\npub struct OrderService { repo: Repo }\nimpl OrderService {\n    pub fn new() -> Self { Self { repo: Repo {} } }\n    fn hidden(&self) {}\n    pub fn place<'a>(&'a self, id: i32) -> Result<Order, Error> {\n        let c = 'x';\n        if id > 0 { return self.load(id); }\n        Ok(Order {})\n    }\n}\nimpl fmt::Display for OrderService {\n    fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result { Ok(()) }\n}\npub trait Repo2 { fn count(&self) -> i32; }\npub fn top_level() {}\nfn private_top() {}\nenum Kind { A, B }\n",
        'c:OrderService m:OrderService.new -m:OrderService.hidden m:OrderService.place m:OrderService.fmt c:Repo2 m:Repo2.count f:top_level -f:private_top c:Kind',
        '',
    ),
    'h.php': (
        '<?php\nnamespace App\\Orders;\nuse App\\Repo;\n# comment class Fake {}\nclass OrderService {\n    public function place(int $id): Order { if ($id > 0) { return $this->load($id); } return null; }\n    private function hidden() {}\n    public static function build() { $f = function() { return 1; }; }\n}\nfunction top_level() {}\ninterface Repo { public function count(): int; }\n',
        'c:OrderService m:OrderService.place -m:OrderService.hidden m:OrderService.build f:top_level c:Repo m:Repo.count',
        'App\\Orders',
    ),
    'i.rb': (
        'module Shop\n  class OrderService\n    def place(id)\n      items.each do |i|\n        puts i\n      end\n    end\n    def self.build\n    end\n    private\n    def hidden\n    end\n  end\nend\ndef top_level\nend\n',
        'c:Shop c:OrderService m:OrderService.place m:OrderService.build -m:OrderService.hidden f:top_level',
        '',
    ),
    'j.dart': (
        "import 'package:http/http.dart' as http;\nclass OrderService {\n  final Repo repo;\n  OrderService(this.repo);\n  Future<Order> place(int id) async {\n    if (id > 0) { return load(id); }\n    items.forEach((i) { print(i); });\n    return Order();\n  }\n  void _hidden() {}\n  static OrderService build() => OrderService(Repo());\n}\nvoid topLevel() {}\nmain() {\n  runApp();\n}\n",
        'c:OrderService m:OrderService.place -m:OrderService._hidden m:OrderService.build f:topLevel f:main',
        '',
    ),
    'k.scala': (
        'package shop.orders\nclass OrderService(repo: Repo) {\n  def place(id: Int): Order = {\n    if (id > 0) { return load(id) }\n    Order(id)\n  }\n  private def hidden(): Unit = {}\n  def short = 1\n}\nobject Registry { def get: Int = 1 }\ntrait Repo { def count: Int }\n',
        'c:OrderService m:OrderService.place -m:OrderService.hidden m:OrderService.short c:Registry m:Registry.get c:Repo m:Repo.count',
        'shop.orders',
    ),
    'l.cpp': (
        '#include "order.h"\n#include <vector>\nnamespace shop {\nclass OrderService : public Svc {\npublic:\n    OrderService();\n    Order place(int id);\n    static int build(int a) { return a; }\nprivate:\n    int count_;\n};\nstruct Point { int x; };\nclass Forward;\nOrder OrderService::place(int id) {\n    if (id > 0) { return load(id); }\n    std::vector<int> v(3);\n    return Order();\n}\nstatic int helper(int a) { return a; }\nint top_level(int a)\n{\n    return helper(a);\n}\nint declared_only(int a);\n}\n',
        'c:OrderService m:OrderService.place m:OrderService.build c:Point -f:helper f:top_level',
        'shop',
    ),
    'tricky.cs': (
        'public class A\n{\n    public void One()\n    {\n        char c = \'{\';\n        string s = @"C:\\dir\\" + "}" + $"{c}";\n        var t = """\n            class Fake { void Nope() { } }\n            """;\n        /* } class Fake2 { */\n    }\n    public void Two() { }\n}\n',
        'c:A m:A.One m:A.Two',
        '',
    ),
    'tricky.go': (
        "package a\n\nfunc One() string {\n\ts := `func Fake() {`\n\tr := '{'\n\t_ = r\n\treturn s\n}\n\nfunc Two() {}\n",
        'f:One f:Two',
        'a',
    ),
    'tricky.kt': (
        'class A(\n    private val x: Int,\n    val y: Int\n) : Base() {\n    fun one(): String {\n        val s = """class Fake { fun nope() {} }"""\n        return s\n    }\n    fun two() = 1\n}\nclass NoBody(val z: Int)\nfun after() { }\n',
        'c:A m:A.one m:A.two c:NoBody f:after',
        '',
    ),
    'tricky.ts': (
        'export class A {\n  one(): string {\n    const s = `class Fake { nope() {} } ${1 + 1}`;\n    // }\n    return s + "}";\n  }\n  two(): void {}\n}\n',
        'c:A m:A.one m:A.two',
        '',
    ),
}


VUE_SFC = (
    "<template>\n"
    "  <button @click=\"addTodo('{x}')\">{{ count }}</button>\n"
    "</template>\n"
    "<script setup lang=\"ts\">\n"
    "import { ref } from 'vue'\n"
    "const count = ref(0)\n"
    "function addTodo(title: string) { count.value++ }\n"
    "const removeTodo = (id: number) => { count.value-- }\n"
    "</script>\n"
    "<style scoped>\n"
    ".a { color: red }\n"
    "</style>\n"
)


class SourceScannerTest(unittest.TestCase):
    def test_definitions_per_language(self):
        for name, (content, expected, namespace) in SAMPLES.items():
            with self.subTest(name):
                ext = name[name.rindex("."):]
                self.assertEqual(describe(content, ext), expected)
                self.assertEqual(source_scanner.scan(content, ext).namespace, namespace)

    def test_unknown_language_returns_none(self):
        self.assertIsNone(source_scanner.scan("function f() end", ".lua"))

    def test_strip_keeps_line_positions(self):
        content = 'a = "x{y}"; // c {\nb = 1; /* {\n } */ c = 2;\n'
        code = source_scanner.strip_code(content, "java")
        self.assertEqual(len(code), len(content))
        self.assertEqual(code.count("\n"), content.count("\n"))
        self.assertNotIn("{", code)
        self.assertIn("c = 2;", code)

    def test_javascript_regex_and_nested_template_do_not_break_nesting(self):
        content = (
            "export class A {\n"
            "  one(s) {\n"
            "    const r = /[{}\\/\"]+/g;\n"
            "    const t = `a ${s.map((x) => `{${x}}`).join('}')} b`;\n"
            "    const q = `\"${s.replace(/\"/g, '{')}\"`;\n"
            "    return s.replace(/\\{/, '') + (1 / 2) + t;\n"
            "  }\n"
            "  two() {}\n"
            "}\n"
            "export function after() {}\n"
        )
        self.assertEqual(describe(content, ".ts"), "c:A m:A.one m:A.two f:after")

    # Vue・Svelte は <script> の中身だけを TypeScript として読む。<template> と <style> の波かっこで入れ子を数え違えない
    def test_vue_and_svelte_read_script_block(self):
        self.assertEqual(describe(VUE_SFC, ".vue"), "f:addTodo f:removeTodo")
        svelte = "<script>\n  export let name\n  function greet() { return name }\n</script>\n<h1 on:click={greet}>{name}</h1>\n"
        self.assertEqual(describe(svelte, ".svelte"), "f:greet")
        code = source_scanner.sfc_script(VUE_SFC)
        self.assertEqual(len(code), len(VUE_SFC))                       # 位置と行番号は元のまま
        self.assertEqual(code.count("\n"), VUE_SFC.count("\n"))
        self.assertNotIn("template", code)
        self.assertNotIn("color", code)
        self.assertEqual(VUE_SFC.index("function addTodo"), code.index("function addTodo"))

    # TypeScript / JavaScript の function・const で宣言した名前は、ほかの言語の予約語（go、select、match）でも関数として読む
    def test_typescript_declared_names_that_are_keywords_elsewhere(self):
        content = "function go() {\n  return 1\n}\nexport const select = () => 1\nif (x) {\n}\nwhile (y) {\n}\n"
        self.assertEqual(describe(content, ".ts"), "f:go f:select")

    # <template> だけのコンポーネントも画面を持つので、対応表に載せるものが無いファイルとして扱わない
    def test_template_only_component_has_code(self):
        self.assertFalse(source_scanner.has_no_code("<template><p>hi</p></template>\n", ".vue"))
        self.assertTrue(source_scanner.has_no_code("", ".vue"))

    def test_python_syntax_error_gives_no_definitions(self):
        self.assertEqual(source_scanner.scan("def broken(:\n", ".py").defs, [])


if __name__ == "__main__":
    unittest.main()


class NoBytecodeTest(unittest.TestCase):
    # 検査を実行しても、スクリプトの置き場所（プロジェクトの scripts/isdd/）に __pycache__ を作らない
    # （macOS に付属の python3 は、もとから別の場所に書くので、この版では何も確かめない。tools/test_pythons.sh のほかの版で確かめる）
    def test_checkers_do_not_write_pycache(self):
        import os
        import shutil
        import subprocess
        import tempfile
        tmp = tempfile.mkdtemp()
        try:
            names = ("trace_map_checker", "dependency_checker", "acceptance_checker", "implementation_completeness_checker")
            for name in names + ("source_scanner",):
                shutil.copy(str(SCRIPTS / (name + ".py")), tmp)
            env = {k: v for k, v in os.environ.items() if k not in ("PYTHONDONTWRITEBYTECODE", "PYTHONPYCACHEPREFIX")}
            for name in names:
                subprocess.run([sys.executable, os.path.join(tmp, name + ".py"), "--help"], cwd=tmp, env=env, capture_output=True)
                self.assertFalse(os.path.isdir(os.path.join(tmp, "__pycache__")), name + " が __pycache__ を作った")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

