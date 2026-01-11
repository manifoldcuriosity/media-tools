#!/usr/bin/env python3
"""
Lidarr Case Mismatch Fixer
Fixes case mismatches between Lidarr database and filesystem.
Renames artist folders to match Lidarr's expected names (from MusicBrainz).

This prevents MediaFileDeletionService errors caused by Linux case-sensitivity.

Usage:
  python3 fix_case_mismatches.py           # Dry run (preview changes)
  python3 fix_case_mismatches.py --execute # Apply changes

Location on Unraid: /mnt/user/appdata/lidarr/fix_case_mismatches.py
"""
import subprocess
import os
import sys
from datetime import datetime

# Configuration
MUSIC_PATH = "/mnt/user/Media/Data/Sorted-Music"
DB_PATH = "/mnt/user/appdata/lidarr/lidarr.db"
LOG_FILE = "/mnt/user/appdata/lidarr/case_mismatch.log"
DRY_RUN = "--execute" not in sys.argv

def log(message):
    """Log to both console and file"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {message}"
    print(line)
    try:
        with open(LOG_FILE, "a") as f:
            f.write(line + "\n")
    except:
        pass

def get_lidarr_paths():
    """Get all artist paths from Lidarr DB"""
    result = subprocess.run(
        ["sqlite3", DB_PATH, "SELECT Path FROM Artists;"],
        capture_output=True, text=True
    )
    paths = {}
    for line in result.stdout.strip().split('\n'):
        if line:
            folder = line.replace('/music/', '')
            paths[folder.lower()] = folder
    return paths

def get_actual_folders():
    """Get all folders from filesystem"""
    folders = {}
    for name in os.listdir(MUSIC_PATH):
        if os.path.isdir(os.path.join(MUSIC_PATH, name)):
            folders[name.lower()] = name
    return folders

def main():
    if DRY_RUN:
        log("=== DRY RUN MODE (use --execute to apply changes) ===")
    else:
        log("=== EXECUTING RENAMES ===")

    lidarr_paths = get_lidarr_paths()
    actual_folders = get_actual_folders()

    mismatches = []
    for key in lidarr_paths:
        if key in actual_folders:
            expected = lidarr_paths[key]
            actual = actual_folders[key]
            if expected != actual:
                mismatches.append((actual, expected))

    if not mismatches:
        log("No case mismatches found!")
        return

    log(f"Found {len(mismatches)} mismatches to fix:")

    fixed = 0
    errors = 0
    for actual, expected in sorted(mismatches):
        actual_path = os.path.join(MUSIC_PATH, actual)
        expected_path = os.path.join(MUSIC_PATH, expected)
        temp_path = os.path.join(MUSIC_PATH, f".tmp_{actual}")

        log(f"  {actual} -> {expected}")

        if not DRY_RUN:
            try:
                # Two-step rename for case-only changes on Linux
                os.rename(actual_path, temp_path)
                os.rename(temp_path, expected_path)
                log(f"    Fixed!")
                fixed += 1
            except Exception as e:
                log(f"    Error: {e}")
                errors += 1

    log(f"Summary: {len(mismatches)} mismatches, {fixed} fixed, {errors} errors")

    if DRY_RUN:
        log("Run with --execute to apply these changes")

if __name__ == "__main__":
    main()
