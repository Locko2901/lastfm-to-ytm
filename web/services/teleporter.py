"""Teleporter: encrypted export/import of entire configuration."""

from __future__ import annotations

import errno
import json
import logging
import os
import struct
import time
from pathlib import Path
from typing import Any

from src.config import (
    CACHE_DIR,
    CONFIG_DIR,
    CUSTOM_PLAYLISTS_NAME,
    EXPORT_FORMATS_NAME,
    HISTORY_DB_NAME,
    LISTEN_HISTORY_DB_NAME,
    PLAYLIST_CACHE_NAME,
    RUNTIME_DIR,
    SEARCH_CACHE_NAME,
    SEARCH_OVERRIDES_NAME,
    TAG_CACHE_NAME,
    TAG_OVERRIDES_NAME,
    THEME_OVERRIDES_NAME,
)
from src.envfile import write_env

from .env import BROWSER_JSON_FILE, ENV_FILE

logger = logging.getLogger(__name__)

TELEPORTER_VERSION = 1
_FORMAT_VERSION = 0x01

# KDF identifiers
_KDF_ARGON2ID = 0x01

# Argon2id defaults (128 MiB memory, 3 iterations, 4 threads)
_ARGON2_MEMORY_KIB = 131_072  # 128 MiB
_ARGON2_ITERATIONS = 3
_ARGON2_PARALLELISM = 4
_ARGON2_KEY_LEN = 32  # 256-bit key for AES-256-GCM

MIN_PASSWORD_LENGTH = 8

# Magic bytes to identify teleporter files
_MAGIC = b"TPRT"

# Header struct: version(B) + kdf_id(B) + mem(I) + iters(I) + parallelism(I) = 14 bytes
_HEADER_STRUCT = struct.Struct(">BB III")
_SALT_LEN = 16
_NONCE_LEN = 12  # AES-GCM standard nonce

_CONFIG_FILES: list[tuple[str, Path]] = [
    ("env", ENV_FILE),
    ("browser_json", BROWSER_JSON_FILE),
    ("search_overrides", CONFIG_DIR / SEARCH_OVERRIDES_NAME),
    ("tag_overrides", CONFIG_DIR / TAG_OVERRIDES_NAME),
    ("custom_playlists", CONFIG_DIR / CUSTOM_PLAYLISTS_NAME),
    ("export_formats", CONFIG_DIR / EXPORT_FORMATS_NAME),
]

_CACHE_FILES: dict[str, Path] = {
    "search_cache": CACHE_DIR / SEARCH_CACHE_NAME,
    "tag_cache": CACHE_DIR / TAG_CACHE_NAME,
    "playlist_cache": CACHE_DIR / PLAYLIST_CACHE_NAME,
    "theme_overrides": CACHE_DIR / THEME_OVERRIDES_NAME,
}


def _derive_key_argon2(password: str, salt: bytes, *, memory_kib: int, iterations: int, parallelism: int) -> bytes:
    """Derive a 256-bit key using Argon2id."""
    from argon2.low_level import Type, hash_secret_raw

    return hash_secret_raw(
        secret=password.encode("utf-8"),
        salt=salt,
        time_cost=iterations,
        memory_cost=memory_kib,
        parallelism=parallelism,
        hash_len=_ARGON2_KEY_LEN,
        type=Type.ID,
    )


def _encrypt_aes_gcm(key: bytes, plaintext: bytes, aad: bytes) -> tuple[bytes, bytes, bytes]:
    """Encrypt with AES-256-GCM. Returns (nonce, ciphertext, tag)."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    nonce = os.urandom(_NONCE_LEN)
    aesgcm = AESGCM(key)
    ct_with_tag = aesgcm.encrypt(nonce, plaintext, aad)
    return nonce, ct_with_tag[: len(ct_with_tag) - 16], ct_with_tag[len(ct_with_tag) - 16 :]


def _decrypt_aes_gcm(key: bytes, nonce: bytes, ciphertext: bytes, tag: bytes, aad: bytes) -> bytes:
    """Decrypt AES-256-GCM. Raises on auth failure."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    aesgcm = AESGCM(key)
    return aesgcm.decrypt(nonce, ciphertext + tag, aad)


