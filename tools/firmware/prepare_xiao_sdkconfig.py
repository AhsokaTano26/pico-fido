#!/usr/bin/env python3
"""Derive a standalone XIAO ESP32S3 configuration without changing the base."""
import argparse
from pathlib import Path
import re


def prepare(source: Path, output: Path) -> Path:
    source, output = Path(source), Path(output)
    if source.resolve() == output.resolve():
        raise ValueError('output must differ from the source sdkconfig')
    text = source.read_text()
    if 'CONFIG_IDF_TARGET="esp32s3"' not in text.splitlines():
        raise ValueError('base configuration must target esp32s3')
    values = {
        'ESPTOOLPY_FLASHSIZE': '"8MB"', 'ESPTOOLPY_FLASHMODE': '"dio"',
        'ESPTOOLPY_FLASHFREQ': '"80m"', 'SPIRAM': None,
    }
    for size in (1, 2, 4, 8, 16, 32, 64, 128):
        values[f'ESPTOOLPY_FLASHSIZE_{size}MB'] = 'y' if size == 8 else None
    for mode in ('QIO', 'QOUT', 'DIO', 'DOUT'):
        for prefix in ('ESPTOOLPY_FLASHMODE_', 'FLASHMODE_'):
            values[prefix + mode] = 'y' if mode == 'DIO' else None
    for freq in (20, 40, 80, 120):
        values[f'ESPTOOLPY_FLASHFREQ_{freq}M'] = 'y' if freq == 80 else None
    for name, value in values.items():
        key = f'CONFIG_{name}'
        line = f'{key}={value}' if value is not None else f'# {key} is not set'
        pattern = rf'^(?:{re.escape(key)}=.*|# {re.escape(key)} is not set)$'
        text, count = re.subn(pattern, line, text, flags=re.MULTILINE)
        if not count:
            text = text.rstrip('\n') + '\n' + line + '\n'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(text)
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path('sdkconfig'))
    parser.add_argument('--output', type=Path, default=Path('build-xiao/sdkconfig'))
    args = parser.parse_args()
    print(prepare(args.source, args.output))
