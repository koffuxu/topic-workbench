#!/usr/bin/env python3
"""Topic workbench v1.2 CLI. Python 3.9+, standard library only."""

import argparse
import json
import os
import re
import stat
import sys
from pathlib import Path
from urllib import error, parse, request
from uuid import UUID


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def credentials():
    path = os.environ.get("TOPIC_API_KEY_FILE")
    if path:
        with Path(path).expanduser().open() as f:
            mode = os.fstat(f.fileno()).st_mode
            if not stat.S_ISREG(mode) or mode & 0o077:
                raise ValueError("密钥须为私有文件，请设置权限 600")
            key = f.read().strip()
    else:
        key = os.environ.get("TOPIC_API_KEY", "").strip()
    if not key or not key.isascii() or not key.isprintable():
        raise ValueError("请设置 TOPIC_API_KEY_FILE 或 TOPIC_API_KEY")
    return key


class API:
    def __init__(self, preview):
        self.base = os.environ.get(
            "TOPIC_API_URL", "https://news-api.upshub.top/v2"
        ).rstrip("/")
        url = parse.urlsplit(self.base)
        local = url.hostname in ("localhost", "127.0.0.1", "::1")
        if (
            not url.hostname
            or url.username is not None
            or url.query
            or url.fragment
            or not (url.scheme == "https" or (local and url.scheme == "http"))
        ):
            raise ValueError("服务地址须为可信 HTTPS 地址，本机调试可用 HTTP")
        self.preview = preview
        self.opener = request.build_opener(NoRedirect())

    def call(self, path, method="GET", body=None, **params):
        url = path + (
            "?" + parse.urlencode({k: v for k, v in params.items() if v is not None})
            if params
            else ""
        )
        if method != "GET" and self.preview:
            return {"dry_run": True, "method": method, "path": url, "body": body}
        data = json.dumps(body).encode() if body is not None else None
        req = request.Request(
            self.base + "/" + url,
            data,
            {
                "X-API-Key": credentials(),
                "Content-Type": "application/json",
                "User-Agent": "topic-workbench/1.2",
            },
            method=method,
        )
        try:
            with self.opener.open(req, timeout=20) as resp:
                return json.load(resp)
        except error.HTTPError as exc:
            try:
                detail = json.load(exc).get("detail")
            except (ValueError, AttributeError):
                detail = None
            if isinstance(detail, list):
                detail = [
                    {"field": e.get("loc"), "message": e.get("msg")}
                    for e in detail
                    if isinstance(e, dict)
                ]
            raise ValueError(f"HTTP {exc.code} {detail or '请求被拒绝'}") from None

    def channel(self, channel):
        # Fetch the revision first. A competing edit after this read yields 409.
        config = self.call(f"channels/{channel}/config")
        if channel == "common":
            return {"config": config}
        row = next(x for x in self.call("catalog") if x["channel"] == channel)
        return {
            "config": config,
            "spec": {k: row[k] for k in ("name", "enabled", "production", "rules")},
        }


def slug(value):
    if not re.fullmatch("[a-z][a-z0-9-]{0,47}", value):
        raise argparse.ArgumentTypeError("无效的栏目标识")
    return value


def read_json(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("需要 JSON 对象")
    return data


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run", action="store_true", help="preview writes without sending them"
    )

    def commands(p):
        return p.add_subparsers(
            required=True, dest="command" if p is parser else "action"
        ).add_parser

    cmd = commands(parser)
    for name in ("whoami", "counts", "tags", "options", "funnel"):
        cmd(name)
    ch = commands(cmd("channel"))
    ch("list")
    ch("get").add_argument("id", type=slug)
    for op in ("create", "update"):
        p = ch(op)
        p.add_argument("id", type=slug)
        p.add_argument("--name", required=op == "create")
        p.add_argument("--rules", type=Path, help="JSON rule fields to merge")
        p.add_argument("--content", type=Path, help="UTF-8 Markdown")
        p.add_argument(
            "--preview", action="store_true", help="sample matches without saving"
        )
        for flag in ("enabled", "production"):
            p.add_argument("--" + flag, action=argparse.BooleanOptionalAction)
        if op == "update":
            p.add_argument(
                "--expected", required=True, help="updated_at from channel get"
            )

    def filters(p, required=False):
        p.add_argument("--channel", type=slug, required=required)
        p.add_argument("--q")
        p.add_argument("--tag")
        p.add_argument("--offset", type=int, default=0)

    for view in ("pool", "raw", "favorites", "records", "watch"):
        filters(commands(cmd(view))("list"))
    filters(cmd("recommend"), True)
    queue = commands(cmd("queue"))
    filters(queue("list"))
    for action in ("next", "claim"):
        p = queue(action)
        p.add_argument("--channel", type=slug, required=True)
        if action == "claim":
            p.add_argument("--expected", required=True, type=int)
    for action in ("complete", "fail", "pause", "resume", "remove", "top", "edit"):
        p = queue(action)
        p.add_argument("id", type=int)
        if action in ("complete", "fail"):
            p.add_argument("--detail-file", type=Path, required=True)
        if action == "edit":
            p.add_argument("--file", type=Path, required=True)
        if action == "top":
            p.add_argument("--before", type=int)
    commands(cmd("topic"))("get").add_argument("id", type=int)
    commands(cmd("material"))("get").add_argument("id", type=UUID)
    intake = cmd("intake")
    intake.add_argument("--channel", type=slug, required=True)
    intake.add_argument("--mode", choices=["save", "queue"], required=True)
    intake.add_argument("--url", required=True)
    intake.add_argument("--title", required=True)
    intake.add_argument("--source-url")
    intake.add_argument("--note")
    intake.add_argument("--article", type=Path)
    intake.add_argument("--due")
    sources = commands(cmd("sources"))
    sources("list")
    sources("create").add_argument("--file", type=Path, required=True)
    update = sources("update")
    update.add_argument("id", type=int)
    update.add_argument("--file", type=Path, required=True)
    for name in ("pick", "subscribe", "benchmark", "rename-tag"):
        cmd(name).add_argument("--file", type=Path, required=True)
    labels = cmd("labels")
    labels.add_argument("id", type=UUID)
    labels.add_argument("--file", type=Path, required=True)
    mark = cmd("mark")
    mark.add_argument("id", type=UUID)
    mark.add_argument("value", choices=["favorite", "ignored", "clear"])
    return parser.parse_args()


