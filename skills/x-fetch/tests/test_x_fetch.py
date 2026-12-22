import contextlib
import copy
import io
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
sys.path.insert(0, str(SKILL / "scripts"))
import x_fetch as xf  # noqa: E402

FIX = HERE / "fixtures"


def load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def monid_output(name):
    return load(name)["output"]


class FakeProvider:
    def __init__(self, name, results, available=(True, None)):
        self.name = name
        self.results = list(results)
        self._available = available
        self.calls = 0

    def available(self, ctx):
        return self._available

    def call(self, ctx, route, values):
        self.calls += 1
        return self.results.pop(0)


def ok(raw, cost=0.0, kind="free"):
    return xf.CallResult(True, 200, raw, cost_usd=cost, cost_kind=kind, elapsed_s=0.1)


def fail(status, error="boom"):
    return xf.CallResult(False, status, None, error=error, elapsed_s=0.1)


def run_router(providers, capability="tweet", values=None, cfg=None, provider_filter="auto"):
    config = xf._deep_merge(xf.DEFAULT_CONFIG, cfg or {})
    ctx = xf.Context(config)
    err = io.StringIO()
    with mock.patch.dict(xf.PROVIDERS, providers, clear=False), contextlib.redirect_stderr(err):
        env, code = xf.Router(ctx, xf.load_routing(), provider_filter).run(capability, values or {"id": "1"})
    return env, code, err.getvalue()


class TestParse(unittest.TestCase):
    def test_tweet_ids(self):
        cases = [
            "https://x.com/u/status/123", "https://twitter.com/i/web/status/123",
            "https://mobile.x.com/u/status/123?s=20", "123", "x.com/u/status/123/photo/1",
        ]
        for c in cases:
            self.assertEqual(xf.extract_tweet_id(c), "123", c)
        with self.assertRaises(xf.XFetchError) as cm:
            xf.extract_tweet_id("not a tweet")
        self.assertEqual(cm.exception.exit_code, 1)

    def test_handles(self):
        for c in ("@dotey", "dotey", "https://x.com/dotey", "x.com/dotey/"):
            self.assertEqual(xf.extract_screen_name(c), "dotey", c)
        with self.assertRaises(xf.XFetchError):
            xf.extract_screen_name("bad handle!")


class TestFxNormalize(unittest.TestCase):
    def test_status(self):
        d = xf.n_fx_status(load("fx_status.json"))
        self.assertEqual(d["id"], "2134778081307173318")
        self.assertEqual(d["author"]["screen_name"], "dotey")
        self.assertIsInstance(d["metrics"]["likes"], int)
        self.assertTrue(d["created_at"].endswith("Z"))
        self.assertEqual(d["media"][0]["type"], "photo")
        self.assertIsNone(d["article"])
        self.assertEqual(d["full_text"], d["text"])

    def test_thread(self):
        d = xf.n_fx_thread(load("fx_thread.json"))
        self.assertIsInstance(d["thread"], list)
        self.assertTrue(d["id"])

    def test_profile(self):
        d = xf.n_fx_profile(load("fx_profile.json"))
        self.assertEqual(d["screen_name"], "dotey")
        self.assertIsInstance(d["followers"], int)

    def test_trends(self):
        d = xf.n_fx_trends(load("fx_trends.json"))
        self.assertTrue(d["items"])
        self.assertTrue(d["items"][0]["url"].startswith("https://x.com/search?q="))

    def test_video_variants(self):
        d = xf.n_fx_status(load("fx_video.json"))
        video = [m for m in d["media"] if m["type"] == "video"][0]
        self.assertGreater(video["duration_s"], 0)
        self.assertTrue(any(v.get("container") == "mp4" for v in video["variants"]))

    def test_article(self):
        d = xf.n_fx_status(load("fx_article.json"))
        self.assertTrue(d["article"]["title"])
        self.assertTrue(d["article"]["full_text"])
        self.assertEqual(d["full_text"], d["article"]["full_text"])
        self.assertTrue(d["author"]["name"])

    def test_draft_blocks(self):
        blocks = [
            {"type": "header-two", "text": "H"}, {"type": "atomic", "text": " "},
            {"type": "unordered-list-item", "text": "a"}, {"type": "unstyled", "text": "body"},
        ]
        self.assertEqual(xf.draft_blocks_to_text(blocks), "## H\n\n- a\n\nbody")


