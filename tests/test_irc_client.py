import asyncio
import base64
import unittest

from bouncer.irc import IrcClient, IrcEvent


class MockIrcServer:
    def __init__(self, port: int = 0):
        self.port = port
        self.server = None
        self.received_lines: list[str] = []
        self.active_writers: list[asyncio.StreamWriter] = []

    async def handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ):
        self.active_writers.append(writer)
        try:
            while not reader.at_eof():
                line = await reader.readline()
                if not line:
                    break
                decoded = line.decode("utf-8").strip()
                self.received_lines.append(decoded)

                if decoded.startswith("CAP REQ :sasl"):
                    writer.write(b":irc.mock CAP * ACK :sasl\r\n")
                    await writer.drain()
                elif decoded.startswith("AUTHENTICATE PLAIN"):
                    writer.write(b"AUTHENTICATE :+\r\n")
                    await writer.drain()
                elif decoded.startswith("AUTHENTICATE "):
                    writer.write(b":irc.mock 903 user :SASL authentication successful\r\n")
                    await writer.drain()
                elif decoded.startswith("CAP END"):
                    writer.write(
                        b":irc.mock 001 test_bot :Welcome to the Mock IRC Network\r\n"
                    )
                    await writer.drain()

        except Exception:
            pass
        finally:
            if writer in self.active_writers:
                self.active_writers.remove(writer)
            writer.close()

    async def start(self):
        self.server = await asyncio.start_server(
            self.handle_client, host="127.0.0.1", port=self.port
        )
        self.port = self.server.sockets[0].getsockname()[1]

    async def stop(self):
        for w in list(self.active_writers):
            w.close()
        self.active_writers.clear()
        if self.server:
            self.server.close()
            await self.server.wait_closed()


class TestIrcClient(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.mock_server = MockIrcServer()
        await self.mock_server.start()

    async def asyncTearDown(self):
        await self.mock_server.stop()

    async def test_irc_connection_sasl_and_join(self):
        events_received = []

        async def on_event(ev: IrcEvent):
            events_received.append(ev)

        client = IrcClient(
            server="127.0.0.1",
            port=self.mock_server.port,
            tls=False,
            nick="test_bot",
            user="test_bot",
            realname="Test Bot",
            channels=["#channel1", "#channel2"],
            sasl_user="test_sasl_user",
            sasl_pass="secret",
            on_event=on_event,
        )

        await client.connect()
        read_task = asyncio.create_task(client.run_read_loop())

        try:
            # Wait for SASL auth, registration, and joins to complete
            for _ in range(40):
                if any(l == "JOIN #channel2" for l in self.mock_server.received_lines):
                    break
                await asyncio.sleep(0.05)

            lines = self.mock_server.received_lines
            self.assertTrue(any(l.startswith("CAP REQ :sasl") for l in lines), f"Lines: {lines}")
            self.assertTrue(any(l.startswith("AUTHENTICATE PLAIN") for l in lines), f"Lines: {lines}")

            expected_b64 = base64.b64encode(b"test_sasl_user\0test_sasl_user\0secret").decode("ascii")
            self.assertTrue(any(l == f"AUTHENTICATE {expected_b64}" for l in lines), f"Lines: {lines}")
            self.assertTrue(any(l.startswith("NICK test_bot") for l in lines), f"Lines: {lines}")
            self.assertTrue(any(l == "JOIN #channel1" for l in lines), f"Lines: {lines}")
            self.assertTrue(any(l == "JOIN #channel2" for l in lines), f"Lines: {lines}")
            self.assertTrue(client.is_registered)

        finally:
            await client.disconnect()
            read_task.cancel()
            try:
                await read_task
            except asyncio.CancelledError:
                pass


if __name__ == "__main__":
    unittest.main()
