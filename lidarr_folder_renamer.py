#!/usr/bin/env python3
"""
Lidarr Folder Renamer Script
Renames album folders to: {Artist} - {AlbumType} - {Year} {Title}

Features:
- Caches album data (refreshes every 24 hours or with --refresh)
- Tracks already-correct folders to skip them
- Run as a daily cron job via Unraid User Scripts

Usage:
  python3 lidarr_folder_renamer.py [options]

Options:
  --dry-run   Preview changes without renaming
  --refresh   Force refresh album cache from Lidarr API
  --help      Show this help message
"""

import requests
import os
import re
import sys
import json
from datetime import datetime, timedelta

# Configuration
LIDARR_URL = "http://192.168.86.123:8686"
API_KEY = "640dfc791e6e45de987e7b921533f202"
MUSIC_PATH = "/mnt/user/Media/Data/Sorted-Music"

# File paths
BASE_PATH = "/mnt/user/appdata/lidarr"
LOG_FILE = f"{BASE_PATH}/folder_renamer.log"
CACHE_FILE = f"{BASE_PATH}/folder_renamer_cache.json"
CORRECT_FILE = f"{BASE_PATH}/folder_renamer_correct.txt"
CACHE_MAX_AGE_HOURS = 24

# Runtime flags
DRY_RUN = False
FORCE_REFRESH = False

# Colors for terminal output
class Colors:
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    MAGENTA = '\033[95m'
    RESET = '\033[0m'
    BOLD = '\033[1m'

def log(message, color=Colors.RESET):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"{Colors.CYAN}[{timestamp}]{Colors.RESET} {color}{message}{Colors.RESET}", flush=True)
    try:
        with open(LOG_FILE, "a") as f:
            f.write(f"[{timestamp}] {message}\n")
            f.flush()
    except:
        pass

def sanitize_filename(name):
    """Remove or replace characters that are invalid in folder names"""
    invalid_chars = '<>:"/\\|?*'
    for char in invalid_chars:
        name = name.replace(char, '')
    name = re.sub(r'\s+', ' ', name)
    name = name.strip(' .')
    return name

def load_cache():
    """Load cached album data if valid"""
    try:
        if os.path.exists(CACHE_FILE):
            with open(CACHE_FILE, "r") as f:
                cache = json.load(f)

            # Check cache age
            cached_time = datetime.fromisoformat(cache.get("timestamp", "2000-01-01"))
            age = datetime.now() - cached_time

            if age < timedelta(hours=CACHE_MAX_AGE_HOURS) and not FORCE_REFRESH:
                log(f"Using cached album data ({len(cache.get('albums', []))} albums, {age.seconds // 3600}h old)", Colors.CYAN)
                return cache.get("albums", [])
            else:
                log(f"Cache expired ({age.seconds // 3600}h old), will refresh", Colors.YELLOW)
    except Exception as e:
        log(f"Error loading cache: {e}", Colors.RED)
    return None

def save_cache(albums):
    """Save album data to cache file"""
    try:
        cache = {
            "timestamp": datetime.now().isoformat(),
            "albums": albums
        }
        with open(CACHE_FILE, "w") as f:
            json.dump(cache, f)
        log(f"Cached {len(albums)} albums", Colors.GREEN)
    except Exception as e:
        log(f"Error saving cache: {e}", Colors.RED)

def load_correct_folders():
    """Load set of album IDs with already-correct folder names"""
    correct = set()
    try:
        if os.path.exists(CORRECT_FILE):
            with open(CORRECT_FILE, "r") as f:
                for line in f:
                    line = line.strip()
                    if line.isdigit():
                        correct.add(int(line))
            log(f"Loaded {len(correct)} already-correct albums", Colors.CYAN)
    except Exception as e:
        log(f"Error loading correct folders: {e}", Colors.RED)
    return correct

def save_correct_folder(album_id):
    """Mark an album as having correct folder name"""
    try:
        with open(CORRECT_FILE, "a") as f:
            f.write(f"{album_id}\n")
            f.flush()
    except:
        pass

def clear_correct_folders():
    """Clear the correct folders list (for full re-check)"""
    try:
        if os.path.exists(CORRECT_FILE):
            os.remove(CORRECT_FILE)
        log("Cleared correct folders list", Colors.MAGENTA)
    except:
        pass

def fetch_albums_from_api():
    """Fetch all albums from Lidarr API with retry logic"""
    log("Fetching all albums from Lidarr API...", Colors.YELLOW)

    headers = {"X-Api-Key": API_KEY}
    url = f"{LIDARR_URL}/api/v1/album"

    max_retries = 3
    timeout = 300  # 5 minutes

    for attempt in range(1, max_retries + 1):
        try:
            log(f"  Attempt {attempt}/{max_retries} (timeout: {timeout}s)...", Colors.CYAN)
            response = requests.get(url, headers=headers, timeout=timeout)

            if response.status_code != 200:
                log(f"Error fetching albums: {response.status_code}", Colors.RED)
                return []

            albums = response.json()
            log(f"Fetched {len(albums)} albums from API", Colors.GREEN)
            return albums

        except requests.exceptions.Timeout:
            log(f"  Timeout on attempt {attempt}", Colors.YELLOW)
            if attempt < max_retries:
                log(f"  Retrying in 10 seconds...", Colors.YELLOW)
                import time
                time.sleep(10)
            else:
                log(f"All {max_retries} attempts failed - timeout", Colors.RED)
                return []

        except Exception as e:
            log(f"Error: {e}", Colors.RED)
            return []

    return []

def get_all_albums():
    """Get albums from cache or API"""
    # Try cache first
    albums = load_cache()

    if albums is None:
        # Fetch from API and cache
        albums = fetch_albums_from_api()
        if albums:
            save_cache(albums)

    return albums