def run(a):
    api = API(a.dry_run)
    call = api.call
    c = a.command
    action = getattr(a, "action", None)
    if c in ("whoami", "counts", "tags", "options", "funnel"):
        return call("channels" if c == "counts" else c)
    if c == "channel":
        if action == "list":
            return call("catalog")
        if action == "get":
            return api.channel(a.id)
        if a.id in ("common", "other"):
            raise ValueError("保留标识，请使用普通栏目 ID")
        create = action == "create"
        if not create:
            current = api.channel(a.id)
            if a.expected != current["config"]["updated_at"]:
                raise ValueError("配置已变化，请重新读取并核对差异")
        spec = (
            {"enabled": True, "production": False, "rules": {}}
            if create
            else current["spec"]
        )
        for k in ("name", "enabled", "production"):
            if getattr(a, k) is not None:
                spec[k] = getattr(a, k)
        if a.rules:
            spec["rules"].update(read_json(a.rules))
        content = "" if create else current["config"]["content"]
        if a.content:
            content = a.content.read_text(encoding="utf-8")
        if a.preview:
            return call(f"catalog/{a.id}/preview", "POST", spec)
        if create:
            result = call("catalog/" + a.id, "PUT", dict(spec, content=content))
        else:
            result = call(
                f"channels/{a.id}/config",
                "PUT",
                dict(spec=spec, content=content, expected=a.expected),
            )
        return result if a.dry_run else api.channel(a.id)
    if c in ("pool", "raw", "favorites", "records", "watch", "recommend") or (
        c == "queue" and action == "list"
    ):
        return call(
            "topics",
            view="radar" if c == "recommend" else c,
            channel=a.channel,
            q=a.q,
            tag=a.tag,
            offset=a.offset,
        )
    if c in ("topic", "material"):
        return call(f"{c}s/{a.id}")
    if c == "queue":
        if action == "next":
            return call(f"queue/{a.channel}/next")
        if action == "claim":
            return call(f"queue/{a.channel}/claim", "POST", {}, expected=a.expected)
        payload = {}
        if action in ("complete", "fail"):
            payload["detail"] = a.detail_file.read_text(encoding="utf-8")
        elif action == "edit":
            payload = read_json(a.file)
        elif action == "top":
            payload["before"] = a.before
        result = call(f"topics/{a.id}/{action}", "POST", payload)
        return result if a.dry_run else call(f"topics/{a.id}")
    if c == "intake":
        body = {
            k: getattr(a, k)
            for k in ("channel", "title", "url", "source_url", "note", "due", "mode")
            if getattr(a, k) is not None
        }
        if a.article:
            body["article"] = a.article.read_text(encoding="utf-8")
        result = call("intake", "POST", body)
        if not a.dry_run:
            if result["result"] in ("blocked", "published_or_recorded"):
                raise ValueError(f"不能重复提交 {result}")
            result["verified"] = (
                call("topics/" + str(result["id"]))
                if a.mode == "queue"
                else call(
                    "materials/" + result["raw_id"], channel=a.channel, mode="save"
                )
            )
        return result
    if c == "sources":
        if action == "list":
            return call("sources")
        if action == "create":
            return call("sources", "POST", read_json(a.file))
        return call("sources/" + str(a.id), "PUT", read_json(a.file))
    if c in ("labels", "mark"):
        return call(
            f"materials/{a.id}/{c}",
            "PUT",
            read_json(a.file) if c == "labels" else {"mark": a.value},
        )
    body = read_json(a.file)
    if c == "pick":
        body["origin"] = "pick"
        UUID(body["raw_id"])
    return call(
        {
            "pick": "topics",
            "subscribe": "subscriptions",
            "benchmark": "benchmarks",
            "rename-tag": "tags",
        }[c],
        "PUT" if c == "rename-tag" else "POST",
        body,
    )


if __name__ == "__main__":
    try:
        print(json.dumps(run(arguments()), ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, StopIteration, TypeError) as exc:
        print(
            json.dumps(
                {"error": str(exc) or "服务返回异常，请先核对状态"}, ensure_ascii=False
            ),
            file=sys.stderr,
        )
        sys.exit(1)
