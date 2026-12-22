#!/usr/bin/env python3
"""
build_and_push.py — Практика 4: сборка Docker-образов всех сервисов,
тег из pyproject.toml, имитация push (по умолчанию) или реальный push в GHCR.

Использование:
    python scripts/build_and_push.py
    python scripts/build_and_push.py --owner <ваш_логин> --push
Перед --push: экспортируйте GHCR_TOKEN (PAT с write:packages, read:packages).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import re
import subprocess
import sys
import tomllib
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # корень test_project
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
log = logging.getLogger("build_and_push")

# Сервисы: (имя сервиса для образа, путь к папке с dockerfile)
SERVICES = [
    ("gateway", "gateway"),
    ("order-service", "order_service"),
    ("product-service", "product_service"),
    ("notification-service", "notification_service"),
]


def run(cmd: list[str], *, input_text: str | None = None) -> None:
    """Запускает команду; ненулевой код — остановка. Токен идёт в stdin, не в argv."""
    log.info("$ %s", " ".join(cmd))
    try:
        subprocess.run(cmd, check=True, input=input_text, text=True)
    except FileNotFoundError:
        log.error("Docker CLI не найден: установлен ли Docker, запущен ли демон?")
        sys.exit(2)
    except subprocess.CalledProcessError as e:
        log.error("Команда упала с кодом %s — релиз остановлен.", e.returncode)
        sys.exit(e.returncode or 1)


def read_version() -> str:
    """Версия из pyproject.toml (единый источник правды)."""
    with (ROOT / "pyproject.toml").open("rb") as f:
        version = tomllib.load(f)["project"]["version"]
    if not SEMVER.match(version):
        log.warning("Версия %r не похожа на SemVer — проверьте!", version)
    return version


def sha256_of(path: Path) -> str:
    """Потоковый SHA-256."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def build_service(name: str, folder: str, refs: list[str]) -> None:
    """Собирает образ сервиса с указанными тегами."""
    cmd = ["docker", "build"]
    for ref in refs:
        cmd += ["-t", ref]
    cmd += [str(ROOT / folder)]
    run(cmd)


def append_release_log(mode: str, version: str, entries: list[dict]) -> None:
    """Дописывает запись о релизе в release_log.md."""
    lines = [
        f"\n## rabbitmq-shop v{version} — контейнерный релиз ({mode})\n",
        f"- **Дата:** {datetime.now(UTC):%Y-%m-%d %H:%M:%S UTC}\n",
    ]
    for e in entries:
        lines.append(f"- **Образ:** `{e['ref']}`\n")
        if "sha256_of_tar" in e:
            lines.append(f"- **SHA-256 (tar):** `{e['sha256_of_tar']}`\n")
            lines.append(f"- **Размер:** {e['size_bytes']} байт\n")
    with (ROOT / "release_log.md").open("a", encoding="utf-8") as f:
        f.writelines(lines)


def simulate_push(all_refs: dict[str, list[str]], version: str) -> None:
    """Имитация реестра: local_registry/<service>/<tag>.tar + index.json."""
    entries = []
    for name, refs in all_refs.items():
        warehouse = ROOT / "local_registry" / name
        warehouse.mkdir(parents=True, exist_ok=True)
        index_file = warehouse / "index.json"
        index = json.loads(index_file.read_text()) if index_file.exists() else {}
        for ref in refs:
            tag = ref.rsplit(":", 1)[1]
            tar = warehouse / f"{tag}.tar"
            run(["docker", "save", "-o", str(tar), ref])
            entry = {
                "ref": ref,
                "file": tar.name,
                "size_bytes": tar.stat().st_size,
                "sha256_of_tar": sha256_of(tar),
                "saved_at": datetime.now(UTC).isoformat(),
            }
            index[tag] = entry
            entries.append(entry)
            log.info(
                "Партия '%s' на складе: %s (%.1f МБ)",
                tag,
                tar.name,
                entry["size_bytes"] / 1e6,
            )
        index_file.write_text(json.dumps(index, indent=2, ensure_ascii=False))
    append_release_log("имитация", version, entries)
    log.info("Откат со склада: docker load -i local_registry/<service>/%s.tar", version)


def real_push(all_refs: dict[str, list[str]], args: argparse.Namespace, version: str) -> None:
    """Реальный push в GHCR (нужен GHCR_TOKEN)."""
    token = os.getenv("GHCR_TOKEN")
    if not token:
        log.error(
            "Нет GHCR_TOKEN: создайте PAT (classic) с write:packages/read:packages. "
            "Токен в коде и git хранить НЕЛЬЗЯ."
        )
        sys.exit(2)
    run(
        ["docker", "login", args.registry, "-u", args.owner, "--password-stdin"],
        input_text=token + "\n",
    )
    entries = []
    for _name, refs in all_refs.items():
        for ref in refs:
            run(["docker", "push", ref])
            entries.append({"ref": ref})
    append_release_log("GHCR", version, entries)
    log.info("Готово: образы отправлены в GHCR")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    p = argparse.ArgumentParser(description="Build & push rabbitmq-shop (SemVer из pyproject)")
    p.add_argument("--registry", default="ghcr.io")
    p.add_argument("--owner", default="roman234030-a11y", help="логин GitHub (в форке — свой)")
    p.add_argument("--push", action="store_true", help="реальный push (иначе имитация)")
    args = p.parse_args()

    version = read_version()
    log.info("rabbitmq-shop, версия из pyproject.toml: %s", version)

    all_refs: dict[str, list[str]] = {}
    for name, folder in SERVICES:
        image = f"{args.registry}/{args.owner.lower()}/{name}".lower()
        refs = [f"{image}:{version}", f"{image}:latest"]
        all_refs[name] = refs
        build_service(name, folder, refs)

    if args.push:
        real_push(all_refs, args, version)
    else:
        simulate_push(all_refs, version)


if __name__ == "__main__":
    main()
