"""Loopback relay for eval/pi_fanout.py on the device: hrns allows plain HTTP only to literal loopback, so the
device forwards 127.0.0.1:PORT to the controller's mock on the LAN. Usage: python3 pi_fanout_relay.py PORT HOST:PORT"""
import asyncio, sys

async def pipe(reader, writer):
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    finally:
        writer.close()

async def main(port, target):
    host, tport = target.rsplit(":", 1)
    async def handle(r, w):
        try:
            ur, uw = await asyncio.open_connection(host, int(tport))
        except OSError:
            w.close(); return
        await asyncio.gather(pipe(r, uw), pipe(ur, w), return_exceptions=True)
    server = await asyncio.start_server(handle, "127.0.0.1", port, backlog=512)
    async with server:
        await server.serve_forever()

asyncio.run(main(int(sys.argv[1]), sys.argv[2]))
