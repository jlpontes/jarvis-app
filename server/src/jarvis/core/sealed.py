"""Cifra um arquivo com uma senha, para ele poder ficar fora deste computador.

Scrypt transforma a senha numa chave (devagar de propósito: cada tentativa de adivinhar custa caro)
e o AES-256-GCM cifra e assina o conteúdo. Um byte trocado, ou a senha errada, e nada abre.

    marca (8) | custo do scrypt (1) | sal (16) | nonce (12) | conteúdo comprimido e cifrado
"""

import os
import unicodedata
import zlib

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from jarvis.core.errors import JarvisError

MAGIC = b"JARVIS\x00\x01"  # o último byte é a versão do formato
MIN_PASSPHRASE = 12
_COST = 17  # 2^17: 128 MB de memória e uns 0,2 s por tentativa
_COSTS = range(14, 21)  # de um arquivo estranho, não aceita um custo que trave o computador
_SALT, _NONCE = 16, 12
_HEADER = len(MAGIC) + 1 + _SALT + _NONCE


def _key(passphrase: str, salt: bytes, cost: int) -> bytes:
    # O Mac e o Windows podem escrever "ã" com bytes diferentes: a senha tem que valer nos dois.
    text = unicodedata.normalize("NFC", passphrase).encode()
    return Scrypt(salt=salt, length=32, n=2**cost, r=8, p=1).derive(text)


def is_sealed(start: bytes) -> bool:
    return start.startswith(MAGIC)


def check_passphrase(passphrase: str) -> None:
    if len(passphrase) < MIN_PASSPHRASE:
        raise JarvisError(f"A senha da cópia precisa de pelo menos {MIN_PASSPHRASE} caracteres.")


def seal(data: bytes, passphrase: str) -> bytes:
    check_passphrase(passphrase)
    salt, nonce = os.urandom(_SALT), os.urandom(_NONCE)
    header = MAGIC + bytes([_COST]) + salt + nonce
    return header + AESGCM(_key(passphrase, salt, _COST)).encrypt(
        nonce, zlib.compress(data), header
    )


def unseal(blob: bytes, passphrase: str) -> bytes:
    header, body = blob[:_HEADER], blob[_HEADER:]
    if not is_sealed(blob) or len(header) < _HEADER or header[len(MAGIC)] not in _COSTS:
        raise JarvisError("Este arquivo não é uma cópia cifrada do Jarvis.")
    salt, nonce = header[-_NONCE - _SALT : -_NONCE], header[-_NONCE:]
    try:
        packed = AESGCM(_key(passphrase, salt, header[len(MAGIC)])).decrypt(nonce, body, header)
    except InvalidTag as exc:
        raise JarvisError("Senha errada, ou o arquivo está danificado.") from exc
    return zlib.decompress(packed)
