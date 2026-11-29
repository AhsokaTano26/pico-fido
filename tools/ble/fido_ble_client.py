#!/usr/bin/env python3
"""Diagnostic standard FIDO BLE client; no browser bridge or virtual HID."""
import argparse
import asyncio
import hashlib
import io
import os
import struct

CONTROL = "f1d0fff1-deaa-ecee-b42f-c9ba7ed623bb"
STATUS = "f1d0fff2-deaa-ecee-b42f-c9ba7ed623bb"
LENGTH = "f1d0fff3-deaa-ecee-b42f-c9ba7ed623bb"
REVISION = "f1d0fff4-deaa-ecee-b42f-c9ba7ed623bb"
SERVICE = "0000fffd-0000-1000-8000-00805f9b34fb"
PING, KEEPALIVE, MSG, CANCEL, ERROR = 0x81, 0x82, 0x83, 0xBE, 0xBF


def fragments(command, payload, packet_size=20):
    if len(payload) > 1024 or not 20 <= packet_size <= 512:
        raise ValueError("Invalid request or control-point size")
    first = payload[:packet_size - 3]
    yield bytes([command]) + struct.pack(">H", len(payload)) + first
    offset = len(first)
    seq = 0
    while offset < len(payload):
        part = payload[offset:offset + packet_size - 1]
        if seq >= 128:
            raise ValueError("Too many fragments")
        yield bytes([seq]) + part
        offset += len(part)
        seq += 1


class Response:
    def __init__(self):
        self.command = None
        self.expected = 0
        self.data = bytearray()
        self.sequence = 0

    def feed(self, packet):
        if not packet:
            raise ValueError("Empty notification")
        if packet[0] & 0x80:
            if self.command is not None or len(packet) < 3:
                raise ValueError("Unexpected initial notification")
            self.command = packet[0]
            self.expected = int.from_bytes(packet[1:3], "big")
            if self.expected > 2048:
                raise ValueError("Oversized notification")
            self.data = bytearray(packet[3:])
            self.sequence = 0
        else:
            if self.command is None or packet[0] != self.sequence:
                raise ValueError("Unexpected continuation notification")
            self.sequence += 1
            self.data.extend(packet[1:])
        if len(self.data) > self.expected:
            raise ValueError("Notification exceeds advertised length")
        if len(self.data) == self.expected:
            result = self.command, bytes(self.data)
            self.command = None
            return result
        return None


class Client:
    def __init__(self, device):
        self.device = device
        self.incoming = asyncio.Queue()
        self.response = Response()
        self.packet_size = 20

    def notify(self, _sender, data):
        try:
            result = self.response.feed(data)
            if result:
                self.incoming.put_nowait(result)
        except ValueError as exc:
            self.incoming.put_nowait(exc)

    async def setup(self):
        self.packet_size = int.from_bytes(await self.device.read_gatt_char(LENGTH), "big")
        await self.device.start_notify(STATUS, self.notify)
        await self.device.write_gatt_char(REVISION, b"\x20", response=True)

    async def exchange(self, command, payload):
        for packet in fragments(command, payload, self.packet_size):
            await self.device.write_gatt_char(CONTROL, packet, response=True)
        deadline = asyncio.get_running_loop().time() + 60
        while True:
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                await self.device.write_gatt_char(CONTROL, bytes([CANCEL, 0, 0]), response=True)
                raise TimeoutError("FIDO BLE response timed out")
            result = await asyncio.wait_for(self.incoming.get(), remaining)
            if isinstance(result, Exception):
                raise result
            response_command, data = result
            if response_command == KEEPALIVE:
                if data == b"\x02":
                    print("Waiting for BOOT: press and release it", flush=True)
                continue
            if response_command == ERROR:
                raise RuntimeError(f"BLE transport error: {data.hex()}")
            if response_command != command:
                raise RuntimeError(f"Unexpected response: {response_command:#x}")
            return data

    async def ctap(self, command, params=None):
        import cbor2
        body = bytes([command]) + (cbor2.dumps(params, canonical=True) if params is not None else b"")
        reply = await self.exchange(MSG, body)
        if not reply or reply[0]:
            raise RuntimeError(f"CTAP error: {reply[:1].hex() or 'empty'}")
        return cbor2.loads(reply[1:]) if len(reply) > 1 else None


def usb_diagnostics(path):
    import cbor2
    import select
    import time
    fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
    def send(cid, command, data):
        frame = (cid + bytes([command]) + struct.pack(">H", len(data)) + data).ljust(64, b"\0")
        os.write(fd, b"\0" + frame)
    def receive(cid, command):
        end = time.monotonic() + 5
        payload = None
        expected = 0
        sequence = 0
        while time.monotonic() < end:
            if not select.select([fd], [], [], max(0, end - time.monotonic()))[0]:
                break
            packet = os.read(fd, 64)
            if packet[:4] != cid:
                continue
            if packet[4] == command:
                expected = int.from_bytes(packet[5:7], "big")
                payload = bytearray(packet[7:])
            elif payload is not None and packet[4] == sequence:
                payload.extend(packet[5:])
                sequence += 1
            if payload is not None and len(payload) >= expected:
                return bytes(payload[:expected])
        raise TimeoutError("USB diagnostic request timed out")
    try:
        nonce = os.urandom(8)
        send(b"\xff" * 4, 0x86, nonce)
        init = receive(b"\xff" * 4, 0x86)
        if init[:8] != nonce:
            raise RuntimeError("USB INIT nonce mismatch")
        cid = init[8:12]
        send(cid, 0x90, b"\x04")
        reply = receive(cid, 0x90)
        if not reply or reply[0]:
            raise RuntimeError("USB GetInfo failed")
        fields = cbor2.loads(reply[1:]).get(0x80, [])
        names = ["ready", "connection", "encrypted_bonded", "subscribed", "pairing_window",
                 "connect_events", "repeat_pairing_events", "encryption_events", "encryption_status", "connect_stage",
                 "pm_enabled", "cpu_min_mhz", "cpu_max_mhz", "auto_light_sleep", "bt_modem_sleep"]
        print(dict(zip(names, fields)))
    finally:
        os.close(fd)


