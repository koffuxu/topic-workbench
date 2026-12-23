#!/usr/bin/env python3
"""Topic workbench v1.4 CLI. Python 3.9+, standard library only."""

import argparse
import json
import os
import re
import stat
import sys
import time
from http.client import HTTPException
from pathlib import Path
from urllib import error, parse, request
from uuid import UUID, uuid4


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

    def call(self, path, method="GET", body=None, *, request_id=None, **params):
        url = path + (
            "?" + parse.urlencode({k: v for k, v in params.items() if v is not None})
            if params
            else ""
        )
        if method != "GET" and self.preview:
            preview = {"dry_run": True, "method": method, "path": url, "body": body}
            if request_id:
                preview["idempotency_key"] = request_id
            return preview
        data = json.dumps(body).encode() if body is not None else None
        req = request.Request(
            self.base + "/" + url,
            data,
            {
                "X-API-Key": credentials(),
                "Content-Type": "application/json",
                "X-Workbench-Surface": "cli",
                "User-Agent": "topic-workbench/1.4",
            },
            method=method,
        )
        if request_id:
            req.add_header("Idempotency-Key", request_id)
        read = method == "GET" or path.endswith("/preview")
        for delay in (0, 0.25, 0.75) if method == "GET" else (0,):
            if delay:
                time.sleep(delay)
            try:
                with self.opener.open(req, timeout=20) as resp:
                    return json.load(resp)
            except error.HTTPError as exc:
                with exc:
                    if exc.code < 500 and exc.code != 408:
                        self.http_error(exc)
                    reason = f"HTTP {exc.code}"
            except (HTTPException, OSError, ValueError) as exc:
                reason = type(exc).__name__
        if read:
            raise ValueError(f"读取失败（{reason}），可稍后重试")
        hint = f"；本次 --idempotency-key {request_id}" if request_id else ""
        raise ValueError(
            f"写入结果未知（{reason}），先回读发布队列、记录或配置确认，不要盲重试{hint}"
        )

    @staticmethod
    def http_error(exc):
        try:
            detail = json.load(exc).get("detail")
        except (ValueError, AttributeError, HTTPException, OSError):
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
    cmd(
        "policy", help="查询有效入库策略及版本（read，限栏 Key 必传 --channel）"
    ).add_argument("--channel", type=slug)
    ch = commands(cmd("channel"))
    ch("list").add_argument("--brief", action="store_true")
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
    recommend = cmd("recommend")
    filters(recommend, True)
    recommend.add_argument("--include-queued", action="store_true")
    queue = commands(cmd("queue"))
    filters(queue("list"))
    for action in ("next", "claim"):
        p = queue(action)
        p.add_argument("--channel", type=slug, required=True)
        if action == "claim":
            p.add_argument("--expected", required=True, type=int)
    for action in ("review", "review-status"):
        p=queue(action)
        p.add_argument("--channel",type=slug,required=True)
        p.add_argument("--raw-id",type=UUID,required=True)
        if action=="review":
            p.add_argument("--verified",action="store_true",required=True,help="仅在按栏目制作准入规则核实后确认")
            p.add_argument("--evidence-file",type=Path,required=True,help="核实结论及公开证据链接")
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
    intake.add_argument(
        "--mode",
        choices=["save", "queue"],
        default="save",
        help="默认收藏，queue 受核实和入库策略约束，先用 policy --channel ID 查询",
    )
    intake.add_argument("--source-tier", choices=["manual", "delegated", "agent"])
    intake.add_argument("--source-verified", action="store_true", default=None)
    intake.add_argument("--url", required=True)
    intake.add_argument("--raw-id", type=lambda v: str(UUID(v)))
    intake.add_argument("--title", required=True)
    intake.add_argument("--source-url")
    intake.add_argument("--note", help="已整理的多行备注，或使用下列分项")
    intake.add_argument("--summary", help="中文事实摘要，至少 8 字")
    intake.add_argument("--evidence", help="中文依据，至少 4 字")
    intake.add_argument("--angle", help="入队必填，中文切入点至少 6 字")
    intake.add_argument("--verify", help="待核实事项")
    intake.add_argument("--article", type=Path)
    intake.add_argument("--due")
    intake.add_argument("--idempotency-key", type=UUID)
    sources = commands(cmd("sources"))
    sources("list")
    sources("create").add_argument("--file", type=Path, required=True)
    update = sources("update")
    update.add_argument("id", type=int)
    update.add_argument("--file", type=Path, required=True)
    collectors = commands(cmd("collectors"))
    collectors("list")
    collectors("node-create").add_argument("--file", type=Path, required=True)
    node_up = collectors("node-update")
    node_up.add_argument("name")
    node_up.add_argument("--file", type=Path, required=True)
    task_save = collectors("task-save")
    task_save.add_argument("id", type=int)
    task_save.add_argument("--file", type=Path, required=True)
    collectors("task-run").add_argument("id", type=int)
    collectors("runs").add_argument("id", type=int)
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
    if c == "policy":
        return (
            call("intake-policy", channel=a.channel)
            if a.channel
            else call("intake-policy")
        )
    if c == "channel":
        if action == "list":
            if not a.brief:
                return call("catalog")
            rows = call("catalog", brief="true")
            # Older servers ignore the query parameter.
            fields = ("channel", "name", "enabled", "production", "available")
            return [
                dict(
                    {k: r[k] for k in fields if k in r},
                    stock=r.get("stock", r.get("rules", {}).get("stock")),
                )
                for r in rows
            ]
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
            include_queued="true" if c == "recommend" and a.include_queued else None,
        )
    if c in ("topic", "material"):
        return call(f"{c}s/{a.id}")
    if c == "queue":
        if action == "review-status":
            return call(f"queue-review/{a.channel}/{a.raw_id}")
        if action == "review":
            return call("queue-review","PUT",dict(channel=a.channel,raw_id=str(a.raw_id),verified=a.verified,evidence=a.evidence_file.read_text(encoding="utf-8")))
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
            for k in (
                "channel",
                "title",
                "url",
                "source_url",
                "note",
                "due",
                "mode",
                "raw_id",
                "source_tier",
                "source_verified",
            )
            if getattr(a, k) is not None
        }
        if any([a.summary, a.evidence, a.angle, a.verify]):
            if a.note:
                raise ValueError("请在 --note 和分项参数中选择一种")
            if not a.summary or not a.evidence or (a.mode == "queue" and not a.angle):
                raise ValueError("需要 --summary 和 --evidence，入队还需要 --angle")
            body["note"] = "\n".join(
                f"{k}：{v.strip()}"
                for k, v in [
                    ("摘要", a.summary),
                    ("依据", a.evidence),
                    ("角度", a.angle),
                    ("待核实", a.verify),
                ]
                if v
            )
        if a.article:
            body["article"] = a.article.read_text(encoding="utf-8")
        key = str(a.idempotency_key or uuid4())
        result = call("intake", "POST", body, request_id=key)
        result["idempotency_key"] = key
        if not a.dry_run:
            if result["result"] == "quota":
                return result
            if result["result"] in ("blocked", "published_or_recorded"):
                raise ValueError(f"不能重复提交 {result}")
            try:
                result["verified"] = (
                    call("topics/" + str(result["id"]))
                    if result.get("state") != "material" and a.mode == "queue"
                    else call(
                        "materials/" + result["raw_id"], channel=a.channel, mode="save"
                    )
                )
            except ValueError as exc:
                ref = result.get("id") or result["raw_id"]
                raise ValueError(
                    f"已收到入库响应 {result['result']}，回读 {ref} 失败，勿重复提交。幂等键 {key}。{exc}"
                ) from None
        return result
    if c == "sources":
        if action == "list":
            return call("sources")
        if action == "create":
            return call("sources", "POST", read_json(a.file))
        return call("sources/" + str(a.id), "PUT", read_json(a.file))
    if c == "collectors":
        if action == "list":
            return call("collectors")
        if action == "node-create":
            return call("collectors/nodes", "POST", read_json(a.file))
        if action == "node-update":
            return call("collectors/nodes/" + str(a.name), "PUT", read_json(a.file))
        if action == "task-save":
            return call("collectors/tasks/" + str(a.id), "PUT", read_json(a.file))
        if action == "task-run":
            return call(f"collectors/tasks/{a.id}/run", "POST", {})
        return call(f"collectors/tasks/{a.id}/runs")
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