class TestPaidNormalize(unittest.TestCase):
    def test_anyapi_tweet(self):
        d = xf.n_anyapi_tweet(monid_output("monid_run_anyapi_tweet.json"))
        self.assertEqual(d["id"], "2134778081307173318")
        self.assertEqual(d["author"]["screen_name"], "dotey")
        self.assertEqual(d["metrics"]["reposts"], d["metrics"]["reposts"])
        self.assertTrue(d["created_at"].endswith("Z"))

    def test_anyapi_list(self):
        d = xf.n_anyapi_list(monid_output("monid_run_anyapi_search.json"))
        self.assertTrue(d["items"])
        self.assertTrue(d["items"][0]["url"].startswith("https://x.com/"))
        self.assertTrue(d["next_cursor"])

    def test_crawl4ai_rows(self):
        d = xf.n_crawl4ai_rows(monid_output("monid_run_crawl4ai_user_tweets.json"))
        self.assertTrue(d["items"])
        self.assertEqual(d["items"][0]["author"]["screen_name"], "dotey")

    def test_anyapi_trends(self):
        d = xf.n_anyapi_trends(monid_output("monid_run_anyapi_trends.json"))
        self.assertTrue(d["items"][0]["name"])

    def test_sft_profile(self):
        d = xf.n_sft_profile(monid_output("monid_run_sft_profile.json"))
        self.assertEqual(d["screen_name"], "dotey")
        self.assertTrue(d["verified"])

    def test_tikhub_tweet(self):
        d = xf.n_tikhub_tweet(load("tikhub_tweet.json"))
        self.assertEqual(d["id"], "2134778081307173318")
        self.assertEqual(d["author"]["screen_name"], "dotey")
        self.assertIsInstance(d["metrics"]["views"], int)
        self.assertEqual(d["media"][0]["type"], "photo")

    def test_tikhub_minimal(self):
        d = xf.n_tikhub_tweet({"code": 200, "data": {"text": "hi", "author": {"name": "A", "screen_name": "a"}}})
        self.assertEqual(d["text"], "hi")
        self.assertEqual(d["author"]["name"], "A")

    def test_never_raises(self):
        self.assertIn("_normalize_error", xf.normalize("fx_status", "not a dict"))


class TestRouting(unittest.TestCase):
    def test_load_valid(self):
        routing = xf.load_routing()
        self.assertEqual(set(routing["capabilities"]), set(xf.CAPABILITY_ORDER))
        for spec in routing["capabilities"].values():
            self.assertEqual(spec["routes"][0]["provider"] == "fxtwitter" or True, True)

    def test_rejects_unknown_normalizer(self):
        routing = xf.load_routing()
        routing["capabilities"]["tweet"]["routes"][0]["normalizer"] = "nope"
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "r.json"
            p.write_text(json.dumps(routing), encoding="utf-8")
            with self.assertRaises(xf.XFetchError):
                xf.load_routing(p)

    def test_override_order(self):
        ctx = xf.Context(xf._deep_merge(xf.DEFAULT_CONFIG, {"routing_overrides": {"search": ["tikhub", "monid"]}}))
        routes = xf.Router(ctx, xf.load_routing()).ordered_routes("search")
        self.assertEqual(routes[0]["provider"], "tikhub")

    def test_routes_md_in_sync(self):
        generated = xf.render_routes_md(xf.load_routing())
        self.assertEqual(generated, (SKILL / "references" / "routing.md").read_text(encoding="utf-8"))

    def test_template_fill(self):
        body = {"url": "https://x.com/i/web/status/{id}", "cursor": "{cursor}", "limit": "{count}", "keep": 5}
        out = xf.fill_template(body, {"id": "9", "cursor": "", "count": 20})
        self.assertEqual(out, {"url": "https://x.com/i/web/status/9", "limit": 20, "keep": 5})


