import asyncio
import html
import re
import ssl
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from typing import Any

import httpx
from quart import jsonify
from astrbot.api import logger
from astrbot.api import message_components as Comp
from astrbot.api.event import AstrMessageEvent, MessageChain, filter
from astrbot.api.star import Context, Star, register


PLUGIN_NAME = "astrbot_plugin_vendor_status"
ORIGIN_KEY = "group_origins"
GUID_NAMESPACE = "last_guid"
SNAPSHOT_NAMESPACE = "last_snapshot"
SOURCE_DEFS: dict[str, dict[str, Any]] = {
    "openai": {
        "label": "OpenAI",
        "url": "https://status.openai.com/feed.rss",
        "aliases": {"openai", "oa"},
    },
    "cloudflare": {
        "label": "Cloudflare",
        "url": "https://www.cloudflarestatus.com/history.rss",
        "aliases": {"cloudflare", "cf"},
    },
    "aws": {
        "label": "AWS",
        "url": "https://status.aws.amazon.com/rss/all.rss",
        "aliases": {"aws", "amazon"},
    },
    "claude": {
        "label": "Claude",
        "url": "https://anthropic.statuspage.io/history.rss",
        "aliases": {"claude", "anthropic"},
    },
    "gemini": {
        "label": "Gemini",
        "url": "https://www.google.com/appsstatus/rss/en",
        "aliases": {"gemini", "google"},
        "keywords": {"gemini"},
    },
    "github": {
        "label": "GitHub",
        "url": "https://www.githubstatus.com/history.rss",
        "aliases": {"github", "gh"},
    },
    "vercel": {
        "label": "Vercel",
        "url": "https://www.vercel-status.com/history.rss",
        "aliases": {"vercel"},
    },
    "discord": {
        "label": "Discord",
        "url": "https://discordstatus.com/history.rss",
        "aliases": {"discord"},
    },
    "twilio": {
        "label": "Twilio",
        "url": "https://status.twilio.com/history.rss",
        "aliases": {"twilio"},
    },
    "azure": {
        "label": "Azure",
        "url": "https://status.azure.com/en-us/status/feed/",
        "aliases": {"azure", "microsoft"},
    },
    "digitalocean": {
        "label": "DigitalOcean",
        "url": "https://status.digitalocean.com/history.rss",
        "aliases": {"digitalocean", "do"},
    },
    "netlify": {
        "label": "Netlify",
        "url": "https://www.netlifystatus.com/history.rss",
        "aliases": {"netlify"},
    },
}

SEVERITY_LEVELS = {
    "info": 0,
    "notice": 1,
    "warning": 2,
    "critical": 3,
}
PUSH_POLICIES = {"auto", "info", "notice", "warning", "critical"}


