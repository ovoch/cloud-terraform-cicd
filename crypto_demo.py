#!/usr/bin/env python3
"""Демонстрация криптографии на базе OpenSSL 3 через библиотеку `cryptography`.

Гибридная схема шифрования:
  1. RSA-2048 + OAEP(SHA-256) — шифрование 32-байтного сеансового ключа;
  2. AES-256-GCM (12-байтный nonce + AAD) — шифрование файла README.md;
  3. Проверка целостности: SHA-256 исходника и расшифровки совпадают;
  4. Подмена 1 байта шифртекста -> исключение InvalidTag.
"""

import hashlib
import os
import sys
import tempfile
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

SOURCE_FILE = Path(__file__).resolve().parent / "README.md"
AAD = b"lab5-cloud-terraform-cicd"


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def section(title: str) -> None:
    print(f"\n=== {title} ===")


def main() -> int:
    section("OpenSSL backend")
    print(f"OpenSSL version: {default_backend().openssl_version_text()}")

    # --- 1. RSA-2048 + OAEP (SHA-256): шифрование сеансового ключа ---
    section("RSA-2048 OAEP(SHA-256): session key")
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    oaep = padding.OAEP(
        mgf=padding.MGF1(algorithm=hashes.SHA256()),
        algorithm=hashes.SHA256(),
        label=None,
    )

    session_key = os.urandom(32)  # 256 бит для AES-256
    encrypted_key = public_key.encrypt(session_key, oaep)
    decrypted_key = private_key.decrypt(encrypted_key, oaep)

    print(f"Session key (hex):        {session_key.hex()}")
    print(f"Encrypted key size:       {len(encrypted_key)} bytes")
    assert decrypted_key == session_key, "RSA-OAEP: ключи не совпадают"
    print("RSA-OAEP decrypt:         OK (keys match)")

    # --- 2. AES-256-GCM: шифрование файла ---
    section("AES-256-GCM: file encryption")
    plaintext = SOURCE_FILE.read_bytes()
    aesgcm = AESGCM(decrypted_key)
    nonce = os.urandom(12)  # 96-битный случайный nonce (рекомендация NIST)
    ciphertext = aesgcm.encrypt(nonce, plaintext, AAD)

    tmp_dir = Path(tempfile.mkdtemp(prefix="crypto_demo_"))
    enc_path = tmp_dir / "README.md.enc"
    dec_path = tmp_dir / "README.md.dec"
    try:
        enc_path.write_bytes(nonce + ciphertext)

        blob = enc_path.read_bytes()
        r_nonce, r_ciphertext = blob[:12], blob[12:]
        decrypted = aesgcm.decrypt(r_nonce, r_ciphertext, AAD)
        dec_path.write_bytes(decrypted)

        src_hash = sha256_hex(plaintext)
        dec_hash = sha256_hex(dec_path.read_bytes())
        print(f"Source file:              {SOURCE_FILE.name} ({len(plaintext)} bytes)")
        print(f"Nonce (hex):              {nonce.hex()}")
        print(f"AAD:                      {AAD.decode()}")
        print(f"Ciphertext+tag size:      {len(ciphertext)} bytes (tag = 16 bytes)")
        print(f"SHA-256 original:         {src_hash}")
        print(f"SHA-256 decrypted:        {dec_hash}")
        assert src_hash == dec_hash, "AES-GCM: SHA-256 не совпадает"
        print("Integrity check:          OK (SHA-256 match)")

        # --- 3. Подмена 1 байта -> InvalidTag ---
        section("Tamper test")
        tampered = bytearray(r_ciphertext)
        tampered[0] ^= 0x01
        try:
            aesgcm.decrypt(r_nonce, bytes(tampered), AAD)
        except InvalidTag:
            print("1 byte modified -> InvalidTag raised: OK (tampering detected)")
        else:
            print("ERROR: tampered ciphertext was accepted!")
            return 1
    finally:
        # --- 4. Удаление временных файлов ---
        for path in (enc_path, dec_path):
            path.unlink(missing_ok=True)
        tmp_dir.rmdir()
        print(f"\nTemporary files removed:  {tmp_dir}")

    print("\nCrypto demo PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
