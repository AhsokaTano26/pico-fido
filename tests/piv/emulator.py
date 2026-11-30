"""Local TCP emulation only. Never opens a USB or PC/SC device."""
import os
from pathlib import Path
import socket
import struct
import subprocess
import tempfile


class Emulator:
    def __init__(self):
        self.directory = tempfile.TemporaryDirectory(prefix="fido-piv-test-")
        self.process = self.connection = self.listener = None

    def start(self):
        default = "build-piv-host/pico_fido_piv_test"
        if not Path(default).exists():
            default = "build-piv-host/pico_fido"
        binary = Path(os.environ.get("PIV_EMULATOR", default)).resolve()
        self.listener = socket.socket()
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind(("127.0.0.1", 35963))
        self.listener.listen(1)
        self.listener.settimeout(15)
        self.log = open(Path(self.directory.name) / "emulator.log", "ab")
        self.process = subprocess.Popen([str(binary)], cwd=self.directory.name,
                                        stdout=self.log, stderr=self.log)
        self.connection, _ = self.listener.accept()
        self.connection.settimeout(15)
        self.listener.close()
        self.listener = None

    def stop(self):
        if self.process:
            self.process.terminate()
            self.process.wait(timeout=10)
            self.process = None
        if self.connection:
            self.connection.close()
            self.connection = None
        if self.listener:
            self.listener.close()
            self.listener = None
        if hasattr(self, "log"):
            self.log.close()

    def close(self):
        self.stop()
        self.directory.cleanup()

    def receive(self, size):
        result = b""
        while len(result) < size:
            chunk = self.connection.recv(size - len(result))
            if not chunk:
                raise RuntimeError("Emulator closed the connection")
            result += chunk
        return result

    def raw(self, command):
        self.connection.sendall(struct.pack("!H", len(command)) + command)
        size, = struct.unpack("!H", self.receive(2))
        response = self.receive(size)
        return response[:-2], int.from_bytes(response[-2:], "big")

    def apdu(self, ins, p1=0, p2=0, data=b"", cla=0, extended=False):
        header = bytes([cla, ins, p1, p2])
        if data:
            command = (header + b"\0" + len(data).to_bytes(2, "big") + data + b"\0\0"
                       if extended or len(data) > 255 else
                       header + bytes([len(data)]) + data + b"\0")
        else:
            command = header + b"\0"
        result, status = self.raw(command)
        while status >> 8 == 0x61:
            more, status = self.raw(bytes([0, 0xC0, 0, 0, status & 255]))
            result += more
        return result, status

    def select(self):
        return self.apdu(0xA4, 4, 0, bytes.fromhex("A000000308000010000100"))

    def presence(self, *events):
        if any(event not in ("approve", "reject", "timeout", "reset") for event in events):
            raise ValueError("Unknown explicit presence fixture")
        with (Path(self.directory.name) / "piv-presence-events").open("a") as file:
            file.write("".join(event + "\n" for event in events))


def tlv(tag, value):
    tag = tag.to_bytes((tag.bit_length() + 7) // 8, "big")
    size = len(value)
    length = (bytes([size]) if size < 128 else b"\x81" + bytes([size]) if size < 256
              else b"\x82" + size.to_bytes(2, "big"))
    return tag + length + value


def untlv(data):
    """Independent BER reader for test assertions."""
    result = {}
    while data:
        tag, data = data[0], data[1:]
        if tag & 31 == 31:
            tag = (tag << 8) | data[0]
            data = data[1:]
        size, data = data[0], data[1:]
        if size & 128:
            n = size & 127
            size, data = int.from_bytes(data[:n], "big"), data[n:]
        if len(data) < size or tag in result:
            raise ValueError("Invalid BER response")
        result[tag], data = data[:size], data[size:]
    return result
