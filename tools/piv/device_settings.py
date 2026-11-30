#!/usr/bin/env python3
"""Read or configure a single Pico Key through an explicitly selected PC/SC reader."""
import argparse
import getpass
import hmac
import json
from pathlib import Path
import re
import secrets
import sys
import warnings

EVENTS = ("idle", "touch", "processing", "success", "failure", "cache", "pairing")
MODES = ("daily", "strict")
PROFILES = ("normal", "quiet", "custom")
STYLES = ("steady", "blink", "breathe")
ALGORITHMS = {"tdes": (3, 24, 8), "aes192": (0x0A, 24, 16), "aes256": (0x0C, 32, 16)}
PIV_AID = bytes.fromhex("A000000308000010000100")
DEFAULTS = bytes([
    1,0,0, 0,0,0,0,0,3,232, 255,255,0,64,2,3,232, 0,0,255,64,0,3,232,
    0,255,0,64,0,3,232, 255,0,0,64,1,0,200, 128,0,255,16,2,5,220,
    0,255,255,64,1,3,32])


class SettingsError(Exception):
    pass


def _keys(value, names):
    if not isinstance(value, dict) or set(value) != set(names):
        raise SettingsError("配置字段缺失或包含未知字段")


def encode_settings(config):
    _keys(config, ("version", "mode", "led_profile", "effects"))
    if (type(config["version"]) is not int or config["version"] != 1 or
            config["mode"] not in MODES or config["led_profile"] not in PROFILES):
        raise SettingsError("不支持的配置版本或模式")
    _keys(config["effects"], EVENTS)
    output = bytearray([1, MODES.index(config["mode"]), PROFILES.index(config["led_profile"])])
    for event in EVENTS:
        effect = config["effects"][event]
        _keys(effect, ("color", "brightness", "style", "period_ms"))
        color = effect["color"]
        brightness, period = effect["brightness"], effect["period_ms"]
        if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            raise SettingsError("颜色必须是 #RRGGBB")
        if (type(brightness) is not int or not 0 <= brightness <= 255 or
                type(period) is not int or not 100 <= period <= 5000 or effect["style"] not in STYLES):
            raise SettingsError("亮度、灯效或周期超出支持范围")
        rgb = bytes.fromhex(color[1:])
        if event in ("touch", "failure") and max(rgb) * brightness < 128:
            raise SettingsError("触摸和失败提示的颜色与亮度组合必须可见")
        output.extend(rgb + bytes([brightness, STYLES.index(effect["style"])]) + period.to_bytes(2, "big"))
    return bytes(output)


def decode_settings(wire):
    if len(wire) != 52 or wire[0] != 1 or wire[1] >= len(MODES) or wire[2] >= len(PROFILES):
        raise SettingsError("设备返回了不支持的设置格式")
    config = {"version": 1, "mode": MODES[wire[1]], "led_profile": PROFILES[wire[2]], "effects": {}}
    for index, event in enumerate(EVENTS):
        effect = wire[3 + index * 7:10 + index * 7]
        if effect[4] >= len(STYLES):
            raise SettingsError("设备返回了无效灯效")
        config["effects"][event] = {"color": "#" + effect[:3].hex().upper(),
            "brightness": effect[3], "style": STYLES[effect[4]],
            "period_ms": int.from_bytes(effect[5:], "big")}
    if encode_settings(config) != wire:
        raise SettingsError("设备设置未通过校验")
    return config


