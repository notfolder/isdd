"""ops_collect.py のテスト。

規則の出どころ: `.history/2026-12-13-変更要件-点検の手順ほか4件.md` の要件 4-9・4-10 と、
「依頼に無く自分で決めた項目」の 67（接続先の登録）・68（ssh で送るもの）・69（取った記録の扱い）・70（自前の履歴）。
ssh は、PATH の先頭に置いた代役のコマンドに置き換える。代役は、渡された引数と標準入力の文をファイルに記録し、
用意した出力を返す（mode=canned）、流れてきた文を手元の sh で実行する（mode=exec）、応答しない（mode=hang）のどれかで動く。
"""

import json
import os
import re
import stat
import subprocess
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional, Tuple

from helpers import TempDirMixin, run_script

SCRIPT = "ops_collect.py"

FAKE_SSH = """\
#!/bin/sh
printf '%s\\n' "$@" > "$FAKE_SSH_DIR/args"
cat > "$FAKE_SSH_DIR/stdin"
case "$FAKE_SSH_MODE" in
  exec) PATH="$FAKE_SSH_PATH"; export PATH; exec /bin/sh "$FAKE_SSH_DIR/stdin" ;;
  hang) exec sleep 30 ;;
  *) cat "$FAKE_SSH_DIR/out"; cat "$FAKE_SSH_DIR/err" >&2; exit "$(cat "$FAKE_SSH_DIR/code")" ;;
esac
"""

TARGETS = {
    "hosts": {
        "web1": {"env": "本番", "ssh": "ops@web1.example.com", "port": 2222,
                 "log_files": ["/var/log/app/app.log"], "containers": ["web"],
                 "reach": ["db.internal:5432"], "cert_files": ["/etc/ssl/certs/app.pem"]},
        "stg1": {"env": "検証", "ssh": "stg1"},
    },
    "databases": {"main": {"env": "本番", "url_env": "OPS_DB_MAIN"}},
}

DF_OUT = """\

### ディスクの容量（df -P -k）
Filesystem     1024-blocks      Used Available Capacity Mounted on
/dev/sda1         41152736  33744244   7392108      83% /
tmpfs               817304         0    817304       0% /dev/shm
/dev/sdb1        103081248  51540624  51540624      50% /var/lib/data

### inode（df -P -i）
Filesystem      Inodes  IUsed   IFree IUse% Mounted on
/dev/sda1      2621440 190000 2431440    8% /
"""


