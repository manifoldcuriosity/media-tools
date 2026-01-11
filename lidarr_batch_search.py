#!/usr/bin/env python3
"""
Lidarr Batch Search Script
Searches for missing albums in reverse chronological order (newest first)
in batches of 15 with a 15-minute delay between batches.

Features:
- State tracking: skips already-processed albums
- Auto-restart: when complete, clears state and starts fresh
- Persistent logging to file
"""

import requests
import time
import sys
import os
from datetime import datetime, timedelta

# Configuration
LIDARR_URL = "http://192.168.86.123:8686"
API_KEY = "640dfc791e6e45de987e7b921533f202"
BATCH_SIZE = 15
DELAY_MINUTES = 15

# File paths
BASE_PATH = "/mnt/user/appdata/lidarr"
LOG_FILE = f"{BASE_PATH}/batch_search.log"
PROCESSED_FILE = f"{BASE_PATH}/batch_search_processed.txt"
PAUSE_FILE = f"{BASE_PATH}/batch_search_pause.flag"
RESTART_DELAY_MINUTES = 60  # Wait time before restarting from scratch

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
    # Print to console with colors
    print(f"{Colors.CYAN}[{timestamp}]{Colors.RESET} {color}{message}{Colors.RESET}", flush=True)
    # Write to log file without colors
    try:
        with open(LOG_FILE, "a") as f:
            f.write(f"[{timestamp}] {message}\n")
            f.flush()
    except:
        pass

def check_pause():
    """Check if pause flag exists and wait until it's removed"""
    if os.path.exists(PAUSE_FILE):
        log("Pause flag detected - waiting for folder renamer to complete...", Colors.YELLOW)
        while os.path.exists(PAUSE_FILE):
            time.sleep(10)
        log("Pause flag removed - resuming...", Colors.GREEN)

def load_processed_ids():
    """Load set of already-processed album IDs from file"""
    processed = set()
    try:
        if os.path.exists(PROCESSED_FILE):
            with open(PROCESSED_FILE, "r") as f:
                for line in f:
                    line = line.strip()
                    if line.isdigit():
                        processed.add(int(line))
            log(f"Loaded {len(processed)} previously processed album IDs", Colors.CYAN)
    except Exception as e:
        log(f"Error loading processed IDs: {e}", Colors.RED)
    return processed

def save_processed_id(album_id):
    """Append a processed album ID to the state file"""
    try:
        with open(PROCESSED_FILE, "a") as f:
            f.write(f"{album_id}\n")
            f.flush()
    except:
        pass

def clear_processed_ids():
    """Clear the processed IDs file to start fresh"""
    try:
        if os.path.exists(PROCESSED_FILE):
            os.remove(PROCESSED_FILE)
        log("Cleared processed IDs - starting fresh", Colors.MAGENTA)
    except Exception as e:
        log(f"Error clearing processed IDs: {e}", Colors.RED)

def get_missing_albums():
    """Fetch all missing/wanted albums from Lidarr"""
    log("Fetching missing albums from Lidarr...", Colors.YELLOW)

    headers = {"X-Api-Key": API_KEY}
    url = f"{LIDARR_URL}/api/v1/wanted/missing"

    all_albums = []
    page = 1
    page_size = 100

    while True:
        params = {
            "page": page,
            "pageSize": page_size,
            "sortKey": "releaseDate",
            "sortDirection": "descending"
        }

        try:
            response = requests.get(url, headers=headers, params=params, timeout=60)
        except requests.exceptions.RequestException as e:
            log(f"Network error fetching albums: {e}", Colors.RED)
            return all_albums

        if response.status_code != 200:
            log(f"Error fetching albums: {response.status_code} - {response.text}", Colors.RED)
            return all_albums

        data = response.json()
        records = data.get("records", [])

        if len(records) == 0:
            log(f"  No more records on page {page}, stopping fetch.", Colors.YELLOW)
            break

        all_albums.extend(records)

        total_records = data.get("totalRecords", 0)
        log(f"  Fetched page {page}: {len(records)} albums (Total: {len(all_albums)}/{total_records})", Colors.RESET)

        if len(all_albums) >= total_records or page >= 200:
            break

        page += 1

    log(f"Found {len(all_albums)} missing albums", Colors.GREEN)
    return all_albums

def search_album(album_id):
    """Trigger a search for a specific album"""
    headers = {"X-Api-Key": API_KEY}
    url = f"{LIDARR_URL}/api/v1/command"

    payload = {
        "name": "AlbumSearch",
        "albumIds": [album_id]
    }

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=30)
        return response.status_code == 201
    except requests.exceptions.RequestException as e:
        log(f"Network error triggering search: {e}", Colors.RED)
        return False