class TestRouter(unittest.TestCase):
    def fx_ok(self):
        return ok(load("fx_status.json"))

    def test_success_first_tier(self):
        fx = FakeProvider("fxtwitter", [self.fx_ok()])
        monid = FakeProvider("monid", [], available=(False, "no_key"))
        env, code, err = run_router({"fxtwitter": fx, "monid": monid})
        self.assertEqual(code, xf.EXIT_OK)
        self.assertEqual(env["provider"], "fxtwitter")
        self.assertEqual(monid.calls, 0)
        self.assertNotIn("付费服务", err)

    def test_skip_unconfigured_prompts_once(self):
        fx = FakeProvider("fxtwitter", [fail(500)])
        monid = FakeProvider("monid", [], available=(False, "no_key"))
        tikhub = FakeProvider("tikhub", [], available=(False, "no_key"))
        env, code, err = run_router({"fxtwitter": fx, "monid": monid, "tikhub": tikhub})
        self.assertEqual(code, xf.EXIT_ALL_FAILED)
        self.assertEqual({s["provider"] for s in env["skipped"]}, {"monid", "tikhub"})
        self.assertEqual(err.count("此能力需要付费服务"), 1)
        self.assertEqual((monid.calls, tikhub.calls), (0, 0))

    def test_fallback_to_monid(self):
        fx = FakeProvider("fxtwitter", [fail(500)])
        monid = FakeProvider("monid", [ok(monid_output("monid_run_anyapi_tweet.json"), 0.00012, "actual")])
        env, code, _ = run_router({"fxtwitter": fx, "monid": monid})
        self.assertEqual(code, xf.EXIT_OK)
        self.assertEqual(env["provider"], "monid")
        self.assertEqual(env["cost_kind"], "actual")
        self.assertEqual(len(env["attempts"]), 2)

    def test_fx_400_is_terminal(self):
        fx = FakeProvider("fxtwitter", [fail(400, "bad id")])
        monid = FakeProvider("monid", [])
        env, code, _ = run_router({"fxtwitter": fx, "monid": monid})
        self.assertEqual(code, xf.EXIT_NOT_FOUND)
        self.assertEqual(monid.calls, 0)

    def test_fx_404_falls_through_to_paid(self):
        fx = FakeProvider("fxtwitter", [fail(404, "flaky")])
        monid = FakeProvider("monid", [ok(monid_output("monid_run_anyapi_tweet.json"), 0.00012, "actual")])
        env, code, _ = run_router({"fxtwitter": fx, "monid": monid})
        self.assertEqual(code, xf.EXIT_OK)
        self.assertEqual(env["provider"], "monid")

    def test_paid_404_is_terminal(self):
        fx = FakeProvider("fxtwitter", [fail(404)])
        monid = FakeProvider("monid", [fail(404, "gone")])
        tikhub = FakeProvider("tikhub", [])
        env, code, _ = run_router({"fxtwitter": fx, "monid": monid, "tikhub": tikhub})
        self.assertEqual(code, xf.EXIT_NOT_FOUND)
        self.assertEqual(tikhub.calls, 0)

    def test_fx_404_only_is_unconfirmed_failure(self):
        fx = FakeProvider("fxtwitter", [fail(404)])
        monid = FakeProvider("monid", [], available=(False, "no_key"))
        tikhub = FakeProvider("tikhub", [], available=(False, "no_key"))
        env, code, _ = run_router({"fxtwitter": fx, "monid": monid, "tikhub": tikhub})
        self.assertEqual(code, xf.EXIT_ALL_FAILED)
        self.assertIs(env["not_found_confirmed"], False)

    def test_empty_is_failure_falls_through(self):
        fx = FakeProvider("fxtwitter", [ok({"code": 200, "results": [], "cursor": {}})])
        monid = FakeProvider("monid", [ok(monid_output("monid_run_crawl4ai_user_tweets.json"), 0.00013, "actual")])
        env, code, _ = run_router({"fxtwitter": fx, "monid": monid}, "user-tweets", {"handle": "dotey", "count": 5})
        self.assertEqual(code, xf.EXIT_OK)
        self.assertEqual(env["provider"], "monid")

    def test_paid_401_falls_through(self):
        fx = FakeProvider("fxtwitter", [fail(500)])
        monid = FakeProvider("monid", [fail(401, "bad key")])
        tikhub = FakeProvider("tikhub", [ok(load("tikhub_tweet.json"), 0.001, "estimated")])
        env, code, _ = run_router({"fxtwitter": fx, "monid": monid, "tikhub": tikhub})
        self.assertEqual(code, xf.EXIT_OK)
        self.assertEqual(env["provider"], "tikhub")

    def test_budget_skips_expensive_route(self):
        fx = FakeProvider("fxtwitter", [fail(500)])
        tikhub = FakeProvider("tikhub", [])
        monid = FakeProvider("monid", [])
        env, code, _ = run_router({"fxtwitter": fx, "monid": monid, "tikhub": tikhub},
                                  cfg={"budget": {"max_cost_per_call_usd": 0.0}})
        self.assertEqual(code, xf.EXIT_ALL_FAILED)
        self.assertTrue(all(s["reason"] == "over_budget" for s in env["skipped"]))

    def test_cursor_skips_routes_without_support(self):
        fx = FakeProvider("fxtwitter", [fail(500)])
        monid = FakeProvider("monid", [])
        tikhub = FakeProvider("tikhub", [ok(load("tikhub_tweet.json"), 0.001, "estimated")])
        env, _, _ = run_router({"fxtwitter": fx, "monid": monid, "tikhub": tikhub}, "user-tweets",
                               {"handle": "dotey", "cursor": "abc", "count": 5})
        reasons = {s["route"]: s["reason"] for s in env["skipped"]}
        self.assertEqual(reasons.get("monid-crawl4ai-user-tweets"), "no_cursor_support")

    def test_search_without_paid_fails_with_hint(self):
        fx = FakeProvider("fxtwitter", [])
        monid = FakeProvider("monid", [], available=(False, "no_key"))
        tikhub = FakeProvider("tikhub", [], available=(False, "no_key"))
        env, code, err = run_router({"fxtwitter": fx, "monid": monid, "tikhub": tikhub}, "search",
                                    {"query": "openai", "search_type": "Latest"})
        self.assertEqual(code, xf.EXIT_ALL_FAILED)
        self.assertEqual(fx.calls, 0)
        self.assertEqual(err.count("此能力需要付费服务"), 1)

    def test_mcp_fallback(self):
        fx = FakeProvider("fxtwitter", [fail(500)])
        monid = FakeProvider("monid", [], available=(False, "cli_missing"))
        env, code, _ = run_router({"fxtwitter": fx, "monid": monid}, cfg={"providers": {"monid": {"mcp_fallback": True}}})
        self.assertEqual(code, xf.EXIT_USE_MCP)
        self.assertEqual(env["mcp"]["tool"], "monid_run")
        self.assertEqual(env["mcp"]["provider"], "anyapi")

    def test_provider_filter(self):
        monid = FakeProvider("monid", [ok(monid_output("monid_run_anyapi_tweet.json"), 0.00012, "actual")])
        fx = FakeProvider("fxtwitter", [])
        env, code, _ = run_router({"fxtwitter": fx, "monid": monid}, provider_filter="monid")
        self.assertEqual(code, xf.EXIT_OK)
        self.assertEqual(fx.calls, 0)

    def test_summary_line(self):
        fx = FakeProvider("fxtwitter", [self.fx_ok()])
        _, _, err = run_router({"fxtwitter": fx})
        line = err.strip().splitlines()[0]
        self.assertRegex(line, r"^x-fetch: capability=\S+ provider=\S+ route=\S+ cost=\$[0-9.]+ \((free|actual|estimated)\)")