def load_effects(path):
    def unique_fields(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise SettingsError("JSON 包含重复字段")
            result[key] = value
        return result
    try:
        with Path(path).open("r", encoding="utf-8") as file:
            text = file.read(8193)
        if len(text.encode("utf-8")) > 8192:
            raise SettingsError("灯效文件不能超过 8192 字节")
        effects = json.loads(text, object_pairs_hook=unique_fields)
    except (OSError, UnicodeError, ValueError):
        raise SettingsError("无法读取有效的灯效 JSON 文件") from None
    config = decode_settings(DEFAULTS)
    config["effects"] = effects
    encode_settings(config)
    return effects


def read_management_key(path, algorithm, prompt=None):
    try:
        if path:
            with Path(path).open("r", encoding="ascii") as file:
                value = file.read(1025)
        elif prompt:
            value = prompt("PIV 管理密钥（十六进制，输入隐藏）：")
        else:
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                value = getpass.getpass("PIV 管理密钥（十六进制，输入隐藏）：")
        if len(value) > 1024:
            raise ValueError()
        key = bytes.fromhex(value.strip().replace(":", ""))
        if len(key) != ALGORITHMS[algorithm][1]:
            raise ValueError()
        return key
    except (OSError, UnicodeError, ValueError, KeyError, getpass.GetPassWarning, EOFError):
        raise SettingsError("无法安全读取所选算法要求的管理密钥；使用隐藏输入或本地十六进制密钥文件") from None


def exchange(connection, ins, p1=0, p2=0, data=b""):
    if len(data) > 255:
        raise SettingsError("管理命令长度超出范围")
    command = bytes([0, ins, p1, p2]) + (bytes([len(data)]) + data + b"\0" if data else b"\0")
    result = b""
    for _ in range(16):
        try:
            response, sw1, sw2 = connection.transmit(list(command))
            result += bytes(response)
            sw = (sw1 << 8) | sw2
        except Exception:
            raise SettingsError("设备通信失败") from None
        if len(result) > 4096:
            raise SettingsError("设备响应超出范围")
        if sw1 != 0x61:
            return result, sw
        command = bytes([0, 0xC0, 0, 0, sw2])
    raise SettingsError("设备响应链过长")


def _ok(response, operation):
    data, sw = response
    if sw != 0x9000:
        raise SettingsError(f"{operation}失败（SW={sw:04X}）")
    return data


def _select(connection):
    _ok(exchange(connection, 0xA4, 4, 0, PIV_AID), "选择 PIV")


def get_settings(connection):
    _select(connection)
    return decode_settings(_ok(exchange(connection, 0xE0), "读取设置"))


def _management_auth(connection, key, algorithm):
    from cryptography.hazmat.primitives.ciphers import Cipher, modes
    from cryptography.hazmat.primitives.ciphers.algorithms import AES
    from cryptography.hazmat.decrepit.ciphers.algorithms import TripleDES
    try:
        code, length, block = ALGORITHMS[algorithm]
        if len(key) != length:
            raise SettingsError("管理密钥长度与算法不符")
        cipher = Cipher(TripleDES(key) if code == 3 else AES(key), modes.ECB())
    except (KeyError, ValueError):
        raise SettingsError("管理密钥或算法无效") from None
    def value(data, tag):
        if len(data) != block + 4 or data[:4] != bytes([0x7C, block + 2, tag, block]):
            raise SettingsError("设备管理认证响应无效")
        return data[4:]
    encrypted = value(_ok(exchange(connection, 0x87, code, 0x9B, b"\x7c\x02\x80\0"), "管理认证"), 0x80)
    witness = cipher.decryptor().update(encrypted)
    host = secrets.token_bytes(block)
    body = bytes([0x80, block]) + witness + bytes([0x81, block]) + host
    returned = value(_ok(exchange(connection, 0x87, code, 0x9B, bytes([0x7C, len(body)]) + body), "管理认证"), 0x82)
    if not hmac.compare_digest(returned, cipher.encryptor().update(host)):
        raise SettingsError("设备未通过相互认证")


def set_settings(connection, *, key, algorithm="aes256", mode=None, profile=None, effects=None, repair=False):
    _select(connection)
    data, sw = exchange(connection, 0xE0)
    if sw == 0x6581 and repair:
        if mode is None or profile is None:
            raise SettingsError("修复配置必须明确指定模式与灯效配置")
        config = decode_settings(DEFAULTS)
    else:
        config = decode_settings(_ok((data, sw), "读取设置"))
    if mode is not None:
        config["mode"] = mode
    if profile is not None:
        config["led_profile"] = profile
    if effects is not None:
        if profile not in (None, "custom"):
            raise SettingsError("自定义灯效文件须使用 custom 配置")
        config["effects"] = effects
        config["led_profile"] = "custom"
    candidate = encode_settings(config)
    config = decode_settings(candidate)
    _management_auth(connection, key, algorithm)
    _ok(exchange(connection, 0xE0, 1, data=candidate), "写入设置或触摸确认")
    actual = decode_settings(_ok(exchange(connection, 0xE0), "回读设置"))
    if actual != config:
        raise SettingsError("设置写入后回读不一致")
    return actual


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reader", help="完整 PC/SC 读卡器名称")
    parser.add_argument("--list", action="store_true", help="只列出读卡器")
    commands = parser.add_subparsers(dest="command")
    show = commands.add_parser("show", help="只读设置")
    show.add_argument("--effects-only", action="store_true", help="输出可供 --effects 使用的 JSON")
    change = commands.add_parser("set", help="管理密钥认证和新触摸后写入设置")
    change.add_argument("--mode", choices=MODES)
    change.add_argument("--led-profile", choices=PROFILES)
    change.add_argument("--effects", type=Path)
    change.add_argument("--management-key-file", type=Path, help="只含十六进制管理密钥的本地文件")
    change.add_argument("--management-algorithm", choices=tuple(ALGORITHMS), default="aes256")
    change.add_argument("--repair", action="store_true", help="明确修复损坏的设置记录，保留密钥与证书")
    args = parser.parse_args(argv)
    if not args.list and (not args.reader or not args.command):
        parser.error("先用 --list 查看，再指定完整 --reader 和 show/set")
    if args.command == "set" and not (args.mode or args.led_profile or args.effects):
        parser.error("set 至少需要一种设置")
    connection = None
    try:
        from smartcard.System import readers
        available = readers()
        if args.list:
            print("\n".join(str(reader) for reader in available))
            return 0
        matches = [reader for reader in available if str(reader) == args.reader]
        if len(matches) != 1:
            raise SettingsError("读卡器名称未唯一匹配；请用 --list 查看")
        connection = matches[0].createConnection()
        connection.connect()
        if args.command == "show":
            result = get_settings(connection)
            if args.effects_only:
                result = result["effects"]
        else:
            effects = load_effects(args.effects) if args.effects else None
            key = read_management_key(args.management_key_file, args.management_algorithm)
            print("认证后请触摸并松开 Pico Key，最长等待 30 秒。", file=sys.stderr)
            result = set_settings(connection, key=key, algorithm=args.management_algorithm,
                         mode=args.mode, profile=args.led_profile, effects=effects, repair=args.repair)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    except SettingsError as error:
        print(str(error), file=sys.stderr)
        return 1
    except ImportError:
        print("请安装 pyscard 和 cryptography>=43。", file=sys.stderr)
        return 1
    except Exception:
        print("设备操作失败；请检查连接后重试。", file=sys.stderr)
        return 1
    finally:
        if connection is not None:
            try:
                connection.disconnect()
            except Exception:
                pass


if __name__ == "__main__":
    sys.exit(main())
