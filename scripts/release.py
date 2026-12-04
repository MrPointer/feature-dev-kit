#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pyyaml>=6", "packaging>=24"]
# ///
"""Build reproducible release archives and the catalogs that list them.

Commands:
  catalogs           Regenerate catalogs/*.json from the current sources.
  check --base REF   Verify catalogs, bundle pins, and version bumps against REF.
  assets --tag TAG   Build the archives a release must upload into --out.

Archives are stored uncompressed with fixed timestamps, modes, and ordering, so
the same sources produce byte-identical archives on every machine.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import subprocess
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import yaml
from packaging.version import Version

REPOSITORY = "MrPointer/feature-dev-kit"
ROOT = Path(__file__).resolve().parent.parent
PRESETS_DIR = ROOT / "presets"
BUNDLE_DIR = ROOT / "bundle"
PRESET_CATALOG = ROOT / "catalogs" / "preset-catalog.json"
BUNDLE_CATALOG = ROOT / "catalogs" / "bundle-catalog.json"

EXCLUDED_NAMES = {"__pycache__", ".DS_Store"}
UNSHIPPED_PRESET_DIRS = {"tests"}
ZIP_EPOCH = (1980, 1, 1, 0, 0, 0)


class ReleaseError(Exception):
    pass


@dataclass(frozen=True)
class Component:
    kind: str
    id: str
    version: str
    directory: Path
    manifest: dict

    @property
    def archive_name(self) -> str:
        return f"{self.id}-{self.version}.zip"

    def shipped_files(self) -> list[Path]:
        files = []
        for path in sorted(self.directory.rglob("*")):
            relative = path.relative_to(self.directory)
            if any(part in EXCLUDED_NAMES for part in relative.parts):
                continue
            if self.kind == "preset" and relative.parts[0] in UNSHIPPED_PRESET_DIRS:
                continue
            if path.is_symlink():
                raise ReleaseError(f"{relative} in {self.id} is a symlink; archives cannot contain symlinks")
            if path.is_file():
                files.append(path)
        return sorted(files, key=lambda p: p.relative_to(self.directory).as_posix())

    def archive(self) -> bytes:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
            for path in self.shipped_files():
                info = zipfile.ZipInfo(path.relative_to(self.directory).as_posix(), date_time=ZIP_EPOCH)
                info.create_system = 3
                mode = 0o755 if path.stat().st_mode & 0o111 else 0o644
                info.external_attr = (0o100000 | mode) << 16
                archive.writestr(info, path.read_bytes())
        return buffer.getvalue()


def load_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def load_presets() -> list[Component]:
    presets = []
    for directory in sorted(p for p in PRESETS_DIR.iterdir() if p.is_dir()):
        manifest = load_yaml(directory / "preset.yml")
        preset_id = manifest["preset"]["id"]
        if preset_id != directory.name:
            raise ReleaseError(f"presets/{directory.name}/preset.yml declares id {preset_id!r}")
        presets.append(Component("preset", preset_id, str(manifest["preset"]["version"]), directory, manifest))
    return presets


def load_bundle() -> Component:
    manifest = load_yaml(BUNDLE_DIR / "bundle.yml")
    return Component("bundle", manifest["bundle"]["id"], str(manifest["bundle"]["version"]), BUNDLE_DIR, manifest)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def tag_for(bundle: Component) -> str:
    return f"v{bundle.version}"


def download_url(tag: str, component: Component) -> str:
    return f"https://github.com/{REPOSITORY}/releases/download/{tag}/{component.archive_name}"


def check_pins(presets: list[Component], bundle: Component) -> None:
    pins = {entry["id"]: str(entry["version"]) for entry in bundle.manifest.get("provides", {}).get("presets", [])}
    versions = {preset.id: preset.version for preset in presets}
    if set(pins) != set(versions):
        raise ReleaseError(f"bundle.yml pins {sorted(pins)} but presets/ holds {sorted(versions)}")
    for preset_id, pinned in pins.items():
        if pinned != versions[preset_id]:
            raise ReleaseError(f"bundle.yml pins {preset_id} {pinned}, but its preset.yml says {versions[preset_id]}")


def read_catalog(path: Path, key: str) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8")).get(key, {})


def catalog_entry(component: Component, existing: dict, tag: str, digest: str) -> dict:
    """Keep an unchanged version's published location; point a new version at this release."""
    previous = existing.get(component.id)
    if previous and previous.get("version") == component.version:
        if previous.get("sha256") != digest:
            raise ReleaseError(
                f"{component.id} {component.version} content changed without a version bump"
            )
        url = previous["download_url"]
    else:
        url = download_url(tag, component)
    meta = component.manifest[component.kind]
    entry = {
        "id": component.id,
        "name": meta["name"],
        "version": component.version,
        "description": meta["description"],
        "author": meta["author"],
        "license": meta["license"],
    }
    if component.kind == "bundle":
        entry["role"] = meta["role"]
    else:
        entry["tags"] = component.manifest.get("tags", [])
    entry["download_url"] = url
    entry["sha256"] = digest
    return entry


