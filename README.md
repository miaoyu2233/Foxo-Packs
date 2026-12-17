# Foxo-Packs

Official game terminology and direct-replacement pack repository for [Foxo](https://github.com/miaoyu2233/Foxo).

## Directory Structure

- `packs/<pack_id>.json`: Game pack files (`meta`, `terms`, `entries`).
- `references/<pack_id>.json`: Optional official Chinese reference databases paired with the pack editor.
- `manifest.json`: Auto-generated catalog index containing version, entry counts, file size, and SHA-256 digests.
- `scripts/build_manifest.py`: Validation and manifest generation script.

## Pack Maintenance

1. Add or update `packs/<pack_id>.json` (and optional `references/<pack_id>.json`).
2. Run validation and regenerate `manifest.json`:
   ```bash
   python scripts/build_manifest.py --write
   python scripts/build_manifest.py --check
   ```
3. Push to `main`. GitHub Actions automatically validates all JSON packs and updates `manifest.json` when needed.