@register(PLUGIN_NAME, "Jun", "大厂服务可用性订阅", "0.7.0")
class VendorStatusPlugin(Star):
    def __init__(self, context: Context, config: dict[str, Any] | None = None):
        super().__init__(context)
        self.config = config or {}
        self._poll_task: asyncio.Task | None = None
        self.context.register_web_api(
            f"/{PLUGIN_NAME}/test-rss",
            self.page_test_rss,
            ["GET"],
            "Test RSS sources",
        )
        self.context.register_web_api(
            f"/{PLUGIN_NAME}/push-targets",
            self.page_push_targets,
            ["GET"],
            "Preview push targets",
        )
        self.context.register_web_api(
            f"/{PLUGIN_NAME}/manual-push",
            self.page_manual_push,
            ["POST"],
            "Trigger manual push",
        )

    async def initialize(self):
        logger.info("大厂状态订阅插件已初始化。")
        self._poll_task = asyncio.create_task(self._poll_loop())

    async def terminate(self):
        if self._poll_task:
            self._poll_task.cancel()
            try:
                await self._poll_task
            except asyncio.CancelledError:
                pass

    @filter.command("可用性")
    async def availability(self, event: AstrMessageEvent):
        """查询指定厂商或全部内置厂商的最新可用性信息。"""
        source_id = self._resolve_source_from_text(event.message_str)
        yield event.plain_result(await self._build_report_for_request(event, source_id))

    @filter.command("openai可用性")
    async def openai_status(self, event: AstrMessageEvent):
        """查询 OpenAI 最新可用性信息。"""
        yield event.plain_result(await self._build_report_for_request(event, "openai"))

    @filter.command("cf可用性")
    async def cloudflare_status(self, event: AstrMessageEvent):
        """查询 Cloudflare 最新可用性信息。"""
        yield event.plain_result(await self._build_report_for_request(event, "cloudflare"))

    @filter.command("aws可用性")
    async def aws_status(self, event: AstrMessageEvent):
        """查询 AWS 最新可用性信息。"""
        yield event.plain_result(await self._build_report_for_request(event, "aws"))

    @filter.command("claude可用性")
    async def claude_status(self, event: AstrMessageEvent):
        """查询 Claude 最新可用性信息。"""
        yield event.plain_result(await self._build_report_for_request(event, "claude"))

    @filter.command("gemini可用性")
    async def gemini_status(self, event: AstrMessageEvent):
        """查询 Gemini 最新可用性信息。"""
        yield event.plain_result(await self._build_report_for_request(event, "gemini"))

    @filter.command("github可用性")
    async def github_status(self, event: AstrMessageEvent):
        """查询 GitHub 最新可用性信息。"""
        yield event.plain_result(await self._build_report_for_request(event, "github"))

    @filter.command("vercel可用性")
    async def vercel_status(self, event: AstrMessageEvent):
        """查询 Vercel 最新可用性信息。"""
        yield event.plain_result(await self._build_report_for_request(event, "vercel"))

    @filter.command("discord可用性")
    async def discord_status(self, event: AstrMessageEvent):
        """查询 Discord 最新可用性信息。"""
        yield event.plain_result(await self._build_report_for_request(event, "discord"))

    @filter.command("twilio可用性")
    async def twilio_status(self, event: AstrMessageEvent):
        """查询 Twilio 最新可用性信息。"""
        yield event.plain_result(await self._build_report_for_request(event, "twilio"))

    @filter.command("azure可用性")
    async def azure_status(self, event: AstrMessageEvent):
        """查询 Azure 最新可用性信息。"""
        yield event.plain_result(await self._build_report_for_request(event, "azure"))

    @filter.command("do可用性")
    async def digitalocean_status(self, event: AstrMessageEvent):
        """查询 DigitalOcean 最新可用性信息。"""
        yield event.plain_result(await self._build_report_for_request(event, "digitalocean"))

    @filter.command("netlify可用性")
    async def netlify_status(self, event: AstrMessageEvent):
        """查询 Netlify 最新可用性信息。"""
        yield event.plain_result(await self._build_report_for_request(event, "netlify"))

    @filter.command("大厂服务可用性订阅_主动发送测试")
    async def vendor_status_push_test(self, event: AstrMessageEvent):
        """仅允许群主触发一次主动发送链路测试。"""
        group_id = self._safe_group_id(event)
        sender_id = self._safe_sender_id(event)
        sender_role = self._sender_role(event)
        logger.info(
            "[被动发送测试] 收到命令，group_id=%s sender_id=%s role=%s",
            group_id or "-",
            sender_id or "-",
            sender_role,
        )

        if not group_id:
            logger.info("[被动发送测试] 当前不是群聊，拒绝执行。")
            yield event.plain_result("该命令只能在群聊中使用。")
            return

        if sender_role != "owner":
            logger.info("[被动发送测试] 非群主触发，拒绝执行。role=%s", sender_role)
            yield event.plain_result("只有群主可以执行这条测试命令。")
            return

        await self._remember_group_origin_if_needed(event)
        result = await self._run_manual_push(trigger="被动命令测试", source_origin=event.unified_msg_origin)
        yield event.plain_result(result["message"])

    async def _build_report_for_request(self, event: AstrMessageEvent, source_id: str | None) -> str:
        logger.info(
            "[被动查询] group_id=%s sender_id=%s source=%s",
            self._safe_group_id(event) or "-",
            self._safe_sender_id(event) or "-",
            source_id or "all",
        )
        await self._remember_group_origin_if_needed(event)

        if source_id:
            return await self._build_single_report(source_id, event.unified_msg_origin)

        reports = []
        for enabled_source in self._enabled_sources:
            reports.append(await self._build_single_report(enabled_source, event.unified_msg_origin))
        return "\n\n".join(reports) if reports else self._help_text()

    async def _poll_loop(self):
        await asyncio.sleep(8)
        while True:
            try:
                await self._push_updates()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.exception("状态订阅轮询失败: %s", exc)
            await asyncio.sleep(self._poll_interval_seconds)

    async def _push_updates(self):
        targets = await self._collect_push_targets(log_prefix="[定时主动推送]")
        if not targets:
            logger.info("[定时主动推送] 当前没有可推送目标群。")
            return

        for source_id in self._active_push_sources:
            items = await self._fetch_feed_items(source_id)
            if not items:
                continue

            latest_guid = items[0]["guid"]
            guid_key = f"{GUID_NAMESPACE}:{source_id}"
            last_guid = await self._get_data(guid_key, "")
            if latest_guid == last_guid:
                continue

            snapshot_key = f"{SNAPSHOT_NAMESPACE}:{source_id}"
            previous_snapshot = await self._get_data(snapshot_key, {})
            current_snapshot = self._build_push_snapshot(items)
            should_push, reason = self._should_push_update(previous_snapshot, current_snapshot)
            if not should_push:
                logger.info(
                    "%s RSS 有更新，但当前策略 %s 判定无需主动推送：%s",
                    source_id,
                    self._push_policy,
                    reason,
                )
                await self._set_data(guid_key, latest_guid)
                await self._set_data(snapshot_key, current_snapshot)
                continue

            delivered = 0
            for target in targets:
                try:
                    report = await self._build_single_report(source_id, target["origin"])
                    await self.context.send_message(target["origin"], self._plain_message_chain(report))
                    delivered += 1
                except Exception as exc:
                    logger.exception("主动推送 %s 状态到群 %s 失败: %s", source_id, target["group_id"], exc)

            if delivered > 0:
                await self._set_data(guid_key, latest_guid)
                await self._set_data(snapshot_key, current_snapshot)
                logger.info("%s 状态更新已推送到 %s 个白名单群。", source_id, delivered)
            else:
                await self._set_data(snapshot_key, current_snapshot)

    async def _build_single_report(self, source_id: str, origin: str) -> str:
        source = SOURCE_DEFS.get(source_id)
        if not source:
            return self._help_text()

        items = await self._fetch_feed_items(source_id)
        if not items:
            return f"{source['label']} 暂时没有获取到可用的状态条目。"

        summary = self._build_english_summary(source["label"], source["url"], items)
        translated = await self._translate_summary(source["label"], summary, origin)
        return translated.strip()

    async def _translate_summary(self, source_label: str, summary: str, origin: str) -> str:
        provider_id = await self._resolve_provider_id(origin)
        if not provider_id:
            return self._fallback_chinese_summary(summary)

        prompt = (
            f"你是一个状态播报助手。请把下面的 {source_label} 状态 RSS 摘要整理成简洁、自然、准确的中文。\n"
            "要求：\n"
            "1. 保留厂商、事故标题、状态、时间、受影响组件。\n"
            "2. 如果存在未恢复、排查中、监控中或计划维护，优先提示风险。\n"
            "3. 输出适合 QQ 消息，使用清晰分段，不要输出 Markdown 表格。\n"
            "4. 不要编造 RSS 中不存在的信息。\n\n"
            f"{summary}"
        )

        try:
            llm_resp = await self.context.llm_generate(
                chat_provider_id=provider_id,
                prompt=prompt,
            )
            text = getattr(llm_resp, "completion_text", "") or getattr(llm_resp, "text", "")
            if text:
                return text
        except Exception as exc:
            logger.exception("调用 AstrBot LLM 翻译 %s 状态失败: %s", source_label, exc)

        return self._fallback_chinese_summary(summary)

    async def _resolve_provider_id(self, origin: str) -> str:
        configured = str(self.config.get("provider_id", "")).strip()
        if configured:
            return configured

        get_provider = getattr(self.context, "get_current_chat_provider_id", None)
        if not callable(get_provider):
            return ""

        try:
            provider_id = await get_provider(umo=origin)
            if provider_id:
                return provider_id
        except Exception as exc:
            logger.warning("读取当前会话 provider_id 失败: %s", exc)
        return ""

    async def _remember_group_origin_if_needed(self, event: AstrMessageEvent):
        group_id = self._safe_group_id(event)
        if not group_id:
            logger.info("[origin记录] 当前不是群聊，跳过 unified_msg_origin 记录。")
            return

        if group_id not in self._whitelist_group_ids:
            logger.info("[origin记录] 群 %s 不在白名单内，跳过 unified_msg_origin 记录。", group_id)
            return

        origins = await self._get_data(ORIGIN_KEY, {})
        if origins.get(group_id) == event.unified_msg_origin:
            logger.info("[origin记录] 群 %s 的 unified_msg_origin 已存在，无需更新。", group_id)
            return

        origins[group_id] = event.unified_msg_origin
        await self._set_data(ORIGIN_KEY, origins)
        logger.info("[origin记录] 已记录白名单群 %s 的 unified_msg_origin。", group_id)

    async def _fetch_feed_items(self, source_id: str) -> list[dict[str, str]]:
        source = SOURCE_DEFS[source_id]
        xml_text = await self._download_feed(source["url"])
        root = ET.fromstring(xml_text)
        channel = root.find("channel")
        if channel is None:
            return []

        items: list[dict[str, str]] = []
        for node in channel.findall("item"):
            title = self._get_xml_text(node, "title")
            guid = self._get_xml_text(node, "guid") or self._get_xml_text(node, "link") or title
            pub_date = self._format_pub_date(self._get_xml_text(node, "pubDate"))
            raw_desc = self._get_xml_text(node, "description")
            parsed = self._parse_description(raw_desc)
            item = {
                "title": title,
                "guid": guid,
                "pub_date": pub_date,
                "status": parsed["status"],
                "severity": self._classify_severity(title, parsed["status"], parsed["summary"]),
                "affected": parsed["affected"],
                "summary": parsed["summary"],
            }
            if self._matches_keywords(source, item):
                items.append(item)
            if len(items) >= self._history_items:
                break
        return items

    async def _download_feed(self, url: str) -> str:
        async with self._build_http_client(timeout=25) as client:
            try:
                response = await client.get(url)
                response.raise_for_status()
                return response.text
            except httpx.ConnectError as exc:
                if "CERTIFICATE_VERIFY_FAILED" not in str(exc):
                    raise
                logger.warning("抓取 RSS 时证书校验失败，降级为跳过 TLS 校验: %s", url)
                insecure = await self._download_feed_insecure(url, timeout=25)
                insecure.raise_for_status()
                return insecure.text
            except httpx.HTTPError as exc:
                if isinstance(exc.__cause__, ssl.SSLError):
                    logger.warning("抓取 RSS 时遇到 TLS 错误，降级为跳过校验: %s", url)
                    insecure = await self._download_feed_insecure(url, timeout=25)
                    insecure.raise_for_status()
                    return insecure.text
                raise

    async def _download_feed_insecure(self, url: str, timeout: int) -> httpx.Response:
        async with self._build_http_client(timeout=timeout, verify=False) as client:
            return await client.get(url)

    def _build_http_client(self, timeout: int, verify: bool | None = None) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=True,
            verify=self._verify_ssl if verify is None else verify,
            proxy=self._proxy_url or None,
        )

    async def page_test_rss(self):
        results = []
        for source_id in self._enabled_sources:
            source = SOURCE_DEFS[source_id]
            result = {
                "source_id": source_id,
                "label": source["label"],
                "url": source["url"],
                "ok": False,
                "status_code": None,
                "detail": "",
            }
            try:
                async with self._build_http_client(timeout=self._test_timeout_seconds) as client:
                    response = await client.get(source["url"])
                result["status_code"] = response.status_code
                result["ok"] = response.status_code == 200
                result["detail"] = "OK" if result["ok"] else f"HTTP {response.status_code}"
            except Exception as exc:
                result["detail"] = str(exc)
            results.append(result)

        all_ok = all(item["ok"] for item in results) if results else False
        return jsonify(
            {
                "ok": all_ok,
                "proxy_url": self._proxy_url,
                "verify_ssl": self._verify_ssl,
                "results": results,
            }
        )

    async def page_push_targets(self):
        origins = await self._get_data(ORIGIN_KEY, {})
        whitelist = sorted(self._whitelist_group_ids)
        groups = []
        for group_id in whitelist:
            origin = origins.get(group_id, "")
            groups.append(
                {
                    "group_id": group_id,
                    "has_origin": bool(origin),
                    "origin": origin,
                    "eligible": bool(origin),
                }
            )

        return jsonify(
            {
                "push_policy": self._push_policy,
                "enabled_sources": self._enabled_sources,
                "active_push_sources": self._active_push_sources,
                "whitelist_group_ids": whitelist,
                "groups": groups,
                "rule": "主动推送目标 = 白名单群号 且 已记录 unified_msg_origin 的群",
            }
        )

    async def page_manual_push(self):
        result = await self._run_manual_push(trigger="插件页面按钮测试")
        return jsonify(result)

    async def _run_manual_push(self, trigger: str, source_origin: str = "") -> dict[str, Any]:
        logger.info("[%s] 开始执行主动发送测试链路。", trigger)
        targets = await self._collect_push_targets(log_prefix=f"[{trigger}]")
        if not targets:
            message = "没有可主动推送的目标群。请先确认白名单群号，并让机器人在目标群至少执行过一次可用性命令。"
            logger.info("[%s] %s", trigger, message)
            return {"ok": False, "message": message, "targets": [], "sent": [], "failed": []}

        if not self._active_push_sources:
            message = "当前没有开启主动推送的状态源。"
            logger.info("[%s] %s", trigger, message)
            return {"ok": False, "message": message, "targets": targets, "sent": [], "failed": []}

        sent = []
        failed = []
        source_id = self._active_push_sources[0]
        logger.info("[%s] 使用测试源 %s。", trigger, source_id)
        for target in targets:
            try:
                report = await self._build_single_report(source_id, source_origin or target["origin"])
                message = (
                    "[主动发送测试]\n"
                    f"目标群：{target['group_id']}\n"
                    f"来源：{SOURCE_DEFS[source_id]['label']}\n\n"
                    f"{report}"
                )
                await self.context.send_message(target["origin"], self._plain_message_chain(message))
                sent.append({"group_id": target["group_id"], "source_id": source_id})
                logger.info("[%s] 已发送到群 %s。", trigger, target["group_id"])
            except Exception as exc:
                failed.append({"group_id": target["group_id"], "error": str(exc)})
                logger.exception("[%s] 发送到群 %s 失败: %s", trigger, target["group_id"], exc)

        result_message = f"主动发送测试已执行。成功 {len(sent)} 个，失败 {len(failed)} 个。"
        logger.info("[%s] %s", trigger, result_message)
        return {
            "ok": len(sent) > 0,
            "message": result_message,
            "policy": self._push_policy,
            "source_id": source_id,
            "sent": sent,
            "failed": failed,
            "targets": targets,
        }

    async def _collect_push_targets(self, log_prefix: str) -> list[dict[str, str]]:
        origins = await self._get_data(ORIGIN_KEY, {})
        whitelist = sorted(self._whitelist_group_ids)
        if not whitelist:
            logger.info("%s 白名单为空，无法主动推送。", log_prefix)
            return []

        targets: list[dict[str, str]] = []
        for group_id in whitelist:
            origin = origins.get(group_id, "")
            if not origin:
                logger.info("%s 群 %s 在白名单中，但尚未记录 unified_msg_origin。", log_prefix, group_id)
                continue
            targets.append({"group_id": group_id, "origin": origin})

        for source_id in self._enabled_sources:
            enabled = bool(self.config.get(f"push_{source_id}_enabled", True))
            logger.info(
                "%s 源 %s 主动推送开关=%s",
                log_prefix,
                source_id,
                "开启" if enabled else "关闭",
            )

        return targets

    def _matches_keywords(self, source: dict[str, Any], item: dict[str, str]) -> bool:
        keywords = source.get("keywords")
        if not keywords:
            return True

        haystack = " ".join(
            [item["title"], item["status"], item["affected"], item["summary"]]
        ).lower()
        return any(keyword.lower() in haystack for keyword in keywords)

    def _build_english_summary(self, source_label: str, source_url: str, items: list[dict[str, str]]) -> str:
        lines = [f"Vendor: {source_label}", f"Feed: {source_url}", "Latest status items:"]
        for index, item in enumerate(items, start=1):
            lines.append(f"{index}. Title: {item['title']}")
            lines.append(f"   Time: {item['pub_date'] or 'Unknown'}")
            lines.append(f"   Status: {item['status'] or 'Unknown'}")
            lines.append(f"   Severity: {self._severity_name(item['severity'])}")
            if item["affected"]:
                lines.append(f"   Affected components: {item['affected']}")
            if item["summary"]:
                lines.append(f"   Summary: {item['summary']}")
        return "\n".join(lines)

    def _fallback_chinese_summary(self, summary: str) -> str:
        text = summary
        replacements = {
            "Vendor:": "厂商：",
            "Feed:": "订阅源：",
            "Latest status items:": "最新状态条目：",
            "Title:": "标题：",
            "Time:": "时间：",
            "Status:": "状态：",
            "Severity:": "级别：",
            "Affected components:": "受影响组件：",
            "Summary:": "摘要：",
            "Resolved": "已恢复",
            "Identified": "已定位",
            "Investigating": "排查中",
            "Monitoring": "观察中",
            "Scheduled": "计划维护",
            "Completed": "已完成",
            "Service disruption": "服务异常",
            "Unknown": "未知",
        }
        for old, new in replacements.items():
            text = text.replace(old, new)
        return text

    def _parse_description(self, raw_desc: str) -> dict[str, str]:
        decoded = html.unescape(raw_desc or "")
        status = ""

        match = re.search(r"<b>\s*Status:\s*(.*?)\s*</b>", decoded, re.IGNORECASE | re.DOTALL)
        if match:
            status = html.unescape(match.group(1).strip())
        else:
            match = re.search(r"<strong>\s*([A-Za-z][A-Za-z ]{1,40})\s*</strong>\s*-", decoded, re.IGNORECASE)
            if match:
                status = html.unescape(match.group(1).strip())

        affected = ", ".join(
            html.unescape(value.strip())
            for value in re.findall(r"<li>(.*?)</li>", decoded, re.IGNORECASE | re.DOTALL)
            if value.strip()
        )

        cleaned = decoded
        replacements = [
            (r"<br\s*/?>", "\n"),
            (r"</p>", "\n"),
            (r"<p[^>]*>", ""),
            (r"</li>", "\n"),
            (r"<li>", "- "),
        ]
        for pattern, value in replacements:
            cleaned = re.sub(pattern, value, cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"<[^>]+>", "", cleaned)
        cleaned = html.unescape(cleaned)
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
        summary_lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
        summary = "\n".join(summary_lines[:8])
        return {"status": status, "affected": affected, "summary": summary}

    def _classify_severity(self, title: str, status: str, summary: str) -> int:
        haystack = " ".join([title, status, summary]).lower()

        if any(keyword in haystack for keyword in ["resolved", "operational", "completed", "recovered"]):
            return SEVERITY_LEVELS["info"]
        if any(keyword in haystack for keyword in ["scheduled", "maintenance", "monitoring"]):
            return SEVERITY_LEVELS["notice"]
        if any(
            keyword in haystack
            for keyword in [
                "investigating",
                "identified",
                "degraded",
                "elevated",
                "delay",
                "partial outage",
                "service disruption",
                "increased error",
            ]
        ):
            return SEVERITY_LEVELS["warning"]
        if any(
            keyword in haystack
            for keyword in [
                "major outage",
                "outage",
                "down",
                "unavailable",
                "critical",
                "unable to",
            ]
        ):
            return SEVERITY_LEVELS["critical"]
        return SEVERITY_LEVELS["notice"]

    def _highest_severity(self, items: list[dict[str, Any]]) -> int:
        if not items:
            return SEVERITY_LEVELS["info"]
        return max(int(item.get("severity", SEVERITY_LEVELS["notice"])) for item in items)

    def _build_push_snapshot(self, items: list[dict[str, Any]]) -> dict[str, Any]:
        latest = items[0] if items else {}
        latest_severity = int(latest.get("severity", SEVERITY_LEVELS["info"])) if latest else SEVERITY_LEVELS["info"]
        return {
            "latest_guid": latest.get("guid", ""),
            "latest_status": latest.get("status", ""),
            "latest_title": latest.get("title", ""),
            "latest_severity": latest_severity,
            "highest_severity": self._highest_severity(items),
            "is_green": self._is_green_severity(latest_severity),
        }

    def _should_push_update(
        self, previous_snapshot: dict[str, Any] | None, current_snapshot: dict[str, Any]
    ) -> tuple[bool, str]:
        policy = self._push_policy
        if policy != "auto":
            highest_severity = int(current_snapshot.get("highest_severity", SEVERITY_LEVELS["info"]))
            threshold = SEVERITY_LEVELS.get(policy, SEVERITY_LEVELS["warning"])
            if highest_severity >= threshold:
                return True, f"最高级别 {self._severity_name(highest_severity)} 达到阈值"
            return False, f"最高级别 {self._severity_name(highest_severity)} 低于阈值"

        previous = previous_snapshot or {}
        current_latest = int(current_snapshot.get("latest_severity", SEVERITY_LEVELS["info"]))
        previous_latest = int(previous.get("latest_severity", SEVERITY_LEVELS["info"]))
        current_green = bool(current_snapshot.get("is_green", True))
        previous_green = bool(previous.get("is_green", True))

        if not previous:
            if current_green:
                return False, "首次记录且当前为绿色状态"
            return True, "首次记录且当前为非绿色状态"

        if previous_green and current_green:
            return False, "绿色到绿色，不推送"
        if previous_green and not current_green:
            return True, "绿色升级为非绿色状态"
        if not previous_green and current_green:
            return True, "非绿色恢复为绿色状态"
        if current_latest != previous_latest:
            direction = "降级" if current_latest < previous_latest else "升级"
            return True, f"非绿色状态级别发生{direction}"

        previous_status = str(previous.get("latest_status", "")).strip().lower()
        current_status = str(current_snapshot.get("latest_status", "")).strip().lower()
        previous_title = str(previous.get("latest_title", "")).strip().lower()
        current_title = str(current_snapshot.get("latest_title", "")).strip().lower()
        if previous_status != current_status or previous_title != current_title:
            return True, "非绿色状态内容发生变化"
        return False, "非绿色状态无实质变化"

    def _is_green_severity(self, severity: int) -> bool:
        return severity <= SEVERITY_LEVELS["info"]

    def _severity_name(self, level: int) -> str:
        for name, value in SEVERITY_LEVELS.items():
            if value == level:
                return name
        return "notice"

    def _resolve_source_from_text(self, text: str) -> str | None:
        tokens = [token.strip().lower() for token in re.split(r"[\s/]+", text or "") if token.strip()]
        for token in tokens:
            for source_id, source in SOURCE_DEFS.items():
                if token == source_id or token in source["aliases"]:
                    return source_id
        return None

    def _format_pub_date(self, raw_date: str) -> str:
        if not raw_date:
            return ""
        try:
            dt = parsedate_to_datetime(raw_date)
            return dt.astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
        except Exception:
            return raw_date

    def _get_xml_text(self, node: ET.Element, tag: str) -> str:
        child = node.find(tag)
        return child.text.strip() if child is not None and child.text else ""

    def _safe_group_id(self, event: AstrMessageEvent) -> str:
        getter = getattr(event, "get_group_id", None)
        if not callable(getter):
            return ""
        try:
            group_id = getter()
            return str(group_id).strip() if group_id else ""
        except Exception:
            return ""

    def _safe_sender_id(self, event: AstrMessageEvent) -> str:
        getter = getattr(event, "get_sender_id", None)
        if callable(getter):
            try:
                sender_id = getter()
                return str(sender_id).strip() if sender_id else ""
            except Exception:
                pass

        for attr in ("sender_id", "user_id"):
            value = getattr(event, attr, "")
            if value:
                return str(value).strip()
        return ""

    def _sender_role(self, event: AstrMessageEvent) -> str:
        getter = getattr(event, "get_sender_role", None)
        if callable(getter):
            try:
                role = str(getter() or "").strip().lower()
                if role:
                    return role
            except Exception:
                pass

        candidates = []
        for attr in ("message_obj", "raw_message", "message_event", "_event"):
            value = getattr(event, attr, None)
            if value is not None:
                candidates.append(value)

        for candidate in candidates:
            role = self._extract_role(candidate)
            if role:
                return role
        return "unknown"

    def _extract_role(self, candidate: Any) -> str:
        if isinstance(candidate, dict):
            sender = candidate.get("sender")
            if isinstance(sender, dict):
                role = str(sender.get("role", "")).strip().lower()
                if role:
                    return role
            role = str(candidate.get("role", "")).strip().lower()
            if role:
                return role

        for attr in ("sender", "raw_message", "__dict__"):
            value = getattr(candidate, attr, None)
            if isinstance(value, dict):
                role = self._extract_role(value)
                if role:
                    return role
            elif value is not None and attr != "__dict__":
                role = self._extract_role(value)
                if role:
                    return role

        role = str(getattr(candidate, "role", "")).strip().lower()
        return role

    async def _get_data(self, key: str, default: Any) -> Any:
        try:
            value = await self.get_kv_data(key, default)
            return default if value is None else value
        except Exception:
            return default

    async def _set_data(self, key: str, value: Any):
        await self.put_kv_data(key, value)

    def _help_text(self) -> str:
        enabled = "、".join(SOURCE_DEFS[source]["label"] for source in self._enabled_sources)
        return (
            "用法：/可用性 [openai|cloudflare|aws|claude|gemini|github|vercel|discord|twilio|azure|digitalocean|netlify]\n"
            "也支持 /openai可用性 /cf可用性 /aws可用性 /claude可用性 /gemini可用性 /github可用性 /vercel可用性 /discord可用性 /twilio可用性 /azure可用性 /do可用性 /netlify可用性\n"
            f"当前启用源：{enabled}"
        )

    def _plain_message_chain(self, text: str) -> MessageChain:
        return MessageChain().message(text)

    @property
    def _enabled_sources(self) -> list[str]:
        raw = self.config.get(
            "enabled_sources",
            "openai,cloudflare,aws,claude,gemini,github,vercel,discord,twilio,azure,digitalocean,netlify",
        )
        values = re.split(r"[\s,]+", str(raw).strip()) if not isinstance(raw, list) else raw
        enabled = []
        for value in values:
            key = str(value).strip().lower()
            if key in SOURCE_DEFS and key not in enabled:
                enabled.append(key)
        return enabled or ["openai"]

    @property
    def _active_push_sources(self) -> list[str]:
        return [
            source_id
            for source_id in self._enabled_sources
            if bool(self.config.get(f"push_{source_id}_enabled", True))
        ]

    @property
    def _proxy_url(self) -> str:
        return str(self.config.get("http_proxy", "") or self.config.get("proxy_url", "")).strip()

    @property
    def _verify_ssl(self) -> bool:
        return bool(self.config.get("verify_ssl", True))

    @property
    def _test_timeout_seconds(self) -> int:
        try:
            value = int(self.config.get("test_timeout_seconds", 15))
            return min(max(value, 3), 60)
        except Exception:
            return 15

    @property
    def _push_policy(self) -> str:
        raw = str(self.config.get("push_severity_threshold", "auto")).strip().lower()
        return raw if raw in PUSH_POLICIES else "auto"

    @property
    def _whitelist_group_ids(self) -> set[str]:
        raw = self.config.get("whitelist_group_ids", "")
        values = raw if isinstance(raw, list) else re.split(r"[\s,]+", str(raw).strip())
        return {str(value).strip() for value in values if str(value).strip()}

    @property
    def _history_items(self) -> int:
        try:
            value = int(self.config.get("history_items", 3))
            return min(max(value, 1), 10)
        except Exception:
            return 3

    @property
    def _poll_interval_seconds(self) -> int:
        try:
            value = int(self.config.get("poll_interval_minutes", 30))
            return min(max(value, 1), 1440) * 60
        except Exception:
            return 30 * 60