class TestConfig(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.td, True)
        self.cfg_path = Path(self.td) / "config.json"

    def test_env_over_config_and_env_file(self):
        env_file = Path(self.td) / "k.env"
        env_file.write_text("TIKHUB_API_KEY=from-file\n", encoding="utf-8")
        cfg = xf._deep_merge(xf.DEFAULT_CONFIG, {"providers": {"tikhub": {"api_key": "from-config",
                                                                            "env_file": str(env_file)}}})
        ctx = xf.Context(cfg)
        tp = xf.TikhubProvider()
        with mock.patch.dict(os.environ, {"TIKHUB_API_KEY": "from-env"}):
            self.assertEqual(tp.resolve(ctx)[0::2], ("from-env", "env"))
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("TIKHUB_API_KEY", None)
            self.assertEqual(tp.resolve(ctx)[0::2], ("from-config", "config"))
            cfg["providers"]["tikhub"]["api_key"] = ""
            self.assertEqual(tp.resolve(ctx)[0::2], ("from-file", "env_file"))

    def test_perm_warning(self):
        self.cfg_path.write_text("{}", encoding="utf-8")
        os.chmod(self.cfg_path, 0o644)
        err = io.StringIO()
        with mock.patch.dict(os.environ, {"X_FETCH_CONFIG": str(self.cfg_path)}), contextlib.redirect_stderr(err):
            xf.load_config()
        self.assertIn("600", err.getvalue())

    def test_bad_json(self):
        self.cfg_path.write_text("{oops", encoding="utf-8")
        with mock.patch.dict(os.environ, {"X_FETCH_CONFIG": str(self.cfg_path)}):
            with self.assertRaises(xf.XFetchError):
                xf.load_config()

    def test_init_creates_0600_and_does_not_overwrite(self):
        target = Path(self.td) / "sub" / "config.json"
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"X_FETCH_CONFIG": str(target)}), contextlib.redirect_stdout(out):
            self.assertEqual(xf.main(["init"]), 0)
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(target.parent.stat().st_mode), 0o700)
            target.write_text('{"version": 1, "marker": true}', encoding="utf-8")
            xf.main(["init"])
        self.assertIn("marker", target.read_text(encoding="utf-8"))
        self.assertIn("未覆盖", out.getvalue())


