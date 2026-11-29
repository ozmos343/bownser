#!/usr/bin/env python3
"""
CLI entry point for irc-bouncer daemon.
Parses arguments, configures logging, registers signal handlers, and executes the bouncer loop.
"""

import argparse
import asyncio
import logging
import os
import signal
import sys

from bouncer.config import BouncerConfig
from bouncer.daemon import BouncerDaemon


def setup_logging(verbose: bool = False, log_file: str = "logs/bouncer-daemon.log"):
    level = logging.DEBUG if verbose else logging.INFO
    fmt = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    handlers = []

    # Console stream (if available)
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler(sys.stderr))

    # File log handler (for pythonw background daemon and inspection)
    if log_file:
        os.makedirs(os.path.dirname(os.path.abspath(log_file)), exist_ok=True)
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))

    logging.basicConfig(level=level, format=fmt, datefmt="%Y-%m-%d %H:%M:%S", handlers=handlers)


def check_and_write_pid(pid_file: str = "irc-bouncer.pid") -> bool:
    """Check if process is already running. If not, record PID."""
    if os.path.isfile(pid_file):
        try:
            with open(pid_file, "r", encoding="utf-8") as f:
                old_pid = int(f.read().strip())
            # Check if old_pid is active
            if sys.platform == "win32":
                import ctypes
                PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
                handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, old_pid)
                if handle:
                    ctypes.windll.kernel32.CloseHandle(handle)
                    return False
            else:
                os.kill(old_pid, 0)
                return False
        except (ValueError, OSError):
            pass  # Stale pid file

    # Write current PID
    try:
        with open(pid_file, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
    except Exception as exc:
        print(f"Warning: could not write pid file {pid_file}: {exc}")
    return True


def remove_pid(pid_file: str = "irc-bouncer.pid"):
    try:
        if os.path.isfile(pid_file):
            os.remove(pid_file)
    except Exception:
        pass


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Standalone Resilient IRC Bouncer Daemon (irc-bouncer)"
    )
    parser.add_argument(
        "--env-file",
        "-e",
        default=os.environ.get("ENV_FILE", ".env"),
        help="Path to .env configuration file (default: .env)",
    )
    parser.add_argument(
        "--server",
        "-s",
        help="IRC server host (overrides IRC_SERVER)",
    )
    parser.add_argument(
        "--port",
        "-p",
        type=int,
        help="IRC server port (overrides IRC_PORT)",
    )
    parser.add_argument(
        "--nick",
        "-n",
        help="IRC nickname (overrides IRC_NICK)",
    )
    parser.add_argument(
        "--channels",
        "-c",
        help="Comma-separated channels to join (overrides IRC_CHANNELS)",
    )
    parser.add_argument(
        "--api-base",
        help="Base URL for Vercel API (overrides BOUNCER_API_BASE)",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Enable verbose debug logging",
    )
    parser.add_argument(
        "--log-file",
        default="logs/bouncer-daemon.log",
        help="Path to daemon log file (default: logs/bouncer-daemon.log)",
    )
    parser.add_argument(
        "--pid-file",
        default="irc-bouncer.pid",
        help="Path to PID tracking file (default: irc-bouncer.pid)",
    )
    return parser.parse_args()


async def main_async():
    args = parse_args()
    setup_logging(args.verbose, args.log_file)
    logger = logging.getLogger("bouncer.main")

    if not check_and_write_pid(args.pid_file):
        logger.warning("Another instance of irc-bouncer is already running according to %s. Exiting.", args.pid_file)
        sys.exit(0)

    logger.info("Initializing irc-bouncer...")
    config = BouncerConfig.from_env(args.env_file)

    # CLI flag overrides
    if args.server:
        config.irc_server = args.server
    if args.port:
        config.irc_port = args.port
    if args.nick:
        config.irc_nick = args.nick
    if args.channels:
        config.irc_channels = [c.strip() for c in args.channels.split(",") if c.strip()]
    if args.api_base:
        config.bouncer_api_base = args.api_base.rstrip("/")

    logger.info("IRC Server: %s:%d (TLS=%s)", config.irc_server, config.irc_port, config.irc_tls)
    logger.info("Nick: %s | Channels: %s", config.irc_nick, config.irc_channels)
    logger.info("API Base: %s", config.bouncer_api_base)

    daemon = BouncerDaemon(config)

    loop = asyncio.get_running_loop()

    # Graceful shutdown handler
    stop_event = asyncio.Event()

    def handle_signal():
        logger.info("Shutdown signal received.")
        stop_event.set()

    # Register signals across platforms (Windows / POSIX)
    if sys.platform != "win32":
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, handle_signal)
    else:
        # Windows signal handling
        signal.signal(signal.SIGINT, lambda s, f: handle_signal())
        signal.signal(signal.SIGTERM, lambda s, f: handle_signal())

    daemon_task = asyncio.create_task(daemon.start())

    try:
        # Run until stop_event is triggered
        while not stop_event.is_set():
            await asyncio.sleep(0.5)
    except (asyncio.CancelledError, KeyboardInterrupt):
        logger.info("Interrupt received, exiting loop...")
    finally:
        await daemon.stop()
        remove_pid(args.pid_file)


def main():
    try:
        asyncio.run(main_async())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
