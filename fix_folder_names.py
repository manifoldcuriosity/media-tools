#!/usr/bin/env python3
"""
Fix folder name mismatches between Lidarr DB and filesystem.
Handles: Unicode normalization, disambiguations, trailing chars, special hyphens/apostrophes

Usage:
  python3 fix_folder_names.py           # Dry run (preview changes)
  python3 fix_folder_names.py --execute # Apply changes

Location on Unraid: /mnt/user/appdata/lidarr/fix_folder_names.py
"""
import os
import sys
import re
import sqlite3
import unicodedata
from datetime import datetime

MUSIC = "/mnt/user/Media/Data/Sorted-Music"
DB = "/mnt/user/appdata/lidarr/lidarr.db"
LOG = "/mnt/user/appdata/lidarr/folder_fix.log"
DRY_RUN = "--execute" not in sys.argv

def log(msg):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    try:
        with open(LOG, "a") as f:
            f.write(line + "\n")
    except:
        pass

def normalize(s):
    """Normalize: remove accents, convert special chars, lowercase"""
    # Replace special hyphens with regular hyphen
    for char in ["\u2010", "\u2011", "\u2012", "\u2013", "\u2014", "\u2015"]:
        s = s.replace(char, "-")
    # Replace special apostrophes
    for char in ["\u2018", "\u2019", "\u02BC", "\u0027"]:
        s = s.replace(char, "'")
    # Remove accents
    s = unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode()
    return s.lower()

def normalize_strict(s):
    """Strict normalize: only alphanumeric, lowercase"""
    s = unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode()
    return re.sub(r'[^a-z0-9]', '', s.lower())

def find_mappings():
    """Find folders that need renaming"""
    conn = sqlite3.connect(DB)
    c = conn.cursor()

    c.execute("SELECT Path FROM Artists")
    db_artists = {r[0].replace("/music/", "") for r in c.fetchall()}
    fs_folders = set(os.listdir(MUSIC))

    mappings = []
    for artist in db_artists:
        if artist not in fs_folders:
            artist_norm = normalize(artist)
            artist_strict = normalize_strict(artist)
            matched = False
            for folder in fs_folders:
                folder_norm = normalize(folder)
                folder_strict = normalize_strict(folder)

                # Exact normalized match (handles unicode/special chars)
                if artist_norm == folder_norm:
                    mappings.append((folder, artist, "unicode/special_chars"))
                    matched = True
                    break
                # Disambiguation suffix: "Artist (description)" -> "Artist"
                paren_pos = artist_norm + " ("
                if folder_norm.startswith(paren_pos):
                    mappings.append((folder, artist, "disambiguation"))
                    matched = True
                    break
                # Trailing underscore/char
                if folder.rstrip("_") == artist or artist.rstrip("_") == folder:
                    mappings.append((folder, artist, "trailing"))
                    matched = True
                    break
                # Strict alphanumeric match (handles punctuation differences like Skalpel vs Skal'pel')
                if artist_strict == folder_strict and len(artist_strict) > 3:
                    mappings.append((folder, artist, "punctuation"))
                    matched = True
                    break

    conn.close()
    return mappings

def update_trackfiles(old_folder, new_folder):
    """Update TrackFiles paths"""
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    old_prefix = f"/music/{old_folder}/"
    new_prefix = f"/music/{new_folder}/"
    c.execute(
        "UPDATE TrackFiles SET Path = replace(Path, ?, ?) WHERE Path LIKE ?",
        (old_prefix, new_prefix, f"{old_prefix}%")
    )
    count = c.rowcount
    conn.commit()
    conn.close()
    return count

def main():
    if DRY_RUN:
        log("=== DRY RUN MODE (use --execute to apply) ===")
    else:
        log("=== EXECUTING RENAMES ===")

    mappings = find_mappings()
    log(f"Found {len(mappings)} folders to rename")

    renamed = 0
    skipped = 0
    errors = 0
    tracks_updated = 0

    for old, new, reason in sorted(mappings, key=lambda x: x[1].lower()):
        old_path = os.path.join(MUSIC, old)
        new_path = os.path.join(MUSIC, new)

        if DRY_RUN:
            log(f"  {old}")
            log(f"    -> {new} [{reason}]")
        else:
            try:
                if os.path.exists(new_path):
                    log(f"SKIP (exists): {new}")
                    skipped += 1
                    continue

                os.rename(old_path, new_path)
                count = update_trackfiles(old, new)
                tracks_updated += count
                log(f"OK: {old} -> {new} ({count} tracks)")
                renamed += 1
            except Exception as e:
                log(f"ERR: {old} - {e}")
                errors += 1

    log(f"\nSummary: {renamed} renamed, {skipped} skipped, {errors} errors, {tracks_updated} tracks updated")

if __name__ == "__main__":
    main()