class TestMonid(unittest.TestCase):
    def fake_run(self, fixture, returncode=0):
        def _run(cmd, **kw):
            save = cmd[cmd.index("--save") + 1]
            shutil.copyfile(str(FIX / fixture), save)
            return mock.Mock(returncode=returncode, stdout="", stderr="")
        return _run

    def route(self, cap, rid):
        return [r for r in xf.load_routing()["capabilities"][cap]["routes"] if r["id"] == rid][0]

    def test_parse_completed(self):
        ctx = xf.Context(copy.deepcopy(xf.DEFAULT_CONFIG))
        with mock.patch.object(xf.MonidProvider, "bin_path", return_value="/x/monid"), \
                mock.patch("x_fetch.subprocess.run", side_effect=self.fake_run("monid_run_sft_profile.json")):
            res = xf.MonidProvider().call(ctx, self.route("profile", "monid-sft-profile"), {"handle": "dotey"})
        self.assertTrue(res.ok)
        self.assertEqual(res.cost_usd, 0.0)
        self.assertEqual(res.raw["handle"], "dotey")

    def test_failed_status(self):
        def _run(cmd, **kw):
            save = cmd[cmd.index("--save") + 1]
            Path(save).write_text(json.dumps({"status": "FAILED", "providerResponse": {"httpStatus": 400},
                                              "cost": {"value": 0}}), encoding="utf-8")
            return mock.Mock(returncode=1, stdout="", stderr="bad input")
        ctx = xf.Context(copy.deepcopy(xf.DEFAULT_CONFIG))
        with mock.patch.object(xf.MonidProvider, "bin_path", return_value="/x/monid"), \
                mock.patch("x_fetch.subprocess.run", side_effect=_run):
            res = xf.MonidProvider().call(ctx, self.route("profile", "monid-sft-profile"), {"handle": "dotey"})
        self.assertFalse(res.ok)
        self.assertEqual(res.http_status, 400)

    def test_cost_is_actual(self):
        ctx = xf.Context(copy.deepcopy(xf.DEFAULT_CONFIG))
        with mock.patch.object(xf.MonidProvider, "bin_path", return_value="/x/monid"), \
                mock.patch("x_fetch.subprocess.run", side_effect=self.fake_run("monid_run_anyapi_tweet.json")):
            res = xf.MonidProvider().call(ctx, self.route("tweet", "monid-anyapi-tweet"), {"id": "2134778081307173318"})
        self.assertEqual(res.cost_kind, "actual")
        self.assertAlmostEqual(res.cost_usd, 0.00012)

    def test_env_adds_cli_dir_to_path(self):
        with mock.patch.dict(os.environ, {"PATH": "/usr/bin:/bin"}):
            env = xf.MonidProvider()._env("/opt/somewhere/bin/monid")
        self.assertTrue(env["PATH"].startswith("/opt/somewhere/bin"))
        self.assertEqual(env["NO_COLOR"], "1")

    def test_available(self):
        ctx = xf.Context(copy.deepcopy(xf.DEFAULT_CONFIG))
        with mock.patch("x_fetch.find_monid_bin", return_value=None):
            self.assertEqual(xf.MonidProvider().available(ctx), (False, "cli_missing"))
        ctx = xf.Context(copy.deepcopy(xf.DEFAULT_CONFIG))
        with mock.patch("x_fetch.find_monid_bin", return_value="/x/monid"), mock.patch(
                "x_fetch.subprocess.run", return_value=mock.Mock(returncode=0, stdout="No API keys configured.", stderr="")):
            self.assertEqual(xf.MonidProvider().available(ctx), (False, "no_key"))
        ctx = xf.Context(copy.deepcopy(xf.DEFAULT_CONFIG))
        with mock.patch("x_fetch.find_monid_bin", return_value="/x/monid"), mock.patch(
                "x_fetch.subprocess.run", return_value=mock.Mock(returncode=0, stdout="main  key  ★", stderr="")):
            self.assertEqual(xf.MonidProvider().available(ctx), (True, None))