def build_expected_folder_name(album, artist_name):
    """Build the expected folder name based on naming convention"""
    album_type = album.get("albumType", "Album")
    title = album.get("title", "Unknown")

    release_date = album.get("releaseDate", "")
    year = release_date[:4] if release_date else "Unknown"

    # Format: Artist - Type - Year Title
    folder_name = f"{artist_name} - {album_type} - {year} {title}"
    return sanitize_filename(folder_name)

def rescan_artist(artist_id):
    """Trigger Lidarr to rescan an artist"""
    headers = {"X-Api-Key": API_KEY}
    url = f"{LIDARR_URL}/api/v1/command"

    payload = {
        "name": "RefreshArtist",
        "artistId": artist_id
    }

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=30)
        return response.status_code == 201
    except:
        return False

def main():
    print(f"\n{Colors.BOLD}{Colors.MAGENTA}{'='*60}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.MAGENTA}  Lidarr Folder Renamer{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.MAGENTA}  Format: Artist - Type - Year Title{Colors.RESET}")
    if DRY_RUN:
        print(f"{Colors.BOLD}{Colors.YELLOW}  *** DRY RUN MODE - No changes will be made ***{Colors.RESET}")
    if FORCE_REFRESH:
        print(f"{Colors.BOLD}{Colors.YELLOW}  *** FORCE REFRESH - Ignoring cache ***{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.MAGENTA}{'='*60}{Colors.RESET}\n")

    # Get albums (from cache or API)
    albums = get_all_albums()
    if not albums:
        log("No albums found!", Colors.RED)
        return

    # Load already-correct album IDs
    correct_ids = load_correct_folders()

    # If force refresh, clear the correct list too
    if FORCE_REFRESH:
        clear_correct_folders()
        correct_ids = set()

    renamed_count = 0
    skipped_count = 0
    already_correct_count = 0
    error_count = 0
    artists_to_rescan = set()

    for album in albums:
        try:
            album_id = album.get("id")

            # Skip if already marked correct
            if album_id in correct_ids:
                already_correct_count += 1
                continue

            artist_data = album.get("artist", {})
            artist_id = artist_data.get("id")
            artist_name = artist_data.get("artistName", "Unknown Artist")
            artist_path = artist_data.get("path", "")
            album_title = album.get("title", "Unknown")

            if not artist_path:
                skipped_count += 1
                continue

            # Build expected folder name
            expected_folder = build_expected_folder_name(album, artist_name)
            expected_path = os.path.join(artist_path, expected_folder)

            # Check if artist path exists
            if not os.path.exists(artist_path):
                skipped_count += 1
                continue

            # Look for a folder containing the album title
            current_folder = None
            current_path = None

            try:
                for folder in os.listdir(artist_path):
                    folder_path = os.path.join(artist_path, folder)
                    if os.path.isdir(folder_path):
                        if album_title.lower() in folder.lower():
                            current_folder = folder
                            current_path = folder_path
                            break
            except PermissionError:
                skipped_count += 1
                continue

            if not current_path:
                skipped_count += 1
                continue

            # Check if rename is needed
            if current_folder == expected_folder:
                # Already correct - save to skip next time
                save_correct_folder(album_id)
                skipped_count += 1
                continue

            # Rename needed
            log(f"  {artist_name} - {album_title}", Colors.CYAN)
            log(f"    Current: {current_folder}", Colors.YELLOW)
            log(f"    New:     {expected_folder}", Colors.GREEN)

            if not DRY_RUN:
                try:
                    if os.path.exists(expected_path):
                        log(f"    ERROR: Destination already exists!", Colors.RED)
                        error_count += 1
                        continue

                    os.rename(current_path, expected_path)
                    log(f"    Renamed successfully!", Colors.GREEN)
                    renamed_count += 1
                    artists_to_rescan.add(artist_id)
                    # Mark as correct now
                    save_correct_folder(album_id)
                except Exception as e:
                    log(f"    ERROR: {e}", Colors.RED)
                    error_count += 1
            else:
                renamed_count += 1

        except Exception as e:
            log(f"  Error processing album: {e}", Colors.RED)
            error_count += 1

    # Rescan affected artists
    if not DRY_RUN and artists_to_rescan:
        log(f"\nRescanning {len(artists_to_rescan)} affected artists...", Colors.YELLOW)
        for artist_id in artists_to_rescan:
            rescan_artist(artist_id)

    # Summary
    print(f"\n{Colors.BOLD}{Colors.MAGENTA}{'='*60}{Colors.RESET}")
    log(f"Summary:", Colors.MAGENTA)
    log(f"  Renamed:         {renamed_count}", Colors.GREEN)
    log(f"  Already correct: {already_correct_count}", Colors.CYAN)
    log(f"  Skipped:         {skipped_count}", Colors.RESET)
    log(f"  Errors:          {error_count}", Colors.RED if error_count > 0 else Colors.RESET)
    print(f"{Colors.BOLD}{Colors.MAGENTA}{'='*60}{Colors.RESET}\n")

if __name__ == "__main__":
    # Parse command line args
    for arg in sys.argv[1:]:
        if arg == "--dry-run":
            DRY_RUN = True
        elif arg == "--refresh":
            FORCE_REFRESH = True
        elif arg == "--help":
            print(__doc__)
            sys.exit(0)
        else:
            print(f"Unknown option: {arg}")
            print("Use --help for usage information")
            sys.exit(1)

    try:
        main()
    except KeyboardInterrupt:
        print(f"\n{Colors.YELLOW}Script interrupted by user{Colors.RESET}")
        sys.exit(0)
    except Exception as e:
        log(f"Error: {e}", Colors.RED)
        sys.exit(1)