def format_date(date_str):
    """Format release date for display"""
    if not date_str:
        return "Unknown"
    try:
        dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d")
    except:
        return date_str[:10] if len(date_str) >= 10 else date_str

def run_batch_search():
    """Run one complete pass through all missing albums"""
    print(f"\n{Colors.BOLD}{Colors.MAGENTA}{'='*60}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.MAGENTA}  Lidarr Batch Search - Missing Albums{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.MAGENTA}  Batch Size: {BATCH_SIZE} | Delay: {DELAY_MINUTES} minutes{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.MAGENTA}{'='*60}{Colors.RESET}\n")

    # Load previously processed IDs
    processed_ids = load_processed_ids()

    # Get all missing albums
    all_albums = get_missing_albums()

    if not all_albums:
        log("No missing albums found!", Colors.GREEN)
        return 0

    # Filter out already-processed albums
    albums = [a for a in all_albums if a.get("id") not in processed_ids]
    skipped = len(all_albums) - len(albums)

    if skipped > 0:
        log(f"Skipping {skipped} already-processed albums", Colors.CYAN)

    if not albums:
        log("All albums have been processed!", Colors.GREEN)
        return 0

    total_batches = (len(albums) + BATCH_SIZE - 1) // BATCH_SIZE
    log(f"Will process {len(albums)} albums in {total_batches} batches\n", Colors.CYAN)

    processed_count = 0

    # Process in batches
    for batch_num in range(total_batches):
        # Check for pause flag before each batch
        check_pause()

        start_idx = batch_num * BATCH_SIZE
        end_idx = min(start_idx + BATCH_SIZE, len(albums))
        batch = albums[start_idx:end_idx]

        print(f"\n{Colors.BOLD}{Colors.YELLOW}--- Batch {batch_num + 1}/{total_batches} ---{Colors.RESET}")

        for album in batch:
            # Check for pause flag before each album
            check_pause()

            album_id = album.get("id")
            title = album.get("title", "Unknown")
            artist = album.get("artist", {}).get("artistName", "Unknown Artist")
            release_date = format_date(album.get("releaseDate"))

            if search_album(album_id):
                log(f"  Searching: {artist} - {title} ({release_date})", Colors.GREEN)
                save_processed_id(album_id)
                processed_count += 1
            else:
                log(f"  Failed: {artist} - {title}", Colors.RED)

            time.sleep(2)

        # Wait between batches (unless this is the last batch)
        if batch_num < total_batches - 1:
            log(f"\nBatch {batch_num + 1} complete. Waiting {DELAY_MINUTES} minutes before next batch...", Colors.YELLOW)
            next_time = datetime.now() + timedelta(minutes=DELAY_MINUTES)
            log(f"Next batch starts at: {next_time.strftime('%H:%M:%S')}", Colors.CYAN)

            for remaining in range(DELAY_MINUTES * 60, 0, -60):
                mins = remaining // 60
                print(f"\r{Colors.YELLOW}  Time remaining: {mins} minute(s)...{Colors.RESET}", end="", flush=True)
                time.sleep(60)
            print()

    print(f"\n{Colors.BOLD}{Colors.GREEN}{'='*60}{Colors.RESET}")
    log(f"Pass complete! Processed {processed_count} albums.", Colors.GREEN)
    print(f"{Colors.BOLD}{Colors.GREEN}{'='*60}{Colors.RESET}\n")

    return processed_count

def main():
    """Main loop - runs batch search, then restarts from scratch"""
    run_number = 1

    while True:
        log(f"=== Starting Run #{run_number} ===", Colors.MAGENTA)

        processed = run_batch_search()

        if processed == 0:
            # No new albums to process - clear state and wait before restarting
            log(f"No new albums processed. Clearing state and waiting {RESTART_DELAY_MINUTES} minutes before next run...", Colors.YELLOW)
            clear_processed_ids()

            next_time = datetime.now() + timedelta(minutes=RESTART_DELAY_MINUTES)
            log(f"Next run starts at: {next_time.strftime('%H:%M:%S')}", Colors.CYAN)

            for remaining in range(RESTART_DELAY_MINUTES * 60, 0, -60):
                mins = remaining // 60
                print(f"\r{Colors.YELLOW}  Time until next run: {mins} minute(s)...{Colors.RESET}", end="", flush=True)
                time.sleep(60)
            print()
        else:
            # Completed a pass - clear state and start fresh immediately
            log("Completed full pass. Clearing state and starting fresh...", Colors.MAGENTA)
            clear_processed_ids()

        run_number += 1

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n{Colors.YELLOW}Script interrupted by user{Colors.RESET}")
        sys.exit(0)
    except Exception as e:
        log(f"Error: {e}", Colors.RED)
        sys.exit(1)