class OpsCollectCase(TempDirMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.root = self.tmp / "project"
        self.fake = self.tmp / "fake"
        self.out = self.tmp / "evidence"
        bin_dir = self.tmp / "bin"
        for folder in (self.root / "scripts" / "isdd", self.fake, bin_dir):
            folder.mkdir(parents=True)
        ssh = bin_dir / "ssh"
        ssh.write_text(FAKE_SSH, encoding="utf-8")
        ssh.chmod(ssh.stat().st_mode | stat.S_IXUSR)
        self.env = {"PATH": "%s%s%s" % (bin_dir, os.pathsep, os.environ["PATH"]),
                    "FAKE_SSH_DIR": str(self.fake), "FAKE_SSH_MODE": "canned"}
        self.set_targets(TARGETS)
        self.canned("")

    def set_targets(self, data) -> None:
        text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
        (self.root / "scripts" / "isdd" / "ops_targets.json").write_text(text, encoding="utf-8")

    def canned(self, out: str, code: int = 0, err: str = "") -> None:
        (self.fake / "out").write_text(out, encoding="utf-8")
        (self.fake / "err").write_text(err, encoding="utf-8")
        (self.fake / "code").write_text(str(code), encoding="utf-8")

    def run_ops(self, *args: str, **env: str) -> Tuple[int, str]:
        return run_script(SCRIPT, list(args), cwd=self.root, extra_env=dict(self.env, **env))

    def collect(self, *args: str, **env: str) -> Tuple[int, str]:
        return self.run_ops("run", *args, "--out", str(self.out), **env)

    def ssh_called(self) -> bool:
        return (self.fake / "args").exists()

    def ssh_args(self) -> List[str]:
        return (self.fake / "args").read_text(encoding="utf-8").splitlines()

    def ssh_stdin(self) -> str:
        return (self.fake / "stdin").read_text(encoding="utf-8")

    def record(self) -> str:
        files = sorted(self.out.glob("*.txt"))
        self.assertEqual(len(files), 1, files)
        return files[0].read_text(encoding="utf-8")

    def server_output(self, record: Optional[str] = None) -> str:
        return (record or self.record()).split("## サーバーの出力\n\n", 1)[1]


class RefuseTest(OpsCollectCase):
    """登録に無い接続先・調査の名前・危ない引数は、ssh を呼ばずに断る（67、68）"""

    def assert_refused(self, *args: str, word: str = "") -> str:
        code, out = self.collect(*args)
        self.assertEqual(code, 2, out)
        self.assertFalse(self.ssh_called(), "ssh が呼ばれた: " + out)
        self.assertFalse(self.out.exists(), "記録が書かれた")
        if word:
            self.assertIn(word, out)
        return out

    def test_unregistered_target(self):
        out = self.assert_refused("db9.example.com", "disk", word="登録が無い")
        self.assertIn("web1", out)  # 登録済みの名前を出して、直し方が分かるようにする

    def test_target_that_looks_like_ssh_option(self):
        self.assert_refused("-oProxyCommand=touch /tmp/x", "disk")

    def test_unknown_probe_and_arbitrary_command(self):
        for probe in ("rm -rf /", "disk; id", "du", "$(id)"):
            out = self.assert_refused("web1", probe, word="任意のコマンドは実行できない")
            self.assertIn("docker-logs", out)

    def test_dangerous_container(self):
        for value in ("web; id", "$(id)", "web\nid", "../web", "`id`", "db"):
            self.assert_refused("web1", "docker-logs", "--container", value, "--since", "1h", "--lines", "10", word="登録が無い")

    def test_dangerous_log_file(self):
        for value in ("/var/log/app/../../etc/shadow", "/etc/shadow", "/var/log/app/app.log; id", "/var/log/app/app.log\nid",
                      "$(cat /etc/passwd)"):
            self.assert_refused("web1", "file-log", "--file", value, word="登録が無い")

    def test_dangerous_since_and_lines(self):
        for value in ("1h; id", "$(id)", "1h\nid", "..", "1w", "0h", "99999h", "-1h"):
            self.assert_refused("web1", "os-logs", "--since=" + value, "--lines", "10", word="--since")
        for value in ("10; id", "$(id)", "10\n20", "..", "0", "5001", "1e3"):
            self.assert_refused("web1", "os-logs", "--since", "1h", "--lines=" + value, word="--lines")

    def test_dangerous_priority_timeout_and_limits(self):
        self.assert_refused("web1", "os-logs", "--since", "1h", "--lines", "10", "--priority", "err; id", word="--priority")
        self.assert_refused("web1", "disk", "--timeout", "1; id", word="--timeout")
        self.assert_refused("web1", "disk", "--timeout", "601", word="--timeout")
        self.assert_refused("web1", "disk", "--max-lines", "$(id)", word="--max-lines")
        self.assert_refused("web1", "disk", "--max-bytes", "..", word="--max-bytes")

    def test_logs_require_period_and_line_limit(self):
        self.assert_refused("web1", "os-logs", word="必須")
        self.assert_refused("web1", "os-logs", "--since", "1h", word="--lines")
        self.assert_refused("web1", "docker-logs", "--container", "web", "--lines", "10", word="--since")
        self.assert_refused("web1", "docker-logs", "--since", "1h", "--lines", "10", word="--container")
        self.assert_refused("web1", "file-log", word="--file")

    def test_option_of_another_probe(self):
        self.assert_refused("web1", "disk", "--container", "web", word="使えない")
        self.assert_refused("web1", "disk", "--file", "/var/log/app/app.log", word="使えない")

    def test_container_of_another_host(self):
        self.assert_refused("stg1", "docker-logs", "--container", "web", "--since", "1h", "--lines", "10", word="登録が無い")

    def test_missing_or_broken_targets_file(self):
        (self.root / "scripts" / "isdd" / "ops_targets.json").unlink()
        self.assert_refused("web1", "disk", word="scripts/isdd/ops_targets.json")
        self.set_targets("{broken")
        self.assert_refused("web1", "disk", word="JSON")

    def test_invalid_registration_is_not_used(self):
        self.set_targets({"hosts": {"web1": {"env": "本番", "ssh": "-oProxyCommand=id"}}})
        self.assert_refused("web1", "disk", word="check-targets")

    def test_out_is_required(self):
        code, out = self.run_ops("run", "web1", "disk")
        self.assertEqual(code, 2, out)
        self.assertIn("引数の誤り", out)
        self.assertFalse(self.ssh_called())


class CheckTargetsTest(OpsCollectCase):
    """登録のファイルの形の検査と一覧（67）"""

    def check(self, hosts) -> Tuple[int, str]:
        self.set_targets({"hosts": hosts})
        return self.run_ops("check-targets")

    def test_valid_file(self):
        code, out = self.run_ops("check-targets")
        self.assertEqual(code, 0, out)
        self.assertIn("接続先 2 件", out)
        self.assertFalse(self.ssh_called())

    def test_each_kind_of_error(self):
        good = {"env": "検証", "ssh": "ops@stg1"}
        for label, host, word in (
                ("env", dict(good, env="production"), "env"),
                ("ssh にオプション", dict(good, ssh="-oProxyCommand=id"), "ssh"),
                ("ssh に空白とコマンド", dict(good, ssh="ops@stg1 rm -rf /"), "ssh"),
                ("ssh に $()", dict(good, ssh="ops@$(id)"), "ssh"),
                ("ssh が無い", {"env": "検証"}, "ssh"),
                ("port", dict(good, port=70000), "port"),
                ("log_files に ..", dict(good, log_files=["/var/log/../etc/shadow"]), "log_files"),
                ("log_files が相対パス", dict(good, log_files=["app.log"]), "log_files"),
                ("log_files に ;", dict(good, log_files=["/var/log/a.log; id"]), "log_files"),
                ("log_files が配列でない", dict(good, log_files="/var/log/a.log"), "log_files"),
                ("containers に $()", dict(good, containers=["$(id)"]), "containers"),
                ("reach にポートが無い", dict(good, reach=["db.internal"]), "reach"),
                ("cert_files に改行", dict(good, cert_files=["/etc/a.pem\n/etc/b"]), "cert_files"),
        ):
            with self.subTest(label):
                code, out = self.check({"stg1": host})
                self.assertEqual(code, 1, out)
                self.assertIn("✗ 誤り", out)
                self.assertIn(word, out)

    def test_bad_host_name_and_empty_hosts(self):
        code, out = self.check({"web 1; id": {"env": "検証", "ssh": "stg1"}})
        self.assertEqual(code, 1, out)
        self.assertIn("接続先の名前", out)
        code, out = self.check({})
        self.assertEqual(code, 1, out)
        self.set_targets({"servers": {}})
        code, out = self.run_ops("check-targets")
        self.assertEqual(code, 1, out)
        self.assertIn("hosts", out)

    def test_unknown_key_is_a_warning(self):
        code, out = self.check({"stg1": {"env": "検証", "ssh": "stg1", "log_file": ["/var/log/a.log"]}})
        self.assertEqual(code, 0, out)
        self.assertIn("⚠ 警告", out)
        self.assertIn("log_file", out)

    def test_list(self):
        code, out = self.run_ops("list")
        self.assertEqual(code, 0, out)
        for word in ("web1（本番）", "stg1（検証）", "/var/log/app/app.log", "resource", "disk", "sar", "process", "kernel",
                     "network", "time", "cert", "cron", "docker-ps", "docker-logs", "os-logs", "file-log", "snapshot"):
            self.assertIn(word, out)
        self.assertNotIn("OPS_DB_MAIN", out)  # databases は読まない
        self.assertFalse(self.ssh_called())


class SshCallTest(OpsCollectCase):
    """ssh に渡る引数と、標準入力に流す文（68）"""

    def test_ssh_arguments(self):
        code, out = self.collect("web1", "disk")
        self.assertEqual(code, 0, out)
        args = self.ssh_args()
        self.assertEqual(args[-4:], ["--", "ops@web1.example.com", "sh", "-s"])
        self.assertIn("BatchMode=yes", args)
        self.assertIn("ConnectTimeout=10", args)
        self.assertEqual(args[args.index("-p") + 1], "2222")
        self.collect("stg1", "disk", "--timeout", "5")
        args = self.ssh_args()
        self.assertEqual(args[-4:], ["--", "stg1", "sh", "-s"])
        self.assertNotIn("-p", args)
        self.assertIn("ConnectTimeout=5", args)

    def test_disk_script_does_not_use_du_or_find(self):
        self.collect("web1", "disk")
        script = self.ssh_stdin()
        self.assertIn("df -P -k", script)
        self.assertIn("df -P -i", script)
        self.assertNotRegex(script, r"\b(du|find)\b")

    def test_docker_logs_script(self):
        code, out = self.collect("web1", "docker-logs", "--container", "web", "--since", "2h", "--lines", "50")
        self.assertEqual(code, 0, out)
        self.assertIn("docker logs --since 120m --tail 50 --timestamps web", self.ssh_stdin())

    def test_os_logs_script(self):
        self.collect("web1", "os-logs", "--since", "1d", "--lines", "300", "--priority", "err")
        script = self.ssh_stdin()
        self.assertIn("journalctl --no-pager --since '1440 min ago' -n 300 -p err", script)
        self.assertIn("tail -n 300 /var/log/syslog", script)

    def test_file_log_script_quotes_the_path(self):
        self.collect("web1", "file-log", "--file", "/var/log/app/app.log", "--lines", "20")
        script = self.ssh_stdin()
        self.assertIn("f=/var/log/app/app.log\n", script)
        self.assertIn('tail -n 20 -- "$f"', script)

    def test_registered_values_reach_the_script(self):
        self.collect("web1", "network")
        self.assertIn("reach db.internal 5432", self.ssh_stdin())
        self.collect("web1", "cert")
        self.assertIn("cert_one /etc/ssl/certs/app.pem", self.ssh_stdin())
        self.collect("web1", "docker-ps")
        script = self.ssh_stdin()
        self.assertRegex(script, r"docker inspect --format '[^']*State\.ExitCode[^']*' web\n")
        self.assertNotIn("Config.Env", script)  # 環境変数の値は出さない
        self.assertNotIn("docker exec", script)

    def test_every_probe_is_valid_sh_and_changes_nothing(self):
        """全部の調査の文が sh の文法として正しく、書き換えるコマンドを含まない"""
        extra = {"docker-logs": ["--container", "web", "--since", "1h", "--lines", "10"],
                 "os-logs": ["--since", "1h", "--lines", "10"], "file-log": ["--file", "/var/log/app/app.log"]}
        probes = ["resource", "disk", "sar", "process", "kernel", "network", "time", "cert", "cron", "docker-ps",
                  "docker-logs", "os-logs", "file-log", "snapshot"]
        for probe in probes:
            with self.subTest(probe):
                code, out = self.collect("web1", probe, *extra.get(probe, []))
                self.assertEqual(code, 0, out)
                script = self.ssh_stdin()
                done = subprocess.run(["/bin/sh", "-n", str(self.fake / "stdin")], capture_output=True, text=True)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertTrue(script.rstrip().endswith("exit 0"))
                commands = re.sub(r"'[^']*'", "''", script)  # 引用した文（見出しと grep の語）を除く
                self.assertNotRegex(commands, r"\b(rm|mv|cp|tee|kill|pkill|sudo|chmod|chown|mkdir|touch|dd|truncate|reboot|shutdown)\b")
                self.assertNotRegex(script, r"systemctl (start|stop|restart|reload|enable|disable)|docker (rm|stop|start|restart|exec|kill|run)")
                self.assertNotRegex(script, r"[^2&]>\s*[^/&\s]|>>")  # ファイルへの書き込みが無い（/dev/null と 2>&1 だけ）

    def test_commands_missing_on_server(self):
        """コマンドが無いサーバーでは、その調査だけ「取れない」と理由を書いて続ける"""
        empty = self.tmp / "empty"
        empty.mkdir()
        for probe, word in (("docker-ps", "docker が無い"), ("time", "サーバーの時刻"), ("snapshot", "docker が無い")):
            with self.subTest(probe):
                code, out = self.collect("web1", probe, FAKE_SSH_MODE="exec", FAKE_SSH_PATH="%s:/bin:/usr/bin" % empty)
                self.assertEqual(code, 0, out)
                files = sorted(self.out.glob("*-%s.txt" % probe))
                text = self.server_output(files[-1].read_text(encoding="utf-8"))
                self.assertIn(word, text)
                if probe != "time":
                    self.assertIn("取れない: ", text)


class SarTest(OpsCollectCase):
    """sysstat が無いとき、容量の履歴が無いときの出力（68、70）"""

    def run_sar(self, path: str) -> str:
        code, out = self.collect("web1", "sar", "--lines", "5", FAKE_SSH_MODE="exec", FAKE_SSH_PATH=path)
        self.assertEqual(code, 0, out)
        return self.server_output()

    def test_sysstat_missing(self):
        empty = self.tmp / "empty"
        empty.mkdir()
        if any((Path(folder) / "sar").exists() for folder in ("/usr/sbin", "/sbin")):
            self.skipTest("このマシンは /usr/sbin か /sbin に sar があり、sar の無いサーバーを作れない")
        text = self.run_sar(str(empty))
        self.assertIn("取れない: sar が無い（sysstat が入っていない）", text)
        self.assertIn("--metrics", text)
        self.assertIn("trend", text)

    def test_long_history_keeps_the_column_names(self):
        # 行数の上限で末尾だけを残すときも、先頭の 3 行（列の名前の行まで）を残す
        stub = self.tmp / "stub"
        stub.mkdir()
        sar = stub / "sar"
        sar.write_text("#!/bin/sh\n"
                       'echo "Linux 6.1 (host)"; echo; echo "00:00:01  CPU  %user  %idle"\n'
                       'i=10; while [ $i -lt 30 ]; do echo "00:$i:01  all  1.00  99.00"; i=$((i + 1)); done\n', encoding="utf-8")
        sar.chmod(0o755)
        text = self.run_sar("%s:/bin:/usr/bin" % stub)
        self.assertIn("00:00:01  CPU  %user  %idle\n（途中を省いた。下は末尾の 5 行）\n00:25:01", text)
        self.assertIn("00:29:01", text)
        self.assertNotIn("00:12:01", text)

    def test_no_disk_history(self):
        stub = self.tmp / "stub"
        stub.mkdir()
        sar = stub / "sar"
        sar.write_text("#!/bin/sh\n"
                       'if [ "$1" = "-F" ]; then echo "Requested activities not available in file /var/log/sa/sa13" >&2; exit 1; fi\n'
                       'i=0; while [ $i -lt 20 ]; do echo "12:0$((i % 10)):01 AM  all  $i.00  0.00"; i=$((i + 1)); done\n', encoding="utf-8")
        sar.chmod(0o755)
        text = self.run_sar("%s:/bin:/usr/bin" % stub)
        self.assertIn("19.00", text)
        self.assertNotIn(" 3.00", text)  # --lines 5 で末尾だけ
        self.assertIn("取れない: 容量の履歴が無い", text)
        self.assertIn("Requested activities not available", text)
        self.assertIn("-S XDISK", text)
        self.assertIn("設定を変えるのは人", text)


class RecordTest(OpsCollectCase):
    """記録の先頭、伏せる処理、行数とバイト数の上限、標準出力に出すもの（69）"""

    def test_header_and_stdout(self):
        self.canned(DF_OUT)
        code, out = self.collect("web1", "disk")
        self.assertEqual(code, 0, out)
        record = self.record()
        self.assertRegex(record, r"取った時刻: \d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d\n")
        self.assertIn("接続先: web1（本番）", record)
        self.assertIn("調査: disk", record)
        self.assertIn("df -P -k", record.split("## サーバーの出力")[0])  # サーバーで実行した文
        self.assertNotIn("ops@web1.example.com", record)
        self.assertIn("/dev/sda1", self.server_output(record))
        # 標準出力には、場所・行数・切ったか・伏せた件数だけ。中身は流さない
        self.assertIn("記録を書いた: %s" % self.out, out)
        self.assertIn("サーバーの出力の行数: 10（切っていない）", out)
        self.assertIn("伏せた件数: 0", out)
        self.assertNotIn("/dev/sda1", out)
        self.assertNotIn("Filesystem", out)

    def test_redaction(self):
        secrets = ["alice@example.co.jp", "hunter2", "s3cr3t-value", "abcDEF123456", "dXNlcjpwYXNz", "tok_live_1", "pw-in-url",
                   "0123456789abcdef0123456789abcdef01234567", "eyJhbGciOiJIUzI1NiJ9abcdefghijklmnopqrstuvwxyz012345", "quoted pass"]
        self.canned("\n".join([
            "user alice@example.co.jp logged in",
            "DB_PASSWORD=hunter2 retry=3",
            'config {"client_secret": "s3cr3t-value", "name": "app"}',
            "Authorization: Bearer abcDEF123456",
            "proxy-authorization: Basic dXNlcjpwYXNz",
            "API_TOKEN: tok_live_1",
            "connect postgres://app:pw-in-url@db.internal:5432/app",
            "commit 0123456789abcdef0123456789abcdef01234567 deployed",
            "jwt eyJhbGciOiJIUzI1NiJ9abcdefghijklmnopqrstuvwxyz012345 used",
            "password='quoted pass' ok",
            "unit getty@tty1.service loaded active running",
            "path /var/lib/docker/overlay2/short/merged used 12%",
        ]) + "\n")
        code, out = self.collect("web1", "os-logs", "--since", "1h", "--lines", "100")
        self.assertEqual(code, 0, out)
        text = self.server_output()
        for secret in secrets:
            self.assertNotIn(secret, text)
            self.assertNotIn(secret, out)
        # 伏せたあとも、何の行かは読める
        for kept in ("user [伏せた] logged in", "DB_PASSWORD=[伏せた] retry=3", '"name": "app"', "Authorization: [伏せた]",
                     "postgres://app:[伏せた]@db.internal:5432/app", "commit [伏せた] deployed", "getty@tty1.service",
                     "/var/lib/docker/overlay2/short/merged used 12%"):
            self.assertIn(kept, text)
        self.assertRegex(out, r"伏せた件数: 1\d（")
        for label in ("メールアドレス 1", "Authorization のヘッダー 2", "名前=値 の形の秘密の値", "トークン"):
            self.assertIn(label, out)

    def test_redaction_of_cookies_and_short_password_names(self):
        # Cookie のヘッダーは値の全体を伏せる。pass・pw は、区切られた 1 語のときだけ伏せる（passed や bypass は伏せない）
        self.canned("\n".join([
            "INFO Cookie: sessionid=abc123def456; theme=dark",
            "INFO Set-Cookie: sid=qqq111; Path=/",
            "INFO pass=shortpw pw=abc db_pass: xyz789",
            "INFO tests passed: 12 bypass=3",
        ]) + "\n")
        code, out = self.collect("stg1", "os-logs", "--since", "30m", "--lines", "10")
        self.assertEqual(code, 0, out)
        body = self.server_output()
        for secret in ("abc123def456", "theme=dark", "qqq111", "shortpw", "pw=abc", "xyz789"):
            self.assertNotIn(secret, body)
        self.assertIn("tests passed: 12 bypass=3", body)
        self.assertIn("Cookie のヘッダー 2", out)

    def test_redaction_of_ssh_error_output(self):
        self.canned("", code=255, err="ssh: connect failed for admin@example.com token=abc123\n")
        code, out = self.collect("web1", "disk")
        self.assertEqual(code, 1, out)
        record = self.record()
        self.assertIn("ssh: connect failed", record)
        self.assertNotIn("admin@example.com", record)
        self.assertNotIn("abc123", record)
        self.assertIn("終了コード 255", out)
        self.assertIn("直し方", out)
        self.assertIn("結果: 失敗か打ち切り", record)

    def test_line_limit(self):
        self.canned("".join("line %d\n" % i for i in range(1, 51)))
        code, out = self.collect("web1", "file-log", "--file", "/var/log/app/app.log", "--max-lines", "10")
        self.assertEqual(code, 0, out)
        record = self.record()
        text = self.server_output(record)
        self.assertEqual(text.splitlines(), ["line %d" % i for i in range(1, 11)])
        self.assertIn("行数の上限（10 行）で切った。もとは 50 行", record)
        self.assertIn("サーバーの出力の行数: 10（行数の上限（10 行）で切った", out)
        self.assertIn("取り直す", out)

    def test_byte_limit(self):
        self.canned("".join("ログの行 %04d あいうえお\n" % i for i in range(200)))
        code, out = self.collect("web1", "file-log", "--file", "/var/log/app/app.log", "--max-bytes", "1000")
        self.assertEqual(code, 0, out)
        record = self.record()
        body = self.server_output(record)
        self.assertLessEqual(len(body.encode("utf-8")), 1001)  # 末尾の改行 1 つを含む
        self.assertGreater(len(body.encode("utf-8")), 900)
        self.assertNotIn("\ufffd", body)  # 文字の途中で切っても壊れた文字を残さない
        self.assertIn("バイト数の上限（1000 バイト）で切った", record)
        self.assertIn("バイト数の上限（1000 バイト）で切った", out)

    def test_huge_output_stops_receiving(self):
        self.canned("x" * 80 + "\n" + ("y" * 99 + "\n") * 3000)
        code, out = self.collect("web1", "file-log", "--file", "/var/log/app/app.log", "--max-bytes", "100")
        self.assertEqual(code, 0, out)
        self.assertIn("受け取りを途中でやめた", out)
        self.assertLessEqual(len(self.server_output().encode("utf-8")), 101)

    def test_file_names_do_not_collide(self):
        for _ in range(3):
            code, out = self.collect("web1", "docker-logs", "--container", "web", "--since", "1h", "--lines", "5")
            self.assertEqual(code, 0, out)
        files = sorted(path.name for path in self.out.glob("*.txt"))
        self.assertEqual(len(files), 3)
        self.assertTrue(all("-web1-docker-logs-web" in name for name in files), files)


class TimeoutTest(OpsCollectCase):
    def test_overall_time_limit(self):
        started = time.time()
        code, out = self.collect("web1", "resource", "--timeout", "1", FAKE_SSH_MODE="hang")
        self.assertLess(time.time() - started, 15)
        self.assertEqual(code, 1, out)
        self.assertIn("時間の上限（1 秒）を超えた", out)
        self.assertIn("直し方", out)
        self.assertIn("時間の上限（1 秒）を超えた", self.record())


class MetricsTest(OpsCollectCase):
    """ディスクの使用率の履歴と、100% に達する日の見積もり（70）"""

    def csv_path(self) -> Path:
        return self.tmp / "history" / "ops_metrics.csv"

    def write_csv(self, rows: List[Tuple[datetime, str, str, float]]) -> None:
        self.csv_path().parent.mkdir(parents=True, exist_ok=True)
        lines = ["datetime,target,mount,used_percent"] + ["%s,%s,%s,%s" % (when.isoformat(), t, m, v) for when, t, m, v in rows]
        self.csv_path().write_text("\n".join(lines) + "\n", encoding="utf-8")

    def trend(self, *args: str) -> str:
        code, out = self.run_ops("trend", "--metrics", str(self.csv_path()), *args)
        self.assertEqual(code, 0, out)
        return out

    def test_disk_appends_rows(self):
        self.canned(DF_OUT)
        for _ in range(2):
            code, out = self.collect("web1", "disk", "--metrics", str(self.csv_path()))
            self.assertEqual(code, 0, out)
            self.assertIn("2 行足した", out)
        lines = self.csv_path().read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0], "datetime,target,mount,used_percent")
        self.assertEqual(len(lines), 5)  # 見出しは 1 回だけ。tmpfs と inode の表は入れない
        self.assertRegex(lines[1], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d,web1,/,83$")
        self.assertTrue(lines[2].endswith(",web1,/var/lib/data,50"))

    def test_other_probe_or_failure_appends_nothing(self):
        self.canned("load average: 0.1\n")
        code, out = self.collect("web1", "resource", "--metrics", str(self.csv_path()))
        self.assertIn("--metrics には足さなかった", out)
        self.canned(DF_OUT, code=255)
        code, out = self.collect("web1", "disk", "--metrics", str(self.csv_path()))
        self.assertEqual(code, 1, out)
        self.assertFalse(self.csv_path().exists())

    def test_trend_estimate(self):
        start = datetime(2026, 12, 1, 9, 0, tzinfo=timezone(timedelta(hours=9)))
        self.write_csv([(start + timedelta(days=d), "web1", "/", 70 + 2 * d) for d in range(6)]
                       + [(start + timedelta(days=d), "web1", "/var/lib/data", 50) for d in range(6)])
        out = self.trend()
        # 12-06 に 80%、1 日 2 ポイントなので 10 日後の 12-16 に 100%
        self.assertRegex(out, r"web1 /: いまの使用率 80%、傾き \+2\.00 ポイント/日（6 点、5\.0 日間）。この傾きが続くと 2026-12-16 ごろ 100% に達する")
        self.assertRegex(out, r"web1 /var/lib/data: 増えていない")
        self.assertIn("外れる", out)
        only = self.trend("--target", "web1", "--mount", "/")
        self.assertNotIn("/var/lib/data", only)

    def test_trend_cannot_estimate(self):
        start = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
        self.write_csv([(start, "web1", "/", 70), (start, "stg1", "/", 40), (start + timedelta(hours=3), "stg1", "/", 41)])
        out = self.trend()
        self.assertRegex(out, r"web1 /: 見積もれない（点が 1 つしか無い")
        self.assertRegex(out, r"stg1 /: 見積もれない（2 点あるが、期間が 3\.0 時間で 24 時間に足りない")
        self.assertNotIn("達する（", out)
        self.assertIn("見積もれない", self.trend("--target", "nohost"))

    def test_trend_skips_broken_rows_and_missing_file(self):
        code, out = self.run_ops("trend", "--metrics", str(self.csv_path()))
        self.assertEqual(code, 2, out)
        self.assertIn("2 回以上実行する", out)
        start = datetime(2026, 12, 1, tzinfo=timezone.utc)
        self.write_csv([(start, "web1", "/", 90), (start + timedelta(days=2), "web1", "/", 94)])
        with self.csv_path().open("a", encoding="utf-8") as handle:
            handle.write("not-a-date,web1,/,x\n")
        out = self.trend()
        self.assertIn("読めない行を 1 行飛ばした", out)
        self.assertIn("2026-12-06 ごろ 100% に達する", out)


if __name__ == "__main__":
    unittest.main()
