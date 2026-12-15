#!/usr/bin/env python3
import datetime
import hashlib
import tarfile
from pathlib import Path

PROJECT_NAME = "rabbitmq-shop"
VERSION = "0.1.0"
BUILD_DIR = Path("dist")
RELEASE_LOG = Path("release_log.md")


def calculate_checksum(file_path: Path) -> str:
    sha256 = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def build_artifact() -> Path:
    BUILD_DIR.mkdir(exist_ok=True)
    artifact = BUILD_DIR / f"{PROJECT_NAME}-{VERSION}.tar.gz"
    folders = [
        "frontend",
        "gateway",
        "order_service",
        "product_service",
        "notification_service",
    ]
    with tarfile.open(artifact, "w:gz") as tar:
        for folder in folders:
            tar.add(folder)
        tar.add("docker-compose.yml")
    return artifact


def main() -> None:
    artifact = build_artifact()
    checksum = calculate_checksum(artifact)
    timestamp = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    notes = f"""# Release Notes

## {PROJECT_NAME} v{VERSION}
- **Дата релиза:** {timestamp}
- **Артефакт:** `{artifact.name}`
- **SHA-256:** `{checksum}`
- **Размер:** {artifact.stat().st_size} байт

### Статус
Готов к развёртыванию на Staging
"""
    RELEASE_LOG.write_text(notes)
    print(f"Артефакт: {artifact}")
    print(f"SHA-256: {checksum}")
    print(f"Release notes: {RELEASE_LOG}")


if __name__ == "__main__":
    main()
