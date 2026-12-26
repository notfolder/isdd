"""dependency_checker.py の単体テスト"""

import json
import unittest

from helpers import TempDirMixin, run_script, write


class DependencyCheckerTest(TempDirMixin, unittest.TestCase):
    def rules(self, rules):
        write(self.tmp, "scripts/isdd/dependencies.json", json.dumps({"rules": rules}, ensure_ascii=False))

    def run_checker(self, *src):
        return run_script("dependency_checker.py", ["scripts/isdd/dependencies.json", *(src or ("src",))], cwd=self.tmp)

    def test_empty_rules_pass(self):
        self.rules([])
        write(self.tmp, "src/app.py", "import requests\n")
        code, out = self.run_checker()
        self.assertEqual(code, 0, out)
        self.assertIn("規則なし", out)

    def test_missing_rules_file_passes(self):
        write(self.tmp, "src/app.py", "import os\n")
        code, out = self.run_checker()
        self.assertEqual(code, 0, out)

    def test_python_deny_external_module(self):
        self.rules([{"from": "src", "deny": ["requests"], "reason": "連携ライブラリを通す"}])
        write(self.tmp, "src/app.py", "import os\nimport requests\nfrom requests.adapters import HTTPAdapter\n")
        code, out = self.run_checker()
        self.assertEqual(code, 1, out)
        self.assertIn("src/app.py:2", out)
        self.assertIn("src/app.py:3", out)
        self.assertIn("連携ライブラリを通す", out)

    # Vue・Svelte は <script> の import を読む。<template> の中の文字は import として数えない
    def test_vue_and_svelte_script_imports(self):
        self.rules([{"from": "src/components", "deny": ["src/stores"], "reason": "画面はストアを直接使わない"}])
        write(self.tmp, "src/stores/todo.ts", "export function useTodo() { return 1 }\n")
        write(self.tmp, "src/components/Ok.vue", "<template><p>import x from '../stores/todo'</p></template>\n"
              "<script setup lang=\"ts\">\nimport Item from './Item.vue'\n</script>\n")
        write(self.tmp, "src/components/Item.vue", "<template><li /></template>\n")
        code, out = self.run_checker()
        self.assertEqual(code, 0, out)
        write(self.tmp, "src/components/Bad.svelte", "<script>\n  import { useTodo } from '../stores/todo'\n</script>\n<p>{useTodo()}</p>\n")
        code, out = self.run_checker()
        self.assertEqual(code, 1, out)
        self.assertIn("src/components/Bad.svelte:2", out)
        self.assertNotIn("Ok.vue", out)
        self.rules([{"from": "src/stores", "deny": ["src/components"], "reason": "ストアは画面を知らない"}])
        write(self.tmp, "src/stores/todo.ts", "import Item from '../components/Item.vue'\n")
        code, out = self.run_checker()
        self.assertEqual(code, 1, out)
        self.assertIn("src/components/Item.vue", out)

    def test_source_file_as_scope_checks_only_that_file(self):
        self.rules([{"from": "src", "deny": ["requests"], "reason": "連携ライブラリを通す"}])
        write(self.tmp, "src/app.py", "import os\n")
        write(self.tmp, "src/other.py", "import requests\n")
        code, out = self.run_checker("src/app.py")
        self.assertEqual(code, 0, out)
        code, out = self.run_checker("src")
        self.assertEqual(code, 1, out)

    def test_python_deny_project_dir_resolves_relative_and_absolute_imports(self):
        self.rules([{"from": "external/crm/src", "deny": ["src"], "reason": "ラッパーに業務ロジックを入れない"}])
        write(self.tmp, "src/__init__.py", "")
        write(self.tmp, "src/service.py", "def run():\n    pass\n")
        write(self.tmp, "external/crm/src/client.py", "from src.service import run\n")
        write(self.tmp, "external/crm/src/other.py", "from .client import Client\n")
        code, out = self.run_checker("src", "external/crm/src")
        self.assertEqual(code, 1, out)
        self.assertIn("external/crm/src/client.py:1 → src/service.py", out)
        self.assertNotIn("other.py", out)

    def test_python_allow_limits_project_imports_only(self):
        self.rules([{"from": "src/ui", "allow": ["src/service"]}])
        write(self.tmp, "src/__init__.py", "")
        write(self.tmp, "src/ui/__init__.py", "")
        write(self.tmp, "src/service/__init__.py", "")
        write(self.tmp, "src/db/__init__.py", "")
        write(self.tmp, "src/ui/view.py", "import json\nfrom src.service import x\nfrom src.ui import helper\nfrom src.db import conn\n")
        code, out = self.run_checker()
        self.assertEqual(code, 1, out)
        self.assertIn("src/ui/view.py:4 → src/db", out)
        self.assertNotIn("view.py:2", out)
        self.assertNotIn("view.py:3", out)

    def test_empty_allow_forbids_every_other_project_directory(self):
        write(self.tmp, "src/__init__.py", "")
        write(self.tmp, "src/service.py", "X = 1\n")
        write(self.tmp, "external/crm/src/client.py", "import json\nfrom .helper import h\nfrom src.service import X\n")
        write(self.tmp, "external/crm/src/helper.py", "h = 1\n")
        self.rules([{"from": "external/crm/src", "allow": []}])
        code, out = self.run_checker("src", "external/crm/src")
        self.assertEqual(code, 1, out)
        self.assertIn("client.py:3 → src/service.py は external/crm/src から依存してよい先（external/crm/src）にありません", out)
        self.assertNotIn("client.py:1", out)
        self.assertNotIn("client.py:2", out)
        # キーが無い規則は、deny だけを確かめる
        self.rules([{"from": "external/crm/src", "deny": ["requests"]}])
        code, out = self.run_checker("src", "external/crm/src")
        self.assertEqual(code, 0, out)

    def test_typescript_relative_import_is_resolved(self):
        self.rules([{"from": "src/ui", "deny": ["src/db"]}])
        write(self.tmp, "src/db/index.ts", "export const q = 1;\n")
        write(self.tmp, "src/ui/view.ts", "import axios from 'axios';\nimport { q } from '../db';\n")
        code, out = self.run_checker()
        self.assertEqual(code, 1, out)
        self.assertIn("src/ui/view.ts:2 → src/db/index.ts", out)

    def test_go_module_import_is_resolved(self):
        self.rules([{"from": "internal/ui", "deny": ["internal/db"]}])
        write(self.tmp, "go.mod", "module example.com/app\n\ngo 1.22\n")
        write(self.tmp, "internal/db/db.go", "package db\n")
        write(self.tmp, "internal/ui/ui.go", 'package ui\n\nimport (\n\t"fmt"\n\t"example.com/app/internal/db"\n)\n')
        code, out = self.run_checker("internal")
        self.assertEqual(code, 1, out)
        self.assertIn("internal/ui/ui.go:5 → internal/db", out)

    def sources(self, *src):
        return run_script("dependency_checker.py", ["scripts/isdd/dependencies.json"] + list(src), cwd=self.tmp)

    # 読めない言語は違反にせず、規則の対象にあることを警告する
    def test_unknown_language_is_warned_not_failed(self):
        self.rules([{"from": "src", "deny": ["anything"]}])
        write(self.tmp, "src/main.lua", "local x = require('anything')\n")
        code, out = self.run_checker()
        self.assertEqual(code, 0, out)
        self.assertIn("読めない言語のファイル 1 件", out)
        self.assertIn("依存を読めない言語のファイルが 1 件あります", out)
        self.assertIn("src/main.lua", out)

    # C#: using と「名前空間.型名」を、ファイルが宣言している名前空間の索引で引く
    def test_csharp_namespace_is_resolved_to_project_files(self):
        self.rules([{"from": "src/Ui", "allow": ["src/Service"], "reason": "画面層は業務層だけ"}])
        write(self.tmp, "src/Infra/OrderRepository.cs", "namespace App.Infra\n{\n    public class OrderRepository { public void Save() { } }\n}\n")
        write(self.tmp, "src/Service/OrderService.cs", "using App.Infra;\nnamespace App.Service\n{\n    public class OrderService { }\n}\n")
        write(self.tmp, "src/Ui/OrderPage.cs", "using System;\nusing App.Service;\nnamespace App.Ui\n{\n    public class OrderPage { }\n}\n")
        code, out = self.run_checker()
        self.assertEqual(code, 0, out)
        write(self.tmp, "src/Ui/OrderPage.cs", "using App.Infra;\nnamespace App.Ui\n{\n    public class OrderPage { }\n}\n")
        code, out = self.run_checker()
        self.assertEqual(code, 1, out)
        self.assertIn("src/Ui/OrderPage.cs:1 → src/Infra/OrderRepository.cs", out)
        write(self.tmp, "src/Ui/OrderPage.cs", "namespace App.Ui\n{\n    // App.Infra.OrderRepository はコメント\n    public class OrderPage\n    {\n"
                                          "        void Go() { new App.Infra.OrderRepository().Save(); }\n    }\n}\n")
        code, out = self.run_checker()
        self.assertEqual(code, 1, out)
        self.assertIn("src/Ui/OrderPage.cs:6 → src/Infra/OrderRepository.cs", out)

    # 外部の禁止先は、名前空間（using）でも型名（コードの中の出現）でも書ける。暗黙の using で using が無くても拾う
    def test_csharp_external_deny_by_namespace_and_type_name(self):
        self.rules([{"from": "src", "deny": ["System.Net.Http", "HttpClient"]}])
        write(self.tmp, "src/Sync.cs", "using System.Net.Http.Headers;\nnamespace App\n{\n    public class Sync { }\n}\n")
        code, out = self.run_checker()
        self.assertEqual(code, 1, out)
        self.assertIn("src/Sync.cs:1 → System.Net.Http.Headers", out)
        write(self.tmp, "src/Sync.cs", "namespace App\n{\n    public class Sync\n    {\n        // HttpClient はコメント\n"
                                       "        string s = \"HttpClient\";\n        void Go() { var c = new HttpClient(); }\n    }\n}\n")
        code, out = self.run_checker()
        self.assertEqual(code, 1, out)
        self.assertIn("src/Sync.cs:7 → HttpClient", out)
        self.assertEqual(out.count("依存してはいけない先です"), 1, out)
        write(self.tmp, "src/Sync.cs", "namespace App\n{\n    public class Sync { void Go() { var c = new MyHttpClientFactory(); } }\n}\n")
        code, out = self.run_checker()
        self.assertEqual(code, 0, out)

    # 禁止先がプロジェクト内のパスのとき、その語がコードに出てきても違反にしない
    def test_project_path_in_deny_is_not_matched_as_a_name(self):
        self.rules([{"from": "external/crm/src", "deny": ["src"]}])
        write(self.tmp, "src/App.cs", "namespace App { public class Main { } }\n")
        write(self.tmp, "external/crm/src/Client.cs", "namespace Crm { public class Client { string src = \"\"; } }\n")
        code, out = self.sources("src", "external/crm/src")
        self.assertEqual(code, 0, out)

    # 同じ名前空間を、規則で扱いの違うディレクトリが使っていると判定できない。警告にして違反にしない
    def test_namespace_shared_by_layers_is_ambiguous_warning(self):
        self.rules([{"from": "src/Ui", "deny": ["src/Infra"]}])
        write(self.tmp, "src/Infra/Repo.cs", "namespace App\n{\n    public class Repo { }\n}\n")
        write(self.tmp, "src/Service/Svc.cs", "namespace App\n{\n    public class Svc { }\n}\n")
        write(self.tmp, "src/Ui/Page.cs", "using App;\nnamespace App.Ui\n{\n    public class Page { }\n}\n")
        code, out = self.run_checker()
        self.assertEqual(code, 0, out)
        self.assertIn("判定できない依存 1 件", out)
        self.assertIn("層ごとに分けてください", out)

    # Swift・Ruby: 型を使わずに、ほかの層のグローバル関数だけを呼ぶ依存を、関数の名前の出現で引く
    def test_global_function_call_is_resolved_to_project_files(self):
        self.rules([{"from": "Sources/App/Infra", "deny": ["Sources/App/Service"]}])
        write(self.tmp, "Sources/App/Service/Sync.swift", "func makeSync() -> Int { 1 }\nprivate func hiddenSync() -> Int { 2 }\nfinal class Runner { func loadAll() { } }\nfunc loadAll() { }\n")
        write(self.tmp, "Sources/App/Infra/Client.swift", "struct Client {\n    let i = makeSync()\n}\n")
        code, out = self.sources("Sources")
        self.assertEqual(code, 1, out)
        self.assertIn("Client.swift:2 → Sources/App/Service/Sync.swift", out)
        # メソッドの呼び出し、同じ名前のメソッドがある関数、非公開の関数、文字列とコメント、呼び出しでない出現は引かない
        write(self.tmp, "Sources/App/Infra/Client.swift",
              "struct Client {\n    let makeSync = 1  // makeSync()\n    func go(x: Other) { x.makeSync(); loadAll(); _ = \"makeSync()\"; hiddenSync() }\n}\n")
        code, out = self.sources("Sources")
        self.assertEqual(code, 0, out)
        self.rules([{"from": "lib/infra", "deny": ["lib/service"]}])
        write(self.tmp, "lib/service/sync.rb", "def make_sync\n  1\nend\n")
        write(self.tmp, "lib/infra/client.rb", "class Client\n  def go\n    make_sync\n  end\nend\n")
        code, out = self.sources("lib")
        self.assertEqual(code, 1, out)
        self.assertIn("lib/infra/client.rb:3 → lib/service/sync.rb", out)
        write(self.tmp, "lib/infra/client.rb", "class Client\n  def go(other)\n    make_sync = 2 # make_sync\n    other.make_sync\n    :make_sync\n    { make_sync: 1 }\n  end\nend\n")
        code, out = self.sources("lib")
        self.assertEqual(code, 0, out)

    # 手で書いた違反で見つかった見逃しの回帰（Java・Kotlin・Go・Rust・PHP・Dart）
    def test_import_forms_found_by_hand_written_violations(self):
        def check(label, rules, files, srcs, expect=1):
            import shutil
            for d in ("src", "lib", "internal"):
                shutil.rmtree(self.tmp / d, ignore_errors=True)
            self.rules(rules)
            for name, body in files.items():
                write(self.tmp, name, body)
            code, out = self.sources(*srcs)
            self.assertEqual(code, expect, label + "\n" + out)
        # Java: ソースの根が src/main/java でも、パッケージの宣言から引く。同じパッケージを別のフォルダが宣言していても引く
        J = "src/main/java/app"
        jr = [{"from": J + "/infra", "deny": [J + "/service"]}]
        jsvc = {J + "/service/SyncService.java": "package app.service;\npublic class SyncService { public static void run() {} }\n"}
        for label, body in (("import", "package app.infra;\nimport app.service.SyncService;\npublic class Client { SyncService s; }\n"),
                            ("wildcard", "package app.infra;\nimport app.service.*;\npublic class Client { }\n"),
                            ("static", "package app.infra;\nimport static app.service.SyncService.run;\npublic class Client { }\n"),
                            ("qualified", "package app.infra;\npublic class Client { app.service.SyncService s; }\n"),
                            ("same package", "package app.service;\npublic class Client { SyncService s; }\n")):
            check("Java " + label, jr, dict(jsvc, **{J + "/infra/Client.java": body}), ["src"])
        # Kotlin・PHP: 同じパッケージ（名前空間）の関数だけを呼ぶ
        K = "src/main/kotlin/app"
        check("Kotlin same package function", [{"from": K + "/infra", "deny": [K + "/service"]}],
              {K + "/service/Sync.kt": "package app.service\nfun makeSync(): Int = 1\n", K + "/infra/Client.kt": "package app.service\nclass Client { val i = makeSync() }\n"}, ["src"])
        pr = [{"from": "src/Infra", "deny": ["src/Service"]}]
        psvc = {"src/Service/SyncService.php": "<?php\nnamespace App\\Service;\nclass SyncService { }\n"}
        check("PHP leading backslash", pr, dict(psvc, **{"src/Infra/Client.php": "<?php\nnamespace App\\Infra;\nclass Client { function go() { return new \\App\\Service\\SyncService(); } }\n"}), ["src"])
        check("PHP require_once", pr, dict(psvc, **{"src/Infra/Client.php": "<?php\nnamespace App\\Infra;\nrequire_once __DIR__ . '/../Service/SyncService.php';\nclass Client { }\n"}), ["src"])
        # Go: ドット import
        check("Go dot import", [{"from": "internal/infra", "deny": ["internal/service"]}],
              {"go.mod": "module example.com/app\n", "internal/service/sync.go": "package service\n\nfunc Run() {}\n",
               "internal/infra/client.go": 'package infra\n\nimport . "example.com/app/internal/service"\n\nfunc Go() { Run() }\n'}, ["internal"])
        # Rust: 波かっこ、別名、super を重ねる、use を書かない完全修飾
        rr = [{"from": "src/infra", "deny": ["src/service"]}]
        rsvc = {"Cargo.toml": "[package]\nname = \"app\"\n", "src/main.rs": "mod service;\nmod infra;\n", "src/service/mod.rs": "pub struct SyncService;\npub fn run() {}\n", "src/infra/mod.rs": "pub mod client;\n"}
        for label, body in (("braces", "use crate::{service::SyncService, infra};\n"), ("alias", "use crate::service as svc;\n"),
                            ("super super", "use super::super::service::run;\n"), ("qualified", "pub fn go() { crate::service::run(); }\n")):
            check("Rust " + label, rr, dict(rsvc, **{"src/infra/client.rs": body}), ["src"])
        check("Rust own layer", rr, dict(rsvc, **{"src/infra/client.rs": "use crate::{infra, std_like};\n// crate::service::run\n"}), ["src"], expect=0)
        # Dart: 自分のパッケージを package: で指す import
        check("Dart package import", [{"from": "lib/infra", "deny": ["lib/service"]}],
              {"pubspec.yaml": "name: app\n", "lib/service/sync.dart": "class SyncService {}\n", "lib/infra/client.dart": "import 'package:app/service/sync.dart';\n"}, ["lib"])

    # 手で書いた違反で見つかった見逃しと誤検出の回帰（TypeScript・Python）
    def test_typescript_and_python_import_forms(self):
        import shutil

        def check(label, rules, files, expect):
            for d in ("src",):
                shutil.rmtree(self.tmp / d, ignore_errors=True)
            self.rules(rules)
            for name, body in files.items():
                write(self.tmp, name, body)
            code, out = self.sources("src")
            self.assertEqual(code, expect, label + "\n" + out)
            return out
        tr = [{"from": "src/infra", "deny": ["src/service"]}]
        tbase = {"src/service/sync.ts": "export class SyncService {}\n",
                 "tsconfig.json": '{\n  // 別名\n  "compilerOptions": { "baseUrl": ".", "paths": { "@/*": ["src/*"], "@service/*": ["src/service/*"], } }\n}\n'}
        for label, body, expect in (
                ("ESM の .js", "import { SyncService } from '../service/sync.js'\n", 1),
                ("paths @/", "import { SyncService } from '@/service/sync'\n", 1),
                ("paths @service/", "import { SyncService } from '@service/sync'\n", 1),
                ("コメントと文字列", "// import { S } from '../service/sync'\nexport const s = \"import x from '../service/sync'\"\n/* require('../service/sync') */\n", 0),
                ("外部のパッケージ", "import React from 'react'\nimport x from '@scope/pkg'\n", 0)):
            check("TS " + label, tr, dict(tbase, **{"src/infra/client.ts": body}), expect)
        (self.tmp / "tsconfig.json").unlink()
        # tsconfig が無ければ、外部のパッケージと同じ名前の自分のファイルがあっても、外部として扱う
        check("TS 外部と同じ名前のファイル", [{"from": "src/infra", "deny": ["src/react.ts"]}],
              {"src/react.ts": "export const x = 1\n", "src/infra/client.ts": "import React from 'react'\n"}, 0)
        pr = [{"from": "src/app/infra", "deny": ["src/app/service"]}]
        pbase = {"src/app/__init__.py": "", "src/app/service/__init__.py": "", "src/app/service/sync.py": "class SyncService:\n    pass\n", "src/app/infra/__init__.py": ""}
        for label, body, expect in (
                ("from .. import パッケージ", "from .. import service\n", 1),
                ("importlib", "import importlib\nm = importlib.import_module('app.service.sync')\n", 1),
                ("__import__", "m = __import__('app.service.sync')\n", 1),
                ("外部の import_module", "import importlib\nm = importlib.import_module('json')\nn = importlib.import_module(name)\n", 0)):
            check("Python " + label, pr, dict(pbase, **{"src/app/infra/client.py": body}), expect)

    # 依存してはいけない先のファイルを再公開しているまとめのファイルを import したら、違反にせず警告を出す
    def test_reexporting_file_is_ambiguous_warning(self):
        import shutil

        def check(label, rules, files, warnings):
            for d in ("src", "lib"):
                shutil.rmtree(self.tmp / d, ignore_errors=True)
            self.rules(rules)
            for name, body in files.items():
                write(self.tmp, name, body)
            code, out = self.sources("src" if any(n.startswith("src/") for n in files) else "lib")
            self.assertEqual(code, 0, label + "\n" + out)
            self.assertEqual(out.count("再公開しています"), warnings, label + "\n" + out)
        tr = [{"from": "src/infra", "deny": ["src/service"]}]
        check("TS 2 段", tr, {"src/service/sync.ts": "export class S {}\n", "src/a.ts": "export * from './b'\n", "src/b.ts": "export { S } from './service/sync'\n",
                              "src/infra/client.ts": "import { S } from '../a'\n"}, 1)
        check("TS 関係ないまとめ", tr, {"src/util.ts": "export const x = 1\n", "src/a.ts": "export * from './util'\n", "src/infra/client.ts": "import { x } from '../a'\n"}, 0)
        check("TS allow", [{"from": "src/infra", "allow": ["src/shared"]}],
              {"src/service/sync.ts": "export class S {}\n", "src/shared/index.ts": "export * from '../service/sync'\n", "src/infra/client.ts": "import { S } from '../shared'\n"}, 1)
        check("Python __init__", [{"from": "src/app/infra", "deny": ["src/app/service"]}],
              {"src/app/__init__.py": "from .service.sync import SyncService\n", "src/app/service/__init__.py": "", "src/app/service/sync.py": "class SyncService:\n    pass\n",
               "src/app/infra/__init__.py": "", "src/app/infra/client.py": "from app import SyncService\n"}, 1)
        check("Dart export", [{"from": "lib/infra", "deny": ["lib/service"]}],
              {"pubspec.yaml": "name: app\n", "lib/service/sync.dart": "class SyncService {}\n", "lib/all.dart": "export 'service/sync.dart';\n", "lib/infra/client.dart": "import '../all.dart';\n"}, 1)

    # 実物のコードで見つかった誤りの回帰: 型の内側の型の名前、C のヘッダの宣言。Scala の重ねた package、C の extern
    def test_nested_type_names_and_c_declarations(self):
        import shutil

        def check(label, rules, files, expect, srcs=("src",)):
            for d in ("src", "include"):
                shutil.rmtree(self.tmp / d, ignore_errors=True)
            self.rules(rules)
            for name, body in files.items():
                write(self.tmp, name, body)
            code, out = self.sources(*srcs)
            self.assertEqual(code, expect, label + "\n" + out)
        S = "src/main/scala/app"
        sr = [{"from": S + "/infra", "deny": [S + "/service"]}]
        # 型の内側に定義された None は、名前だけでは届かない（標準の None の使用を、依存と読まない）
        check("Scala nested None", sr, {S + "/service/Model.scala": "package app\n\nobject Compress {\n  case object None\n}\n",
                                        S + "/infra/Client.scala": "package app\n\nclass Client { val c: Option[Int] = None }\n"}, 0)
        # package を重ねて書く形（app の中の infra）から、相対の名前で使う
        check("Scala chained package", sr, {S + "/service/Sync.scala": "package app.service\n\nclass SyncService\n",
                                            S + "/infra/Client.scala": "package app\npackage infra\n\nclass Client { val s = new service.SyncService }\n"}, 1)
        cr = [{"from": "src/infra", "deny": ["src/service"]}]
        csvc = {"src/service/sync.c": "int make_sync(void) { return 1; }\nstatic int hidden_sync(void) { return 2; }\n"}
        check("C extern", cr, dict(csvc, **{"src/infra/client.c": "extern int make_sync(void);\nint go(void) { return make_sync(); }\n"}), 1)
        # 宣言だけ（呼んでいない）と、static の関数と同じ名前の呼び出しは引かない
        check("C declaration only", cr, dict(csvc, **{"src/infra/client.h": "int make_sync(void);\nint *make_sync (int);\n"}), 0)
        check("C static name", cr, dict(csvc, **{"src/infra/client.c": "int go(void) { return hidden_sync(); }\n"}), 0)

    # C#: using を書かずに届く型（同じ名前空間、外側の名前空間、別のファイルの global using、*.csproj の Using）を、型名の出現で引く
    def test_csharp_types_reachable_without_using(self):
        self.rules([{"from": "ext", "deny": ["src"]}])
        store = "namespace App\n{\n    public class ItemStore { }\n}\n"
        leak = "namespace %s\n{\n    // ItemStore はコメント\n    public class Client { ItemStore s; }\n}\n"
        for label, files in (
                ("同じ名前空間", {"ext/Client.cs": leak % "App"}),
                ("外側の名前空間", {"ext/Client.cs": leak % "App.Ext"}),
                ("別のファイルの global using", {"ext/Client.cs": leak % "Ext", "src/GlobalUsings.cs": "global using App;\n"}),
                ("プロジェクトの設定の Using", {"ext/Client.cs": leak % "Ext", "App.csproj": '<Project><ItemGroup><Using Include="App" /></ItemGroup></Project>\n'})):
            for name in ("src/GlobalUsings.cs", "App.csproj"):
                if (self.tmp / name).exists():
                    (self.tmp / name).unlink()
            write(self.tmp, "src/ItemStore.cs", store)
            for name, body in files.items():
                write(self.tmp, name, body)
            code, out = self.sources("src", "ext")
            self.assertEqual(code, 1, label + "\n" + out)
            self.assertIn("ext/Client.cs:4 → src/ItemStore.cs", out, label)
        # 届かない名前空間の同じ名前（using が無い）と、同じ層の中の型は違反にしない
        for name in ("src/GlobalUsings.cs", "App.csproj"):
            if (self.tmp / name).exists():
                (self.tmp / name).unlink()
        write(self.tmp, "ext/Client.cs", leak % "Ext")
        code, out = self.sources("src", "ext")
        self.assertEqual(code, 0, out)

    # Swift: 同じモジュールの中は import が無いので、定義された型の名前の出現で引く
    def test_swift_type_name_is_resolved_to_project_files(self):
        self.rules([{"from": "Sources/App/Service", "deny": ["Sources/App/Infra", "URLSession"]}])
        write(self.tmp, "Sources/App/Infra/StockClient.swift", "import Foundation\nstruct StockClient {\n    func fetch() { _ = URLSession.shared }\n}\n")
        write(self.tmp, "Sources/App/Service/SyncService.swift", "import Foundation\nfinal class SyncService {\n    func run() { }\n}\n")
        code, out = self.sources("Sources")
        self.assertEqual(code, 0, out)
        write(self.tmp, "Sources/App/Service/SyncService.swift", "final class SyncService {\n    let client = StockClient()\n    func run() { _ = URLSession.shared }\n}\n")
        code, out = self.sources("Sources")
        self.assertEqual(code, 1, out)
        self.assertIn("SyncService.swift:2 → Sources/App/Infra/StockClient.swift", out)
        self.assertIn("SyncService.swift:3 → URLSession", out)
        # typealias も型の名前として引く
        write(self.tmp, "Sources/App/Infra/StockClient.swift", "struct StockClient { }\ntypealias StockID = Int\n")
        write(self.tmp, "Sources/App/Service/SyncService.swift", "final class SyncService {\n    let id: StockID = 1\n}\n")
        code, out = self.sources("Sources")
        self.assertEqual(code, 1, out)
        self.assertIn("SyncService.swift:2 → Sources/App/Infra/StockClient.swift", out)

    # Ruby: 自動読み込みで require が無くても、定数の名前の出現で引く
    def test_ruby_constant_is_resolved_without_require(self):
        self.rules([{"from": "app/services", "deny": ["app/clients", "Faraday", "net/http"]}])
        write(self.tmp, "app/clients/stock_client.rb", "class StockClient\n  def fetch\n    Faraday.get('x')\n  end\nend\n")
        write(self.tmp, "app/services/sync_service.rb", "class SyncService\n  def run\n    # StockClient と Faraday はコメント\n  end\nend\n")
        code, out = self.sources("app")
        self.assertEqual(code, 0, out)
        write(self.tmp, "app/services/sync_service.rb", "require 'net/http'\nclass SyncService\n  def run\n    StockClient.new.fetch\n    Faraday.get('y')\n  end\nend\n")
        code, out = self.sources("app")
        self.assertEqual(code, 1, out)
        self.assertIn("sync_service.rb:1 → net/http", out)
        self.assertIn("sync_service.rb:4 → app/clients/stock_client.rb", out)
        self.assertIn("sync_service.rb:5 → Faraday", out)

    def test_kotlin_and_php_packages_are_resolved(self):
        self.rules([{"from": "src/ui", "deny": ["src/infra", "okhttp3", "GuzzleHttp"]}])
        write(self.tmp, "src/infra/Repo.kt", "package app.infra\n\nclass Repo\n")
        write(self.tmp, "src/ui/Page.kt", "package app.ui\n\nimport app.infra.Repo\nimport okhttp3.OkHttpClient\n\nclass Page\n")
        write(self.tmp, "src/infra/Repo.php", "<?php\nnamespace App\\Infra;\n\nclass Repo { }\n")
        write(self.tmp, "src/ui/Page.php", "<?php\nnamespace App\\Ui;\n\nuse App\\Infra\\Repo;\nuse GuzzleHttp\\Client;\n\nclass Page { }\n")
        code, out = self.run_checker()
        self.assertEqual(code, 1, out)
        for expected in ("src/ui/Page.kt:3 → src/infra/Repo.kt", "src/ui/Page.kt:4 → okhttp3.OkHttpClient",
                         "src/ui/Page.php:4 → src/infra/Repo.php", "src/ui/Page.php:5 → GuzzleHttp"):
            self.assertIn(expected, out)

    def test_rust_dart_and_c_imports_are_resolved_to_files(self):
        self.rules([{"from": "src/ui", "deny": ["src/infra", "reqwest"]}, {"from": "lib/ui", "deny": ["lib/infra", "package:http"]},
                    {"from": "c/ui", "deny": ["c/infra", "curl/curl.h"]}])
        write(self.tmp, "Cargo.toml", "[package]\nname = \"app\"\n")
        write(self.tmp, "src/infra/repo.rs", "pub struct Repo;\n")
        write(self.tmp, "src/ui/page.rs", "use crate::infra::repo::Repo;\nuse reqwest::Client;\npub fn show() {}\n")
        write(self.tmp, "lib/infra/repo.dart", "class Repo {}\n")
        write(self.tmp, "lib/ui/page.dart", "import '../infra/repo.dart';\nimport 'package:http/http.dart';\nclass Page {}\n")
        write(self.tmp, "c/infra/repo.h", "int repo_save(void);\n")
        write(self.tmp, "c/ui/page.c", "#include \"../infra/repo.h\"\n#include <curl/curl.h>\nint show(void) { return 0; }\n")
        code, out = self.sources("src", "lib", "c")
        self.assertEqual(code, 1, out)
        for expected in ("src/ui/page.rs:1 → src/infra/repo.rs", "src/ui/page.rs:2 → reqwest::Client",
                         "lib/ui/page.dart:1 → lib/infra/repo.dart", "lib/ui/page.dart:2 → package:http/http.dart",
                         "c/ui/page.c:1 → c/infra/repo.h", "c/ui/page.c:2 → curl/curl.h"):
            self.assertIn(expected, out)


    # テストファイルは、どの言語でも依存の規則の対象から外す（テストはモックや HTTP ライブラリを使うため）
    def test_test_files_of_every_language_are_out_of_scope(self):
        self.rules([{"from": "src", "deny": ["HttpClient", "Faraday", "okhttp3", "reqwest"]}])
        write(self.tmp, "src/SyncTests.cs", "namespace App { public class SyncTests { void T() { var c = new HttpClient(); } } }\n")
        write(self.tmp, "src/sync_spec.rb", "describe 'sync' do\n  Faraday.get('x')\nend\n")
        write(self.tmp, "src/SyncTest.kt", "import okhttp3.OkHttpClient\nclass SyncTest\n")
        write(self.tmp, "src/sync_test.rs", "use reqwest::Client;\n")
        code, out = self.run_checker()
        self.assertEqual(code, 0, out)
        write(self.tmp, "src/Sync.cs", "namespace App { public class Sync { void T() { var c = new HttpClient(); } } }\n")
        code, out = self.run_checker()
        self.assertEqual(code, 1, out)

    # ビルドの出力と取り込んだライブラリは読まない。bin・obj・target・vendor は、同じ階層に印のファイルがあるときだけ外す
    def test_build_output_and_vendored_dirs_are_skipped_only_with_marker(self):
        self.rules([{"from": "src", "deny": ["HttpClient", "reqwest"]}])
        bad = "namespace App { public class Gen { void T() { var c = new HttpClient(); } } }\n"
        write(self.tmp, "src/App/App.csproj", "<Project />\n")
        write(self.tmp, "src/App/obj/Debug/Gen.cs", bad)
        write(self.tmp, "src/App/bin/Debug/Gen.cs", bad)
        write(self.tmp, "src/rs/Cargo.toml", "[package]\n")
        write(self.tmp, "src/rs/target/debug/gen.rs", "use reqwest::Client;\n")
        write(self.tmp, "src/node_modules/x/index.cs", bad)
        code, out = self.run_checker()
        self.assertEqual(code, 0, out)
        write(self.tmp, "src/tools/bin/Own.cs", bad)       # 印のファイルが無い bin は、自分のコードとして読む
        code, out = self.run_checker()
        self.assertEqual(code, 1, out)
        self.assertIn("src/tools/bin/Own.cs", out)


if __name__ == "__main__":
    unittest.main()
