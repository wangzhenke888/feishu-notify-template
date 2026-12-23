"""CLI for validating, rendering and delivering notifications."""

import argparse
import asyncio
import json
import logging
from pathlib import Path

from feishu_notify.client import FeishuClient
from feishu_notify.config import load_settings, read_json_object
from feishu_notify.errors import ConfigError, FeishuClientError
from feishu_notify.idempotency import make_uuid, shanghai_date
from feishu_notify.provider import load_providers
from feishu_notify.targets import load_targets, resolve_target
from feishu_notify.templates import TEMPLATES, render

logger = logging.getLogger(__name__)


def log_event(event: str, **fields: object) -> None:
    logger.info(json.dumps({"event": event, **fields}, ensure_ascii=False))


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(prog="feishu_notify")
    commands = result.add_subparsers(dest="command", required=True)
    commands.add_parser("check-config")
    for name in ("preview", "push"):
        command = commands.add_parser(name)
        command.add_argument("--template", required=True)
        command.add_argument("--target", required=True)
        command.add_argument("--payload-file", type=Path)
        command.add_argument("--biz-key", default="")
        if name == "push":
            command.add_argument("--dry-run", action="store_true")
    return result


async def run(args: argparse.Namespace) -> None:
    settings = load_settings()
    targets = load_targets(settings.config_dir / "targets.json")
    if args.command == "check-config":
        settings.require_credentials()
        for alias in targets:
            resolve_target(targets, alias)
        load_providers(settings.config_dir / "providers.json")
        log_event("config_valid", target_count=len(targets))
        return

    dry_run = args.command == "preview" or args.dry_run
    if not dry_run:
        settings.require_credentials()
    target = resolve_target(targets, args.target)
    if args.template not in TEMPLATES:
        raise ConfigError("Unknown message template")
    day = shanghai_date()
    if args.payload_file is not None:
        payload = read_json_object(args.payload_file, "payload file")
    else:
        providers = load_providers(settings.config_dir / "providers.json")
        provider = providers.get(args.template)
        if provider is None:
            raise ConfigError("No provider configured for template; supply --payload-file")
        payload = await provider.collect(
            {
                "date": day.isoformat(),
                "template": args.template,
                "target": args.target,
                "biz_key": args.biz_key,
                "dry_run": dry_run,
            }
        )
        if not isinstance(payload, dict):
            raise ConfigError("Provider must return a JSON object")

    message = render(args.template, payload)
    uuid = make_uuid(args.template, args.target, args.biz_key, day=day)
    if args.command == "preview":
        print(json.dumps(message.as_dict(), ensure_ascii=False, indent=2, allow_nan=False))
    elif dry_run:
        log_event("dry_run_success", msg_type=message.msg_type, uuid=uuid)
    else:
        async with FeishuClient(settings) as client:
            resolved = await target.resolve_email(client)
            await client.send(
                resolved.receive_id_type,
                resolved.receive_id,
                message.msg_type,
                message.content,
                uuid=uuid,
            )
        log_event("push_success", msg_type=message.msg_type, uuid=uuid)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    # Third-party request/response logging may include URLs or credentials.
    logging.getLogger("httpx").setLevel(logging.CRITICAL)
    logging.getLogger("httpcore").setLevel(logging.CRITICAL)
    args = parser().parse_args(argv)
    try:
        asyncio.run(run(args))
    except FeishuClientError as error:
        log_event(
            "push_failed",
            reason=str(error),
            status_code=error.status_code,
            error_code=error.error_code,
            retryable=error.retryable,
            retry_after=error.retry_after,
        )
        return 1
    except ConfigError as error:
        log_event("config_or_input_error", reason=str(error))
        return 1
    except Exception:
        # Provider extensions may raise exceptions containing private URLs or payloads.
        log_event("unexpected_error", reason="Operation failed; inspect configuration and provider")
        return 1
    return 0