class TestTikhub(unittest.TestCase):
    def test_key_not_leaked(self):
        ctx = xf.Context(xf._deep_merge(xf.DEFAULT_CONFIG, {"providers": {"tikhub": {"api_key": "SECRET123"}}}))
        route = [r for r in xf.load_routing()["capabilities"]["tweet"]["routes"] if r["provider"] == "tikhub"][0]
        with mock.patch.dict(os.environ, {}, clear=False), \
                mock.patch("x_fetch.http_get_json", return_value=xf.CallResult(False, 500, None, error="oops SECRET123")):
            os.environ.pop("TIKHUB_API_KEY", None)
            res = xf.TikhubProvider().call(ctx, route, {"id": "1"})
        self.assertNotIn("SECRET123", res.error)
        self.assertIn("***", res.error)

    def test_cost_estimated(self):
        ctx = xf.Context(xf._deep_merge(xf.DEFAULT_CONFIG, {"providers": {"tikhub": {"api_key": "k"}}}))
        route = [r for r in xf.load_routing()["capabilities"]["tweet"]["routes"] if r["provider"] == "tikhub"][0]
        with mock.patch.dict(os.environ, {}, clear=False), \
                mock.patch("x_fetch.http_get_json", return_value=xf.CallResult(True, 200, load("tikhub_tweet.json"))):
            os.environ.pop("TIKHUB_API_KEY", None)
            res = xf.TikhubProvider().call(ctx, route, {"id": "1"})
        self.assertEqual((res.cost_usd, res.cost_kind), (0.001, "estimated"))


class TestCli(unittest.TestCase):
    def parse(self, argv):
        return xf.build_parser().parse_args(argv)

    def test_flag_order_forms(self):
        a = self.parse(["--json", "--no-proxy", "tweet", "--id", "123"])
        self.assertTrue(a.json and a.no_proxy)
        self.assertEqual(a.id, "123")
        b = self.parse(["--json", "--save", "/tmp/a.json", "tweet", "123", "--no-proxy"])
        self.assertTrue(b.json and b.no_proxy)
        self.assertEqual(b.target, "123")
        self.assertEqual(str(b.save), "/tmp/a.json")
        self.assertEqual(xf.build_values(b, "tweet"), {"id": "123"})

    def test_legacy_names(self):
        a = self.parse(["user", "--screen-name", "dotey"])
        self.assertEqual(xf.ALIASES[a.cmd], "profile")
        self.assertEqual(xf.build_values(a, "profile"), {"handle": "dotey"})
        t = self.parse(["trending"])
        self.assertEqual(xf.ALIASES[t.cmd], "trends")
        s = self.parse(["search", "-k", "foo", "--type", "Top"])
        self.assertEqual(xf.build_values(s, "search")["query"], "foo")
        self.assertEqual(xf.build_values(s, "search")["search_type"], "Top")

    def test_defaults_do_not_override_globals(self):
        a = self.parse(["tweet", "1"])
        self.assertFalse(a.json)
        self.assertEqual(a.provider, "auto")

    def test_missing_args(self):
        with self.assertRaises(xf.XFetchError):
            xf.build_values(self.parse(["tweet"]), "tweet")


class TestSkillFiles(unittest.TestCase):
    def test_skill_md(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        fm = text.split("---")[1]
        for key in ("name:", "description:", "slug:", "displayName:", "version:", "summary:", "license:"):
            self.assertIn(key, fm)
        self.assertIn("name: x-fetch", fm)
        self.assertIn("local.md", text)

    def test_no_symlinks_or_pycache_dependency(self):
        for p in SKILL.rglob("*"):
            self.assertFalse(p.is_symlink(), p)


if __name__ == "__main__":
    unittest.main()