def _decrypt_payload(data: bytes, password: str) -> bytes:
    """Decrypt a teleporter file."""
    magic_len = len(_MAGIC)
    if len(data) < magic_len or data[:magic_len] != _MAGIC:
        raise ValueError("Not a teleporter file")

    header_len = _HEADER_STRUCT.size
    aad_len = magic_len + header_len
    min_len = aad_len + _SALT_LEN + _NONCE_LEN + 16
    if len(data) < min_len:
        raise ValueError("Invalid teleporter file: too short")

    header = data[magic_len : magic_len + header_len]
    _ver, kdf_id, mem_kib, iters, par = _HEADER_STRUCT.unpack(header)
    if _ver != _FORMAT_VERSION:
        raise ValueError("Unsupported teleporter version")
    if kdf_id != _KDF_ARGON2ID:
        raise ValueError(f"Unsupported KDF (id={kdf_id})")

    aad = data[:aad_len]
    offset = aad_len
    salt = data[offset : offset + _SALT_LEN]
    offset += _SALT_LEN
    nonce = data[offset : offset + _NONCE_LEN]
    offset += _NONCE_LEN
    ct_and_tag = data[offset:]

    if len(ct_and_tag) < 16:
        raise ValueError("Invalid teleporter file: truncated")

    ciphertext = ct_and_tag[:-16]
    tag = ct_and_tag[-16:]

    key = _derive_key_argon2(password, salt, memory_kib=mem_kib, iterations=iters, parallelism=par)
    try:
        return _decrypt_aes_gcm(key, nonce, ciphertext, tag, aad=aad)
    except Exception:
        raise ValueError("Wrong password or corrupted file") from None


