#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""بيفكّ ضغط ملف units.bin.q (صيغة الأصوات الممتازة) ويرجّعه units.bin عادي.

بايثون القياسي بس، من غير أي مكتبة خارجية: الملف عبارة عن رأس FSUQ0003،
وبعده رأس الملف الأصلي، وعدد المجموعات وعدد الصفوف الزيادة، وجداول كودات لكل
مجموعة (256 مدخل لكل جدول)، وبعدهم الحقول الثابتة عمود-عمود، وأخيرًا الكودات
مجموعة-مجموعة. الفك كله نسخ بايتات، مفيش أي حساب أرقام.
"""

import struct
import sys

MAGIC = b"FSUQ0003"


def unpack(data):
    if data[:8] != MAGIC:
        raise ValueError("الملف ده مش units.bin.q")
    nu, nutt, jd, nc, sr = struct.unpack_from("<IIIII", data, 8)
    D = jd + 1
    rec = 16 + nc + 2 * D
    head_end = 28 + 4 * jd + 20 * nutt + (nu + 7) // 8
    header = data[8:head_end]
    pos = head_end
    (m, nrest) = struct.unpack_from("<II", data, pos)
    pos += 8
    groups = []
    for _ in range(m):
        start, glen = struct.unpack_from("<II", data, pos)
        pos += 8
        books = []
        for _code in range(256):
            books.append(data[pos:pos + glen * 2])
            pos += glen * 2
        groups.append((start, glen, books))
    fixed_len = (16 + nc) * nu
    fixed = data[pos:pos + fixed_len]
    pos += fixed_len
    codes_off = pos
    n = nu + nrest

    row_bytes = 2 * D
    join = bytearray(n * row_bytes)
    for gi, (start, glen, books) in enumerate(groups):
        codes = data[codes_off + gi * n:codes_off + (gi + 1) * n]
        offset = start * 2
        for i, code in enumerate(codes):
            base = i * row_bytes + offset
            join[base:base + glen * 2] = books[code]

    out = bytearray(8 + len(header) + nu * rec + nrest * row_bytes)
    out[0:8] = b"FSUV0003"
    out[8:8 + len(header)] = header
    fx = 8 + len(header)
    for j in range(16 + nc):
        out[fx + j:fx + nu * rec:rec] = fixed[j * nu:(j + 1) * nu]
    for i in range(nu):
        base = fx + i * rec + 16 + nc
        out[base:base + row_bytes] = join[i * row_bytes:(i + 1) * row_bytes]
    out[fx + nu * rec:] = join[nu * row_bytes:]
    return bytes(out), (nu, nutt, jd, nc, sr, m, nrest)


def main(argv):
    if len(argv) < 3:
        print("usage: fasih_unq.py units.bin.q units.bin")
        return 2
    with open(argv[1], "rb") as handle:
        data = handle.read()
    try:
        out, info = unpack(data)
    except Exception as exc:
        print("فكّ الضغط فشل: %s" % (exc,))
        return 1
    with open(argv[2], "wb") as handle:
        handle.write(out)
    print("ok nu=%d nutt=%d jd=%d nc=%d sr=%d M=%d rest=%d -> %d bytes"
          % (info + (len(out),)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
