"""Monta PDFs pequenos para os testes: texto em posições, como os de verdade, e com senha."""

import hashlib

type Text = tuple[float, float, str]  # x, y a partir do alto, texto

_PAD = bytes.fromhex("28BF4E5E4E758A4164004E56FFFA01082E2E00B6D0683E802F0CA9FE6453697A")
_ID = b"jarvis-de-teste!"


def _rc4(key: bytes, data: bytes) -> bytes:
    box, j = list(range(256)), 0
    for i in range(256):
        j = (j + box[i] + key[i % len(key)]) % 256
        box[i], box[j] = box[j], box[i]
    out, i, j = bytearray(), 0, 0
    for byte in data:
        i = (i + 1) % 256
        j = (j + box[i]) % 256
        box[i], box[j] = box[j], box[i]
        out.append(byte ^ box[(box[i] + box[j]) % 256])
    return bytes(out)


def _page(texts: list[Text]) -> bytes:
    parts: list[bytes] = []
    for x, y, text in texts:
        safe = text.encode("cp1252")
        for special in (b"\\", b"(", b")"):
            safe = safe.replace(special, b"\\" + special)
        parts.append(b"BT /F1 10 Tf %.1f %.1f Td (%s) Tj ET" % (x, 842 - y, safe))
    return b"\n".join(parts)


def make_pdf(*pages: list[Text], password: str = "") -> bytes:
    key = b""
    encrypt = b""
    if password:  # RC4 de 40 bits, o esquema mais simples do formato
        padded = (password.encode() + _PAD)[:32]
        owner = _rc4(hashlib.md5(padded).digest()[:5], padded)
        allowed = (-4).to_bytes(4, "little", signed=True)
        key = hashlib.md5(padded + owner + allowed + _ID).digest()[:5]
        user = _rc4(key, _PAD)
        encrypt = b"<< /Filter /Standard /V 1 /R 2 /O <%s> /U <%s> /P -4 >>" % (
            owner.hex().encode(),
            user.hex().encode(),
        )
    kids = b" ".join(b"%d 0 R" % (4 + 2 * i) for i in range(len(pages)))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [%s] /Count %d >>" % (kids, len(pages)),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    for i, texts in enumerate(pages):
        content = _page(texts)
        if key:
            number = (5 + 2 * i).to_bytes(3, "little") + b"\0\0"
            content = _rc4(hashlib.md5(key + number).digest()[:10], content)
        objects.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents %d 0 R"
            b" /Resources << /Font << /F1 3 0 R >> >> >>" % (5 + 2 * i)
        )
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content))
    if encrypt:
        objects.append(encrypt)
    out = b"%PDF-1.4\n"
    offsets: list[int] = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    start = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    extra = b" /Encrypt %d 0 R" % len(objects) if encrypt else b""
    file_id = _ID.hex().encode()
    return (
        out
        + b"trailer\n<< /Size %d /Root 1 0 R /ID [<%s> <%s>]%s >>\nstartxref\n%d\n%%%%EOF"
        % (
            len(objects) + 1,
            file_id,
            file_id,
            extra,
            start,
        )
    )


def table(top: float, xs: list[float], *rows: list[str]) -> list[Text]:
    """Linhas de uma tabela, com uma coluna em cada `x`. Texto vazio não aparece."""
    return [
        (x, top + 16 * i, text)
        for i, row in enumerate(rows)
        for x, text in zip(xs, row, strict=False)
        if text
    ]