def render_catalogs() -> dict[Path, str]:
    presets = load_presets()
    bundle = load_bundle()
    check_pins(presets, bundle)
    tag = tag_for(bundle)
    existing_presets = read_catalog(PRESET_CATALOG, "presets")
    existing_bundles = read_catalog(BUNDLE_CATALOG, "bundles")
    preset_catalog = {
        "schema_version": "1.0",
        "presets": {
            preset.id: catalog_entry(preset, existing_presets, tag, sha256(preset.archive())) for preset in presets
        },
    }
    bundle_catalog = {
        "schema_version": "1.0",
        "bundles": {bundle.id: catalog_entry(bundle, existing_bundles, tag, sha256(bundle.archive()))},
    }
    return {
        PRESET_CATALOG: json.dumps(preset_catalog, indent=2) + "\n",
        BUNDLE_CATALOG: json.dumps(bundle_catalog, indent=2) + "\n",
    }


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True, text=True).stdout


def version_at(ref: str, manifest: Path, kind: str) -> str | None:
    relative = manifest.relative_to(ROOT).as_posix()
    try:
        text = git("show", f"{ref}:{relative}")
    except subprocess.CalledProcessError:
        return None
    return str(yaml.safe_load(text)[kind]["version"])


def manifest_without_version(text: str, kind: str) -> dict:
    data = yaml.safe_load(text)
    data[kind].pop("version", None)
    return data


def shipped_change(ref: str, component: Component, manifest_name: str) -> bool:
    """Report a shipped change, ignoring the component's own version field."""
    prefix = component.directory.relative_to(ROOT).as_posix()
    for name in git("diff", "--name-only", ref, "--", prefix).splitlines():
        parts = PurePosixPath(name).relative_to(prefix).parts
        if any(part in EXCLUDED_NAMES for part in parts):
            continue
        if component.kind == "preset" and parts[0] in UNSHIPPED_PRESET_DIRS:
            continue
        if parts == (manifest_name,):
            before = manifest_without_version(git("show", f"{ref}:{name}"), component.kind)
            after = manifest_without_version((ROOT / name).read_text(encoding="utf-8"), component.kind)
            if before == after:
                continue
        return True
    return False


def check_bumps(ref: str) -> list[str]:
    errors = []
    components = [*load_presets(), load_bundle()]
    for component in components:
        manifest_name = "preset.yml" if component.kind == "preset" else "bundle.yml"
        base_version = version_at(ref, component.directory / manifest_name, component.kind)
        if base_version is None:
            continue
        changed = shipped_change(ref, component, manifest_name)
        if changed and Version(component.version) <= Version(base_version):
            errors.append(f"{component.id} changed but its version {component.version} is not above {base_version}")
        if not changed and component.version != base_version:
            errors.append(f"{component.id} version moved to {component.version} without a shipped change")
    return errors


def command_catalogs(_: argparse.Namespace) -> None:
    for path, text in render_catalogs().items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        print(f"wrote {path.relative_to(ROOT)}")


def command_check(args: argparse.Namespace) -> None:
    errors = []
    try:
        rendered = render_catalogs()
    except ReleaseError as exc:
        errors.append(str(exc))
        rendered = {}
    for path, text in rendered.items():
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            errors.append(f"{path.relative_to(ROOT)} is out of date; run scripts/release.py catalogs")
    errors.extend(check_bumps(args.base))
    if errors:
        raise ReleaseError("\n".join(errors))
    print("release checks passed")


def command_assets(args: argparse.Namespace) -> None:
    bundle = load_bundle()
    if args.tag != tag_for(bundle):
        raise ReleaseError(f"tag {args.tag} does not match bundle version {bundle.version}")
    published = {
        **read_catalog(PRESET_CATALOG, "presets"),
        **read_catalog(BUNDLE_CATALOG, "bundles"),
    }
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for component in [*load_presets(), bundle]:
        entry = published.get(component.id)
        if entry is None:
            raise ReleaseError(f"{component.id} is missing from the catalogs")
        if entry["download_url"] != download_url(args.tag, component):
            continue
        data = component.archive()
        if sha256(data) != entry["sha256"]:
            raise ReleaseError(f"{component.archive_name} does not match its catalog checksum")
        (out / component.archive_name).write_bytes(data)
        print(out / component.archive_name)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("catalogs").set_defaults(run=command_catalogs)
    check = commands.add_parser("check")
    check.add_argument("--base", required=True, help="git ref to compare versions against")
    check.set_defaults(run=command_check)
    assets = commands.add_parser("assets")
    assets.add_argument("--tag", required=True)
    assets.add_argument("--out", required=True)
    assets.set_defaults(run=command_assets)
    args = parser.parse_args()
    try:
        args.run(args)
    except ReleaseError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
