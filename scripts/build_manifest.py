"""Validate Foxo game packs and build/verify manifest.json."""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import sys

PACK_ID_RE = re.compile(r'^[a-z0-9][a-z0-9_-]{0,63}$')
PLACEHOLDER_RE = re.compile(r'\{(\d+)\}')
RESERVED_PACK_IDS = frozenset({'none', '__global__', 'con', 'prn', 'aux', 'nul'})


def sha256_file(path: str) -> tuple[int, str]:
    h = hashlib.sha256()
    total = 0
    with open(path, 'rb') as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            total += len(chunk)
            h.update(chunk)
    return total, h.hexdigest().lower()


def validate_pack(pack_id: str, path: str) -> dict:
    if not PACK_ID_RE.match(pack_id) or pack_id in RESERVED_PACK_IDS:
        raise ValueError(f'Invalid pack_id: {pack_id!r}')

    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    if not isinstance(data, dict):
        raise ValueError(f'{path}: root JSON must be an object')

    meta = data.get('meta')
    if not isinstance(meta, dict):
        raise ValueError(f'{path}: missing or invalid meta object')

    meta_id = str(meta.get('id') or '').strip()
    if meta_id != pack_id:
        raise ValueError(f'{path}: meta.id ({meta_id!r}) must match filename ({pack_id!r})')

    name = str(meta.get('name') or '').strip()
    version = str(meta.get('version') or '').strip()
    src_lang = str(meta.get('src_lang') or '').strip()
    dest_lang = str(meta.get('dest_lang') or '').strip()
    if not name or not version or not src_lang or not dest_lang:
        raise ValueError(f'{path}: meta.name, version, src_lang, and dest_lang must be non-empty')

    terms = data.get('terms')
    if not isinstance(terms, dict):
        raise ValueError(f'{path}: terms must be an object')
    for k, v in terms.items():
        if not isinstance(k, str) or not isinstance(v, str) or not k.strip() or not v.strip():
            raise ValueError(f'{path}: invalid term pair ({k!r}: {v!r})')

    entries = data.get('entries')
    if not isinstance(entries, list):
        raise ValueError(f'{path}: entries must be a list')
    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f'{path}: entries[{idx}] must be an object')
        src = entry.get('src')
        dst = entry.get('dst')
        if not isinstance(src, str) or not isinstance(dst, str) or not src.strip() or not dst.strip():
            raise ValueError(f'{path}: entries[{idx}] src/dst must be non-empty strings')
        if 'enabled' in entry and not isinstance(entry['enabled'], bool):
            raise ValueError(f'{path}: entries[{idx}].enabled must be boolean')

        src_ph = {int(m.group(1)) for m in PLACEHOLDER_RE.finditer(src)}
        dst_ph = {int(m.group(1)) for m in PLACEHOLDER_RE.finditer(dst)}
        if dst_ph and src_ph:
            if not dst_ph.issubset(src_ph):
                raise ValueError(
                    f'{path}: entries[{idx}] dst placeholders {sorted(dst_ph)} exceed src placeholders {sorted(src_ph)}'
                )

    size_bytes, digest = sha256_file(path)
    return {
        'id': pack_id,
        'name': name,
        'src_lang': src_lang,
        'dest_lang': dest_lang,
        'version': version,
        'updated_at': str(meta.get('updated_at') or '').strip(),
        'archetype': str(meta.get('archetype') or '').strip(),
        'description': str(meta.get('description') or '').strip(),
        'changelog': str(meta.get('changelog') or '').strip(),
        'terms_count': len(terms),
        'entries_count': len(entries),
        'path': f'packs/{pack_id}.json',
        'size_bytes': size_bytes,
        'sha256': digest,
        'min_app_version': str(meta.get('min_app_version') or '').strip(),
    }


def validate_reference(pack_id: str, path: str) -> dict:
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f'{path}: reference root JSON must be an object')
    items = data.get('items')
    if not isinstance(items, list):
        raise ValueError(f'{path}: reference items must be a list')
    size_bytes, digest = sha256_file(path)
    return {
        'path': f'references/{pack_id}.json',
        'items_count': len(items),
        'size_bytes': size_bytes,
        'sha256': digest,
    }


def build_manifest(root_dir: str, repo: str, existing_manifest: dict | None = None) -> dict:
    packs_dir = os.path.join(root_dir, 'packs')
    refs_dir = os.path.join(root_dir, 'references')
    if not os.path.isdir(packs_dir):
        raise FileNotFoundError(f'Missing packs directory: {packs_dir}')

    pack_items = []
    for fname in sorted(os.listdir(packs_dir)):
        if not fname.endswith('.json'):
            continue
        pack_id = fname[:-5]
        fpath = os.path.join(packs_dir, fname)
        item = validate_pack(pack_id, fpath)

        ref_path = os.path.join(refs_dir, f'{pack_id}.json')
        if os.path.isfile(ref_path):
            item['reference'] = validate_reference(pack_id, ref_path)
        pack_items.append(item)

    pack_items.sort(key=lambda x: x['id'])

    generated_at = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    if isinstance(existing_manifest, dict):
        prev_packs = existing_manifest.get('packs')
        prev_repo = existing_manifest.get('repo')
        prev_schema = existing_manifest.get('schema_version')
        prev_gen = str(existing_manifest.get('generated_at') or '').strip()
        if prev_schema == 1 and prev_repo == repo and prev_packs == pack_items and prev_gen:
            generated_at = prev_gen

    return {
        'schema_version': 1,
        'repo': repo,
        'generated_at': generated_at,
        'packs': pack_items,
    }


def _strip_timestamp(manifest: dict) -> dict:
    copied = dict(manifest)
    copied.pop('generated_at', None)
    return copied


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Validate Foxo game packs and manage manifest.json.')
    parser.add_argument('--root', default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    parser.add_argument('--repo', default='miaoyu2233/Foxo-Packs')
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--write', action='store_true', help='Validate all packs and write manifest.json')
    mode.add_argument('--check', action='store_true', help='Validate all packs and verify manifest.json is in sync')
    args = parser.parse_args(argv)

    root_dir = os.path.abspath(args.root)
    manifest_path = os.path.join(root_dir, 'manifest.json')
    existing = None
    if os.path.isfile(manifest_path):
        with open(manifest_path, 'r', encoding='utf-8') as f:
            existing = json.load(f)

    manifest = build_manifest(root_dir, args.repo, existing_manifest=existing)

    if args.check:
        if existing is None:
            print('ERROR: manifest.json does not exist. Run with --write.', file=sys.stderr)
            return 1
        if _strip_timestamp(existing) != _strip_timestamp(manifest):
            print('ERROR: manifest.json is out of sync with packs/ or references/. Run with --write.', file=sys.stderr)
            return 1
        print(f'OK: validated {len(manifest["packs"])} pack(s) and manifest.json is in sync.')
        return 0

    with open(manifest_path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(f'Wrote {manifest_path} with {len(manifest["packs"])} pack(s).')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