def usb_busy_probe(path):
    import select
    fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
    try:
        frame = (b"\xff" * 4 + b"\x86\x00\x08" + os.urandom(8)).ljust(64, b"\0")
        os.write(fd, b"\0" + frame)
        if not select.select([fd], [], [], 3)[0]:
            raise TimeoutError("No USB BUSY response")
        packet = os.read(fd, 64)
        if packet[:8] != b"\xff\xff\xff\xff\xbf\x00\x01\x06":
            raise RuntimeError("USB did not report channel busy during BLE user presence")
        print("PASS: USB reports channel busy while BLE owns the engine", flush=True)
    finally:
        os.close(fd)


async def register_login(client):
    import cbor2
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    rp = "ble-diagnostic.local"
    challenge = os.urandom(32)
    print("Register a non-resident diagnostic credential; press BOOT on yellow", flush=True)
    credential = await client.ctap(1, {
        1: challenge, 2: {"id": rp, "name": "BLE diagnostic"},
        3: {"id": os.urandom(32), "name": "ble-test"},
        4: [{"type": "public-key", "alg": -7}], 7: {"rk": False, "uv": True},
    })
    auth = credential[2]
    if auth[:32] != hashlib.sha256(rp.encode()).digest() or auth[32] & 0x45 != 0x45:
        raise RuntimeError("Registration lacks expected RP hash / UP / UV / attested key")
    credential_length = int.from_bytes(auth[53:55], "big")
    credential_id = auth[55:55 + credential_length]
    cose = cbor2.CBORDecoder(io.BytesIO(auth[55 + credential_length:])).decode()
    public = ec.EllipticCurvePublicNumbers(
        int.from_bytes(cose[-2], "big"), int.from_bytes(cose[-3], "big"), ec.SECP256R1()
    ).public_key()
    attestation = credential[3]
    if "x5c" in attestation:
        from cryptography import x509
        attestation_key = x509.load_der_x509_certificate(attestation["x5c"][0]).public_key()
    else:
        attestation_key = public
    attestation_key.verify(attestation["sig"], auth + challenge, ec.ECDSA(hashes.SHA256()))
    print("Registration signature verified; UP=true UV=true", flush=True)
    print("Request assertion immediately; one-second confirmation may cover it", flush=True)
    challenge = os.urandom(32)
    assertion = await client.ctap(2, {
        1: rp, 2: challenge,
        3: [{"type": "public-key", "id": credential_id}],
        5: {"up": True, "uv": True},
    })
    auth = assertion[2]
    if auth[:32] != hashlib.sha256(rp.encode()).digest() or auth[32] & 0x05 != 0x05:
        raise RuntimeError("Assertion lacks expected RP hash / UP / UV")
    public.verify(assertion[3], auth + challenge, ec.ECDSA(hashes.SHA256()))
    print("PASS: BLE registration and login signatures verified; UP=true UV=true")


async def main(args):
    if args.command == "usb-status":
        usb_diagnostics(args.hidraw)
        return
    from bleak import BleakClient, BleakScanner
    if args.command == "scan":
        devices = await BleakScanner.discover(timeout=10, return_adv=True)
        for device, adv in devices.values():
            if SERVICE in [uuid.lower() for uuid in adv.service_uuids]:
                print(device.address, adv.local_name or device.name, adv.rssi)
        return
    if not args.address:
        raise SystemExit("--address is required; use scan first")
    async with BleakClient(args.address, pair=True, timeout=30) as device:
        client = Client(device)
        await client.setup()
        if args.command == "ping":
            data = os.urandom(1024)
            if await client.exchange(PING, data) != data:
                raise RuntimeError("PING mismatch")
            print("PASS: 1024-byte PING")
        elif args.command == "info":
            info = await client.ctap(4)
            print("Versions:", info.get(1))
            print("Transports:", info.get(9))
            print("Options:", info.get(4))
            print("UV retries:", await client.ctap(6, {1: 1, 2: 7}))
        elif args.command == "register-login":
            await register_login(client)
        elif args.command in ("cancel", "contention"):
            await device.write_gatt_char(CONTROL, bytes([MSG, 0, 1, 0x0B]), response=True)
            if args.command == "contention":
                while True:
                    command, data = await asyncio.wait_for(client.incoming.get(), 5)
                    if command == KEEPALIVE and data == b"\x02":
                        break
                    if command == MSG:
                        raise RuntimeError("Selection completed before contention probe")
                await asyncio.to_thread(usb_busy_probe, args.hidraw)
            else:
                await asyncio.sleep(0.5)
            await device.write_gatt_char(CONTROL, bytes([CANCEL, 0, 0]), response=True)
            while True:
                command, data = await asyncio.wait_for(client.incoming.get(), 5)
                if command == MSG:
                    if data != b"\x2d":
                        raise RuntimeError(f"Expected KEEPALIVE_CANCEL, got {data.hex()}")
                    print("PASS: cancellation returned CTAP 0x2d")
                    break


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["scan", "ping", "info", "register-login", "cancel", "contention", "usb-status"])
    parser.add_argument("--address", help="BlueZ device address")
    parser.add_argument("--hidraw", default="/dev/hidraw9", help="USB path for usb-status")
    asyncio.run(main(parser.parse_args()))