def export_config(password: str, *, cache_keys: list[str] | None = None) -> bytes:
    """Collect all config files, encrypt with password, return bytes."""
    bundle: dict[str, Any] = {
        "_teleporter_meta": {
            "version": TELEPORTER_VERSION,
            "exported_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        },
        "files": {},
    }

    file_list = list(_CONFIG_FILES)
    file_list.extend((key, _CACHE_FILES[key]) for key in cache_keys or [] if key in _CACHE_FILES)

    for key, path in file_list:
        if path.exists():
            try:
                bundle["files"][key] = path.read_text(encoding="utf-8")
            except OSError:
                logger.warning("Teleporter: could not read %s", path)

    if cache_keys and "history_db" in cache_keys:
        try:
            from src.config import Settings
            from src.history.db import HistoryDB

            settings = Settings.from_env()
            if settings.history_db_enabled and Path(settings.history_db_file).exists():
                db = HistoryDB(settings.history_db_file)
                bundle["files"]["history_db"] = json.dumps(db.export_to_dict(), ensure_ascii=False)
                db.close()
        except Exception as e:
            logger.warning("Teleporter: history_db export failed: %s", e)

    if cache_keys and "listen_history_db" in cache_keys:
        try:
            from src.config import Settings
            from src.listens import LocalScrobbleDB

            settings = Settings.from_env()
            if settings.use_local_history_db and Path(settings.local_history_db_file).exists():
                local_db = LocalScrobbleDB(settings.local_history_db_file)
                bundle["files"]["listen_history_db"] = json.dumps(local_db.export_to_dict(), ensure_ascii=False)
                local_db.close()
        except Exception as e:
            logger.warning("Teleporter: listen_history_db export failed: %s", e)

    plaintext = json.dumps(bundle, ensure_ascii=False).encode("utf-8")

    salt = os.urandom(_SALT_LEN)
    derived_key = _derive_key_argon2(
        password,
        salt,
        memory_kib=_ARGON2_MEMORY_KIB,
        iterations=_ARGON2_ITERATIONS,
        parallelism=_ARGON2_PARALLELISM,
    )

    header = _HEADER_STRUCT.pack(
        _FORMAT_VERSION,
        _KDF_ARGON2ID,
        _ARGON2_MEMORY_KIB,
        _ARGON2_ITERATIONS,
        _ARGON2_PARALLELISM,
    )

    aad = _MAGIC + header
    nonce, ciphertext, tag = _encrypt_aes_gcm(derived_key, plaintext, aad=aad)

    return _MAGIC + header + salt + nonce + ciphertext + tag


def _write_restored_file(path: Path, content: str) -> None:
    """Write ``content`` to ``path``, atomically where the mount allows it (``.env`` goes through ``write_env`` instead).

    Docker bind-mounts ``browser.json`` as a single file, and a rename onto a
    mount point fails (EBUSY), so it is rewritten in place.
    So are files in a folder the app may not write: Docker's ``/app``, which
    holds those mounts, belongs to the image's build-time user, not the host
    user the entrypoint switches to.
    """
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        try:
            tmp.write_text(content, encoding="utf-8")
        except PermissionError:
            path.write_text(content, encoding="utf-8")
            return
        try:
            tmp.replace(path)
        except OSError as e:
            if e.errno not in (errno.EBUSY, errno.EXDEV):
                raise
            path.write_text(content, encoding="utf-8")
    finally:
        tmp.unlink(missing_ok=True)


LEGACY_FILE_KEYS = {"lastfm_db": "listen_history_db"}
# Where a restored 2.x .env is migrated (its lock and backup go here).
_MIGRATION_RUNTIME_DIR = RUNTIME_DIR


def upgrade_bundle_files(files: dict[str, Any]) -> dict[str, Any]:
    """The files of a bundle under today's keys (a 2.x bundle names the local history DB ``lastfm_db``)."""
    upgraded = dict(files)
    for old, new in LEGACY_FILE_KEYS.items():
        if old in upgraded and new not in upgraded:
            upgraded[new] = upgraded.pop(old)
    return upgraded


def import_config(data: bytes, password: str) -> dict[str, Any]:
    """Decrypt and restore config files. Returns summary dict."""
    plaintext = _decrypt_payload(data, password)
    bundle = json.loads(plaintext.decode("utf-8"))

    meta = bundle.get("_teleporter_meta", {})
    version = meta.get("version", 0)
    if version > TELEPORTER_VERSION:
        raise ValueError(f"Unsupported teleporter version {version}")

    files = upgrade_bundle_files(bundle.get("files", {}))
    restored = []
    skipped = []

    if "history_db" in files:
        try:
            from src.config import Settings
            from src.history.db import HistoryDB

            settings = Settings.from_env()
            if settings.history_db_enabled:
                payload = json.loads(files["history_db"])
                db = HistoryDB(settings.history_db_file)
                db.import_from_dict(payload, mode="merge")
                db.close()
                restored.append("history_db")
            else:
                skipped.append("history_db")
                logger.warning("Teleporter: history_db skipped (history DB not enabled)")
        except Exception as e:
            skipped.append("history_db")
            logger.warning("Teleporter: history_db import failed: %s", e)

    if "listen_history_db" in files:
        try:
            from src.config import Settings
            from src.listens import LocalScrobbleDB

            settings = Settings.from_env()
            if settings.use_local_history_db:
                payload = json.loads(files["listen_history_db"])
                local_db = LocalScrobbleDB(settings.local_history_db_file)
                local_db.import_from_dict(payload, mode="merge")
                local_db.close()
                restored.append("listen_history_db")
            else:
                skipped.append("listen_history_db")
                logger.warning("Teleporter: listen_history_db skipped (local history DB not enabled)")
        except Exception as e:
            skipped.append("listen_history_db")
            logger.warning("Teleporter: listen_history_db import failed: %s", e)

    all_known_files = list(_CONFIG_FILES) + list(_CACHE_FILES.items())
    for key, path in all_known_files:
        if key not in files:
            skipped.append(key)
            continue

        content = files[key]

        if path.suffix == ".json":
            try:
                json.loads(content)
            except (json.JSONDecodeError, TypeError):
                skipped.append(key)
                logger.warning("Teleporter: skipping %s: invalid JSON", key)
                continue

        path.parent.mkdir(parents=True, exist_ok=True)

        try:
            if key == "env":
                write_env(path, content)
            else:
                _write_restored_file(path, content)
            restored.append(key)
        except OSError:
            logger.error("Teleporter: failed to write %s", path)
            skipped.append(key)

    env_path = dict(_CONFIG_FILES).get("env")
    if "env" in restored and env_path is not None:
        from src.migration import migrate_install

        migrate_install(env_file=env_path, runtime_dir=_MIGRATION_RUNTIME_DIR)

    return {
        "restored": restored,
        "skipped": skipped,
        "exported_at": meta.get("exported_at"),
    }


def preview_config(data: bytes, password: str) -> dict[str, Any]:
    """Decrypt and return a summary without applying changes."""
    plaintext = _decrypt_payload(data, password)
    bundle = json.loads(plaintext.decode("utf-8"))
    meta = bundle.get("_teleporter_meta", {})
    files = upgrade_bundle_files(bundle.get("files", {}))

    file_labels = {
        "env": ".env",
        "browser_json": "browser.json",
        "search_overrides": SEARCH_OVERRIDES_NAME,
        "tag_overrides": TAG_OVERRIDES_NAME,
        "custom_playlists": CUSTOM_PLAYLISTS_NAME,
        "export_formats": EXPORT_FORMATS_NAME,
        "search_cache": SEARCH_CACHE_NAME.lstrip("."),
        "tag_cache": TAG_CACHE_NAME.lstrip("."),
        "playlist_cache": PLAYLIST_CACHE_NAME.lstrip("."),
        "theme_overrides": THEME_OVERRIDES_NAME.lstrip("."),
        "history_db": HISTORY_DB_NAME,
        "listen_history_db": LISTEN_HISTORY_DB_NAME,
    }

    included = []
    for key in files:
        label = file_labels.get(key, key)
        included.append(label)

    return {
        "version": meta.get("version"),
        "exported_at": meta.get("exported_at"),
        "files": included,
        "file_count": len(included),
    }
