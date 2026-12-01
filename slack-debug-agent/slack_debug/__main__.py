import argparse
import asyncio
import ctypes
import logging
import resource
import signal
import sys
from pathlib import Path

from dotenv import load_dotenv
from slack_bolt.adapter.socket_mode.async_handler import AsyncSocketModeHandler
from slack_bolt.async_app import AsyncApp
from slack_sdk.web.async_client import AsyncWebClient

from .app import Manager, safe_error
from .config import Config


def protect_listener():
    if sys.platform == "darwin":
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        return
    if sys.platform != "linux":
        raise ValueError("The listener runtime supports Linux and macOS.")
    # Keep same-UID Codex children from reading Slack tokens via /proc or ptrace.
    # https://man7.org/linux/man-pages/man2/PR_SET_DUMPABLE.2const.html
    prctl = ctypes.CDLL(None, use_errno=True).prctl
    prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    prctl.restype = ctypes.c_int
    if prctl(4, 0, 0, 0, 0) != 0:  # PR_SET_DUMPABLE, SUID_DUMP_DISABLE
        raise OSError(ctypes.get_errno(), "could not protect listener credentials")


async def run(config):
    protect_listener()
    bot = AsyncWebClient(token=config.bot_token, timeout=30)
    user = AsyncWebClient(token=config.user_token, timeout=30)
    bot_auth, user_auth = await asyncio.gather(bot.auth_test(), user.auth_test())
    if (
        bot_auth["team_id"] != user_auth["team_id"]
        or user_auth["user_id"] != config.history_token_owner_id
    ):
        raise ValueError(
            "Bot and user tokens must belong to the same workspace, and SLACK_USER_TOKEN "
            "must belong to SLACK_USER_TOKEN_OWNER_ID."
        )
    manager = Manager(config, bot, user)
    app = AsyncApp(client=bot)

    @app.event("message")
    async def message(event, body):
        await manager.message(event, body.get("event_id"), bot_auth["user_id"])

    @app.event("app_mention")
    async def app_mention(event, body):
        manager.mention(event, body.get("event_id"), bot_auth["user_id"])

    @app.command("/diagnose")
    @app.command("/debrief")
    @app.command("/report")
    async def command(ack, body, respond):
        await ack()
        await manager.command(body, respond)

    @app.action("debug_draft_rca")
    async def draft_rca(ack, body, respond):
        await ack()
        try:
            manager.queue_rca(
                body.get("user", {}).get("id"),
                body.get("channel", {}).get("id"),
                body["actions"][0]["value"],
            )
        except ValueError as error:
            await respond(str(error))

    @app.action("debug_stop")
    async def stop(ack, body, respond):
        await ack()
        try:
            await manager.stop(
                body.get("user", {}).get("id"),
                body.get("channel", {}).get("id"),
                body["actions"][0]["value"],
            )
        except ValueError as error:
            await respond(str(error))

    @app.action("debug_finish")
    async def finish(ack, body, respond):
        await ack()
        try:
            await manager.finish(
                body.get("user", {}).get("id"),
                body.get("channel", {}).get("id"),
                body["actions"][0]["value"],
            )
        except ValueError as error:
            await respond(str(error))

    @app.action("debug_approve")
    @app.action("debug_deny")
    @app.action("debug_other")
    async def action(ack, body):
        await ack()
        await manager.action(body)

    @app.view("debug_approval_feedback")
    async def approval_feedback(ack, body):
        error = manager.approval_feedback(body)
        if error:
            await ack(response_action="errors", errors={"feedback": error})
        else:
            await ack()

    handler = AsyncSocketModeHandler(app, config.app_token)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    try:
        await handler.connect_async()
        await manager.announce_restart()
        await stop.wait()
    finally:
        await manager.close()
        manager.store.close()
        await handler.close_async()


def main():
    parser = argparse.ArgumentParser(description="Private Slack diagnosis listener")
    parser.add_argument(
        "--env-file",
        type=Path,
        help="Load service environment variables from a file (relative to the toolkit root)",
    )
    parser.add_argument(
        "--profile", help="Reuse CODEX_HOME/<name>.config.toml and that home's login and rules"
    )
    parser.add_argument(
        "--check", action="store_true", help="Validate local config without connecting to Slack"
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)
    try:
        root = Path(__file__).resolve().parents[2]
        if args.env_file is not None:
            env_file = (root / args.env_file).resolve()
            if not env_file.is_file():
                raise ValueError(f"Environment file not found: {env_file}")
            if not load_dotenv(env_file, override=True, interpolate=False):
                raise ValueError("Environment file is empty or dotenv loading is disabled.")
        config = Config.load(root, profile=args.profile)
        if args.check:
            print("Local configuration valid; Slack access and live approvals remain unverified.")
        else:
            asyncio.run(run(config))
    except Exception as error:
        parser.exit(1, f"Startup failed: {safe_error(error)}\n")


if __name__ == "__main__":
    main()
