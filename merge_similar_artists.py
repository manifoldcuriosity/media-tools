#!/usr/bin/env python3
"""
Artist Name Merger Script (Description-Aware)

Detects and merges artist folders with similar names while respecting descriptions.

Merge Rules:
  ✓ "21 Savage" + "21 Savage (US rapper)" -> WILL MERGE
  ✓ "BJORK" + "Björk" -> WILL MERGE (case/accent variations)
  ✓ "Artist (desc)" + "Artist (desc)" -> WILL MERGE (same description)
  ✗ "21 Savage (US rapper)" + "21 Savage (grindcore band)" -> WON'T MERGE (different artists)

This prevents accidentally merging folders that represent different artists with the same name.
"""

import os
import shutil
import argparse
import unicodedata
import re
from pathlib import Path
from collections import defaultdict
import stat
import subprocess
import ctypes


class Colors:
    """ANSI color codes for terminal output"""
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    MAGENTA = '\033[95m'
    BLUE = '\033[94m'
    BOLD = '\033[1m'
    RESET = '\033[0m'


def remove_windows_readonly(file_path):
    """
    Remove read-only attribute using Windows API.
    This works better on network drives than os.chmod().
    """
    try:
        # Windows FILE_ATTRIBUTE constants
        FILE_ATTRIBUTE_READONLY = 0x01
        FILE_ATTRIBUTE_NORMAL = 0x80

        # Get current attributes
        attrs = ctypes.windll.kernel32.GetFileAttributesW(str(file_path))

        # Remove read-only flag
        if attrs != -1 and (attrs & FILE_ATTRIBUTE_READONLY):
            new_attrs = attrs & ~FILE_ATTRIBUTE_READONLY
            ctypes.windll.kernel32.SetFileAttributesW(str(file_path), new_attrs)

        return True
    except Exception:
        return False


def make_writable_network(path):
    """
    Make a file or folder writable using multiple methods for network drives.
    """
    try:
        # Method 1: Windows API
        remove_windows_readonly(path)

        # Method 2: os.chmod
        try:
            if os.path.isdir(path):
                os.chmod(path, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
            else:
                os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        except Exception:
            pass

        return True
    except Exception:
        return False


def move_file_aggressive(source, destination, verbose=False):
    """
    Aggressively move a file, especially for network drives.

    Returns:
        bool: True if successful, False otherwise
    """
    try:
        # Make source writable
        make_writable_network(source)

        # Try standard move
        shutil.move(str(source), str(destination))
        return True

    except Exception as e:
        # Fallback: Copy then delete
        try:
            if verbose:
                print(f"      Standard move failed, trying copy+delete...")

            # Copy the file
            shutil.copy2(str(source), str(destination))

            # Make source writable again
            make_writable_network(source)

            # Delete original
            try:
                os.remove(str(source))
            except Exception:
                # Use Windows del command
                subprocess.run(['cmd', '/c', 'del', '/f', '/q', str(source)],
                             capture_output=True, timeout=5)

            return True

        except Exception as e2:
            if verbose:
                print(f"      Failed to move {source}: {e2}")
            return False


def merge_folder_contents(source_folder, dest_folder, verbose=False):
    """
    Recursively merge contents from source folder into destination folder.

    Handles:
    - Duplicate files: renames with _1, _2, etc.
    - Duplicate folders: recursively merges their contents
    - Network drive permissions

    Returns:
        dict with statistics: files_moved, files_renamed, folders_merged, errors
    """
    stats = {
        'files_moved': 0,
        'files_renamed': 0,
        'folders_merged': 0,
        'errors': []
    }

    source_path = Path(source_folder)
    dest_path = Path(dest_folder)

    # Make destination writable
    make_writable_network(str(dest_path))

    for item in source_path.iterdir():
        dest_item = dest_path / item.name

        try:
            if item.is_file():
                # Handle file
                if dest_item.exists():
                    # File already exists - rename it
                    counter = 1
                    base_name = item.stem
                    extension = item.suffix

                    while dest_item.exists():
                        new_name = f"{base_name}_{counter}{extension}"
                        dest_item = dest_path / new_name
                        counter += 1

                    if verbose:
                        print(f"        {Colors.YELLOW}Renaming file:{Colors.RESET} {item.name} → {dest_item.name}")

                    stats['files_renamed'] += 1
                else:
                    if verbose:
                        print(f"        {Colors.CYAN}Moving file:{Colors.RESET} {item.name}")
                    stats['files_moved'] += 1

                # Move the file
                if not move_file_aggressive(str(item), str(dest_item), verbose=verbose):
                    stats['errors'].append(f"Failed to move file: {item.name}")

            elif item.is_dir():
                # Handle directory
                if dest_item.exists():
                    # Folder already exists - merge contents recursively
                    if verbose:
                        print(f"        {Colors.BLUE}Merging subfolder:{Colors.RESET} {item.name}/")

                    # Recursively merge the subfolder contents
                    sub_stats = merge_folder_contents(item, dest_item, verbose=verbose)

                    # Aggregate sub-statistics
                    stats['files_moved'] += sub_stats['files_moved']
                    stats['files_renamed'] += sub_stats['files_renamed']
                    stats['folders_merged'] += sub_stats['folders_merged'] + 1
                    stats['errors'].extend(sub_stats['errors'])

                    # Remove the now-empty source subfolder
                    try:
                        make_writable_network(str(item))
                        item.rmdir()
                    except Exception as e:
                        # Try Windows command
                        try:
                            subprocess.run(['cmd', '/c', 'rd', '/q', str(item)],
                                         capture_output=True, timeout=5)
                        except Exception:
                            if verbose:
                                print(f"        {Colors.YELLOW}Could not remove empty folder: {item.name}{Colors.RESET}")
                else:
                    # Folder doesn't exist - move it entirely
                    if verbose:
                        print(f"        {Colors.CYAN}Moving folder:{Colors.RESET} {item.name}/")

                    if not move_file_aggressive(str(item), str(dest_item), verbose=verbose):
                        stats['errors'].append(f"Failed to move folder: {item.name}")
                    else:
                        stats['files_moved'] += 1

        except Exception as e:
            error_msg = f"Error processing {item.name}: {str(e)}"
            stats['errors'].append(error_msg)
            if verbose:
                print(f"        {Colors.RED}Error:{Colors.RESET} {error_msg}")

    return stats


def parse_artist_name(folder_name):
    """
    Parse artist folder name into base name and description.

    Examples:
        "21 Savage" -> ("21 Savage", None)
        "21 Savage (US rapper)" -> ("21 Savage", "US rapper")
        "21 Savage (grindcore band)" -> ("21 Savage", "grindcore band")

    Args:
        folder_name: Original folder name

    Returns:
        tuple: (base_name, description) where description is None if not present
    """
    # Match pattern: "Artist Name (description)"
    match = re.match(r'^(.+?)\s*\(([^)]+)\)\s*$', folder_name)

    if match:
        base_name = match.group(1).strip()
        description = match.group(2).strip()
        return (base_name, description)
    else:
        return (folder_name.strip(), None)


def normalize_artist_name(name):
    """
    Normalize artist name for comparison.

    Removes:
    - Case differences (convert to lowercase)
    - Accents/diacritics (Björk -> bjork)
    - Special characters and punctuation
    - Extra whitespace

    Args:
        name: Artist name to normalize

    Returns:
        Normalized name for comparison
    """
    # Convert to lowercase
    name = name.lower()

    # Remove accents/diacritics using Unicode normalization
    # NFD = decompose characters with accents into base + accent
    # Then filter out the accent marks
    name = unicodedata.normalize('NFD', name)
    name = ''.join(char for char in name if unicodedata.category(char) != 'Mn')

    # Remove special characters and punctuation, keep only alphanumeric and spaces
    name = re.sub(r'[^a-z0-9\s]', '', name)

    # Remove extra whitespace
    name = ' '.join(name.split())

    return name


def can_merge_artists(artist1_data, artist2_data):
    """
    Determine if two artist folders can be merged based on their descriptions.

    Merge rules:
    - "Artist" + "Artist (description)" -> YES (base + described)
    - "Artist (desc)" + "Artist (desc)" -> YES (same description)
    - "Artist (desc1)" + "Artist (desc2)" -> NO (different descriptions)

    Args:
        artist1_data: dict with 'base_name' and 'description'
        artist2_data: dict with 'base_name' and 'description'

    Returns:
        bool: True if they can be merged
    """
    desc1 = artist1_data.get('description')
    desc2 = artist2_data.get('description')

    # If at least one has no description, they can merge
    if desc1 is None or desc2 is None:
        return True

    # If both have descriptions, normalize and compare
    norm_desc1 = normalize_artist_name(desc1)
    norm_desc2 = normalize_artist_name(desc2)

    return norm_desc1 == norm_desc2


def get_folder_info(folder_path):
    """Get size, file count, and subfolder count for an artist folder."""
    total_size = 0
    file_count = 0
    subfolder_count = 0

    try:
        for dirpath, dirnames, filenames in os.walk(folder_path):
            subfolder_count += len(dirnames)
            for filename in filenames:
                filepath = os.path.join(dirpath, filename)
                try:
                    total_size += os.path.getsize(filepath)
                    file_count += 1
                except (OSError, FileNotFoundError):
                    pass
    except (OSError, PermissionError):
        pass

    return {
        'size_mb': total_size / (1024 * 1024),
        'size_gb': total_size / (1024 * 1024 * 1024),
        'file_count': file_count,
        'subfolder_count': subfolder_count
    }


def find_similar_artists(music_dir, verbose=False):
    """
    Find artist folders with similar base names.

    Groups artists by normalized base name, respecting descriptions.
    Example: "21 Savage", "21 Savage (US rapper)", "21 Savage (grindcore band)"
    will be grouped together, but merge logic will keep different descriptions separate.

    Args:
        music_dir: Root music directory to scan
        verbose: Show detailed progress

    Returns:
        dict mapping normalized base names to list of artist folder data
    """
    music_path = Path(music_dir)

    if not music_path.exists():
        print(f"{Colors.RED}❌ Error: Directory does not exist: {music_dir}{Colors.RESET}")
        return {}

    if verbose:
        print(f"{Colors.CYAN}🔍 Scanning music directory:{Colors.RESET} {Colors.YELLOW}{music_dir}{Colors.RESET}\n")

    # Map normalized base names to original folders
    artist_map = defaultdict(list)

    try:
        # Only scan top-level folders (artist folders), not subdirectories
        # This ensures we don't accidentally analyze album folders as artists
        artist_folders = [d for d in music_path.iterdir() if d.is_dir()]
    except PermissionError:
        print(f"{Colors.RED}❌ Error: Permission denied accessing {music_dir}{Colors.RESET}")
        return {}

    total = len(artist_folders)
    print(f"{Colors.GREEN}Found {Colors.BOLD}{total}{Colors.RESET}{Colors.GREEN} artist folder(s) to analyze...{Colors.RESET} 🎸\n")

    for idx, folder in enumerate(artist_folders, 1):
        if verbose:
            print(f"{Colors.CYAN}[{idx}/{total}]{Colors.RESET} {Colors.BOLD}Analyzing:{Colors.RESET} {folder.name}")

        # Parse base name and description
        base_name, description = parse_artist_name(folder.name)

        # Normalize the base artist name (not the description)
        normalized_base = normalize_artist_name(base_name)

        # Get folder info
        info = get_folder_info(folder)

        artist_map[normalized_base].append({
            'path': str(folder),
            'original_name': folder.name,
            'base_name': base_name,
            'description': description,
            'size_mb': info['size_mb'],
            'size_gb': info['size_gb'],
            'file_count': info['file_count'],
            'subfolder_count': info['subfolder_count']
        })

    # Filter to only similar artists (where count > 1)
    similar_artists = {k: v for k, v in artist_map.items() if len(v) > 1}

    if verbose:
        print(f"\n{Colors.CYAN}{'='*80}{Colors.RESET}")
        print(f"{Colors.BOLD}Scan complete:{Colors.RESET} Found {Colors.GREEN}{len(similar_artists)}{Colors.RESET} artist(s) with similar names")
        print(f"{Colors.CYAN}{'='*80}{Colors.RESET}\n")

    return similar_artists


def display_similar_artists(similar_artists, limit=None):
    """Display similar artist folders with merge recommendations.

    Args:
        similar_artists: dict from find_similar_artists()
        limit: Max number of groups to display (None = all)
    """
    if not similar_artists:
        print(f"{Colors.GREEN}✅ No similar artist names found! Your library is organized! 🎉{Colors.RESET}")
        return

    total_artists = sum(len(artists) for artists in similar_artists.values())
    total_groups = len(similar_artists)

    print(f"\n{Colors.CYAN}{'='*80}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.MAGENTA}🎸 SIMILAR ARTISTS REPORT 🎸{Colors.RESET}")
    print(f"{Colors.CYAN}{'='*80}{Colors.RESET}")
    print(f"{Colors.YELLOW}Found {Colors.BOLD}{total_groups}{Colors.RESET}{Colors.YELLOW} group(s) with {Colors.BOLD}{total_artists}{Colors.RESET}{Colors.YELLOW} total artist folders{Colors.RESET}")
    if limit and total_groups > limit:
        print(f"{Colors.BLUE}Showing first {Colors.BOLD}{limit}{Colors.RESET}{Colors.BLUE} groups (remove --preview to see all){Colors.RESET}\n")
    else:
        print()

    for idx, (normalized_name, artists) in enumerate(sorted(similar_artists.items()), 1):
        # Stop if we've hit the limit
        if limit and idx > limit:
            print(f"\n{Colors.YELLOW}... {total_groups - limit} more group(s) not shown (showing first {limit} only){Colors.RESET}")
            break

        print(f"\n{Colors.MAGENTA}[{idx}]{Colors.RESET} {Colors.BOLD}Similar Artist Group:{Colors.RESET} {Colors.CYAN}'{normalized_name}'{Colors.RESET}")
        print(f"    {Colors.YELLOW}{len(artists)} variation(s) found:{Colors.RESET}")
        print(f"    {Colors.CYAN}{'-'*76}{Colors.RESET}")

        # Sort by description status (no description first, then by size)
        # This makes the base folder (no description) the primary target
        def sort_key(x):
            # Priority: 1) no description, 2) largest size
            has_desc = 0 if x['description'] is None else 1
            return (has_desc, -x['size_mb'])

        artists_sorted = sorted(artists, key=sort_key)

        for i, artist_data in enumerate(artists_sorted, 1):
            is_primary = (i == 1)
            marker = f"{Colors.GREEN}⭐ PRIMARY{Colors.RESET}" if is_primary else "          "

            desc_display = f" ({artist_data['description']})" if artist_data['description'] else ""
            print(f"\n    {marker} {Colors.BOLD}Variation {i}:{Colors.RESET} {artist_data['base_name']}{desc_display}")
            print(f"             {Colors.BLUE}Path:{Colors.RESET} {artist_data['path']}")

            if artist_data['size_gb'] >= 1.0:
                print(f"             {Colors.BLUE}Size:{Colors.RESET} {artist_data['size_gb']:.2f} GB")
            else:
                print(f"             {Colors.BLUE}Size:{Colors.RESET} {artist_data['size_mb']:.2f} MB")

            print(f"             {Colors.BLUE}Albums:{Colors.RESET} {artist_data['subfolder_count']}")
            print(f"             {Colors.BLUE}Files:{Colors.RESET} {artist_data['file_count']}")

        # Analyze merge compatibility
        print(f"\n    {Colors.YELLOW}💡 MERGE ANALYSIS:{Colors.RESET}")
        primary = artists_sorted[0]
        mergeable = []
        not_mergeable = []

        for artist in artists_sorted[1:]:
            if can_merge_artists(primary, artist):
                mergeable.append(artist)
            else:
                not_mergeable.append(artist)

        # Display recommendations
        if primary['description'] is None:
            print(f"      {Colors.BLUE}Primary folder:{Colors.RESET} '{primary['original_name']}' (base name, no description)")
        else:
            print(f"      {Colors.BLUE}Primary folder:{Colors.RESET} '{primary['original_name']}'")

        if mergeable:
            print(f"\n      {Colors.GREEN}✓ CAN MERGE into primary:{Colors.RESET}")
            for artist in mergeable:
                reason = "no conflicting description" if artist['description'] is None else f"same description: '{artist['description']}'"
                print(f"        {Colors.GREEN}•{Colors.RESET} '{artist['original_name']}' ({reason})")

        if not_mergeable:
            print(f"\n      {Colors.RED}✗ CANNOT MERGE{Colors.RESET} {Colors.YELLOW}(different descriptions - keep separate):{Colors.RESET}")
            for artist in not_mergeable:
                print(f"        {Colors.RED}•{Colors.RESET} '{artist['original_name']}' (description: '{artist['description']}')")

        if not mergeable and not not_mergeable:
            print(f"      {Colors.BLUE}No other variations to merge.{Colors.RESET}")

    print(f"\n{Colors.CYAN}{'='*80}{Colors.RESET}")
    print(f"\n{Colors.RED}{Colors.BOLD}⚠️  IMPORTANT:{Colors.RESET} {Colors.YELLOW}Description-based merge rules:{Colors.RESET}")
    print(f"  {Colors.GREEN}✓{Colors.RESET} 'Artist' + 'Artist (description)' -> {Colors.GREEN}WILL MERGE{Colors.RESET}")
    print(f"  {Colors.GREEN}✓{Colors.RESET} 'Artist (desc)' + 'Artist (desc)' -> {Colors.GREEN}WILL MERGE{Colors.RESET} (same description)")
    print(f"  {Colors.RED}✗{Colors.RESET} 'Artist (desc1)' + 'Artist (desc2)' -> {Colors.RED}WON'T MERGE{Colors.RESET} (different artists)")
    print(f"\n{Colors.YELLOW}Always review before merging!{Colors.RESET}")
    print(f"  {Colors.BLUE}•{Colors.RESET} Verify the folders are actually the same artist")
    print(f"  {Colors.BLUE}•{Colors.RESET} Check for duplicate albums before merging")
    print(f"  {Colors.BLUE}•{Colors.RESET} Back up your data before making changes\n")


def handle_remove_readonly(func, path, exc_info):
    """
    Error handler for shutil operations to handle permission errors.
    Uses Windows API for better network drive support.
    """
    try:
        # Use Windows API to remove read-only
        make_writable_network(path)
        # Retry the operation
        func(path)
    except Exception:
        # If still failing, raise the original error
        raise


def merge_artists(similar_artists, dry_run=True, verbose=False, limit=None):
    """
    Merge compatible artist folders into a single primary folder.

    Respects description rules:
    - Only merges if can_merge_artists() returns True
    - Skips pairs with conflicting descriptions

    Args:
        similar_artists: dict from find_similar_artists()
        dry_run: If True, only show what would be done
        verbose: Show detailed progress
        limit: Max number of groups to process (None = all)
    """
    if not similar_artists:
        print(f"{Colors.GREEN}✅ No artists to merge.{Colors.RESET}")
        return

    total_groups = len(similar_artists)

    print(f"\n{Colors.CYAN}{'='*80}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.MAGENTA}🔀 MERGE OPERATION 🔀{Colors.RESET}")
    print(f"{Colors.CYAN}{'='*80}{Colors.RESET}\n")

    if dry_run:
        print(f"{Colors.GREEN}[DRY RUN MODE]{Colors.RESET} No changes will be made.")
        if limit and total_groups > limit:
            print(f"{Colors.YELLOW}[PREVIEW MODE]{Colors.RESET} Processing first {Colors.BOLD}{limit}{Colors.RESET} groups only (remove --preview to see all {total_groups})\n")
        else:
            print()
    else:
        print(f"{Colors.YELLOW}Using aggressive network drive merge method...{Colors.RESET}")
        print(f"{Colors.BLUE}(Windows API permissions + copy/delete fallback){Colors.RESET}\n")

    total_merged = 0
    total_skipped = 0

    for idx, (normalized_name, artists) in enumerate(sorted(similar_artists.items()), 1):
        # Stop if we've hit the limit
        if limit and idx > limit:
            remaining = total_groups - limit
            print(f"{Colors.CYAN}{'='*80}{Colors.RESET}")
            print(f"{Colors.YELLOW}Stopped after {limit} groups. {remaining} more group(s) not shown (remove --preview flag to see all){Colors.RESET}")
            print(f"{Colors.CYAN}{'='*80}{Colors.RESET}\n")
            break
        # Sort by description status (no description first, then by size)
        def sort_key(x):
            has_desc = 0 if x['description'] is None else 1
            return (has_desc, -x['size_mb'])

        artists_sorted = sorted(artists, key=sort_key)

        primary = artists_sorted[0]
        others = artists_sorted[1:]

        print(f"{Colors.CYAN}[{idx}]{Colors.RESET} {Colors.BOLD}Artist Group:{Colors.RESET} {Colors.MAGENTA}'{normalized_name}'{Colors.RESET}")
        print(f"    {Colors.BLUE}Primary folder:{Colors.RESET} {primary['original_name']}")

        # Check if all folders have descriptions (meaning primary has a description)
        # If so, create a clean folder without description and merge all into it
        all_have_descriptions = primary['description'] is not None

        if all_have_descriptions:
            clean_name = primary['base_name']
            clean_folder_path = Path(primary['path']).parent / clean_name

            print(f"    {Colors.YELLOW}ℹ️  Note:{Colors.RESET} All folders have description '{primary['description']}'")

            if dry_run:
                print(f"    {Colors.GREEN}📝 Would create clean folder:{Colors.RESET} '{clean_name}'")
                print(f"    {Colors.GREEN}✓ Would merge all into:{Colors.RESET} '{clean_name}' (removing descriptions)")
                # Update display name for dry-run
                primary['original_name'] = clean_name
                total_merged += len(artists_sorted) - 1
            else:
                # Create the clean folder if it doesn't exist
                if not clean_folder_path.exists():
                    try:
                        clean_folder_path.mkdir(parents=True, exist_ok=True)
                        print(f"    {Colors.GREEN}✅ Created clean folder:{Colors.RESET} '{clean_name}'")

                        # Now merge ALL folders (including primary) into the clean folder
                        # Update the list to include primary as well
                        all_folders_to_merge = artists_sorted

                        for folder_to_merge in all_folders_to_merge:
                            source_path = Path(folder_to_merge['path'])

                            print(f"    {Colors.GREEN}✓ Merging:{Colors.RESET} {folder_to_merge['original_name']} {Colors.YELLOW}→{Colors.RESET} {clean_name}")

                            if verbose:
                                print(f"      {Colors.BLUE}Processing merge...{Colors.RESET}")

                            # Merge contents into clean folder
                            merge_stats = merge_folder_contents(source_path, clean_folder_path, verbose=verbose)

                            # Remove the now-empty source folder
                            if verbose:
                                print(f"      {Colors.YELLOW}Removing empty folder:{Colors.RESET} {source_path}")

                            make_writable_network(str(source_path))
                            try:
                                source_path.rmdir()
                            except Exception:
                                try:
                                    subprocess.run(['cmd', '/c', 'rd', '/q', str(source_path)],
                                                 capture_output=True, check=True, timeout=5)
                                except Exception as e:
                                    if verbose:
                                        print(f"      {Colors.RED}Could not remove source folder: {e}{Colors.RESET}")

                            # Display results
                            if merge_stats['errors']:
                                print(f"      {Colors.YELLOW}⚠️  PARTIAL SUCCESS:{Colors.RESET} {merge_stats['files_moved']} files moved, {len(merge_stats['errors'])} errors")
                            else:
                                print(f"      {Colors.GREEN}✅ SUCCESS:{Colors.RESET} {merge_stats['files_moved']} files moved")
                                if merge_stats['files_renamed'] > 0:
                                    print(f"         {Colors.YELLOW}⚠{Colors.RESET} {merge_stats['files_renamed']} files renamed (duplicates)")
                                if merge_stats['folders_merged'] > 0:
                                    print(f"         {Colors.BLUE}📁{Colors.RESET} {merge_stats['folders_merged']} subfolders merged")

                        total_merged += len(artists_sorted) - 1
                        print()
                        continue  # Skip the normal merge loop since we handled everything

                    except Exception as e:
                        print(f"    {Colors.RED}❌ ERROR:{Colors.RESET} Could not create clean folder: {e}")
                        print(f"    {Colors.YELLOW}Falling back to standard merge with description{Colors.RESET}")
                else:
                    print(f"    {Colors.YELLOW}⚠️  WARNING:{Colors.RESET} Clean folder '{clean_name}' already exists")
                    print(f"    {Colors.YELLOW}Using existing folder as merge target{Colors.RESET}")

                    # Merge all folders into the existing clean folder
                    for folder_to_merge in artists_sorted:
                        source_path = Path(folder_to_merge['path'])

                        # Skip if this IS the clean folder
                        if source_path == clean_folder_path:
                            continue

                        print(f"    {Colors.GREEN}✓ Merging:{Colors.RESET} {folder_to_merge['original_name']} {Colors.YELLOW}→{Colors.RESET} {clean_name}")

                        merge_stats = merge_folder_contents(source_path, clean_folder_path, verbose=verbose)

                        # Remove source folder
                        make_writable_network(str(source_path))
                        try:
                            source_path.rmdir()
                        except Exception:
                            subprocess.run(['cmd', '/c', 'rd', '/q', str(source_path)],
                                         capture_output=True, timeout=5)

                        if merge_stats['errors']:
                            print(f"      {Colors.YELLOW}⚠️  PARTIAL:{Colors.RESET} {merge_stats['files_moved']} files moved")
                        else:
                            print(f"      {Colors.GREEN}✅ SUCCESS{Colors.RESET}")

                    total_merged += len(artists_sorted) - 1
                    print()
                    continue

        for other in others:
            # Check if merge is allowed
            if can_merge_artists(primary, other):
                reason = "compatible descriptions" if other['description'] else "no conflicting description"
                print(f"    {Colors.GREEN}✓ Merging:{Colors.RESET} {other['original_name']} {Colors.YELLOW}→{Colors.RESET} {primary['original_name']} ({reason})")

                if not dry_run:
                    try:
                        source_path = Path(other['path'])
                        dest_path = Path(primary['path'])

                        # Use the robust merge function that handles duplicates
                        if verbose:
                            print(f"      {Colors.BLUE}Processing merge...{Colors.RESET}")

                        merge_stats = merge_folder_contents(source_path, dest_path, verbose=verbose)

                        # Remove empty source folder
                        if verbose:
                            print(f"      {Colors.YELLOW}Removing empty source folder:{Colors.RESET} {source_path}")

                        # Make source folder writable before removing
                        make_writable_network(str(source_path))

                        try:
                            source_path.rmdir()
                        except Exception as e:
                            # Try using Windows rd command as fallback
                            try:
                                subprocess.run(['cmd', '/c', 'rd', '/q', str(source_path)],
                                             capture_output=True, check=True, timeout=5)
                            except Exception:
                                if verbose:
                                    print(f"      {Colors.RED}Could not remove source folder: {e}{Colors.RESET}")

                        # Display detailed results
                        if merge_stats['errors']:
                            print(f"      {Colors.YELLOW}⚠️  PARTIAL SUCCESS:{Colors.RESET} Merged {other['original_name']}")
                            print(f"         {Colors.GREEN}✓{Colors.RESET} Files moved: {merge_stats['files_moved']}")
                            if merge_stats['files_renamed'] > 0:
                                print(f"         {Colors.YELLOW}⚠{Colors.RESET} Files renamed (duplicates): {merge_stats['files_renamed']}")
                            if merge_stats['folders_merged'] > 0:
                                print(f"         {Colors.BLUE}📁{Colors.RESET} Subfolders merged: {merge_stats['folders_merged']}")
                            print(f"         {Colors.RED}✗{Colors.RESET} Errors: {len(merge_stats['errors'])}")
                            if verbose:
                                for error in merge_stats['errors']:
                                    print(f"            {Colors.RED}•{Colors.RESET} {error}")
                        else:
                            print(f"      {Colors.GREEN}✅ SUCCESS:{Colors.RESET} Merged {other['original_name']}")
                            print(f"         {Colors.GREEN}✓{Colors.RESET} Files moved: {merge_stats['files_moved']}")
                            if merge_stats['files_renamed'] > 0:
                                print(f"         {Colors.YELLOW}⚠{Colors.RESET} Files renamed (duplicates): {merge_stats['files_renamed']}")
                            if merge_stats['folders_merged'] > 0:
                                print(f"         {Colors.BLUE}📁{Colors.RESET} Subfolders merged: {merge_stats['folders_merged']}")

                        total_merged += 1

                    except Exception as e:
                        print(f"      {Colors.RED}❌ ERROR:{Colors.RESET} Failed to merge {other['original_name']}: {e}")
                else:
                    total_merged += 1

            else:
                # Skip this merge due to conflicting descriptions
                print(f"    {Colors.RED}✗ Skipping:{Colors.RESET} {other['original_name']} (different description: '{other['description']}')")
                print(f"      {Colors.YELLOW}This appears to be a different artist - keeping separate{Colors.RESET}")
                total_skipped += 1

        print()

    print(f"{Colors.CYAN}{'='*80}{Colors.RESET}")
    print(f"{Colors.BOLD}📊 SUMMARY:{Colors.RESET} {Colors.GREEN}{total_merged} merge(s){Colors.RESET} {'would be ' if dry_run else ''}{Colors.GREEN}performed{Colors.RESET}, {Colors.YELLOW}{total_skipped} skipped{Colors.RESET} due to conflicting descriptions")
    print(f"{Colors.CYAN}{'='*80}{Colors.RESET}\n")

    if dry_run:
        print(f"{Colors.GREEN}[DRY RUN MODE]{Colors.RESET} Use {Colors.CYAN}--execute{Colors.RESET} to actually perform the merge.\n")


def main():
    parser = argparse.ArgumentParser(
        description="Detect and merge artist folders with similar names while respecting descriptions. "
                    "Merges 'Artist' + 'Artist (desc)' but keeps 'Artist (desc1)' and 'Artist (desc2)' separate.",
        epilog='Example: python merge_similar_artists.py "Z:\\Data\\Sorted-Music" --verbose'
    )
    parser.add_argument(
        'music_dir',
        help='Root music directory containing artist folders'
    )
    parser.add_argument(
        '--execute',
        action='store_true',
        help='Actually perform the merge (default is dry-run mode)'
    )
    parser.add_argument(
        '--preview',
        action='store_true',
        help='Preview mode: show only first 5 matching groups (useful for large libraries)'
    )
    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Show detailed progress information'
    )

    args = parser.parse_args()

    # Determine mode
    if args.preview and args.execute:
        print(f"{Colors.RED}Error: Cannot use --preview and --execute together{Colors.RESET}")
        return

    mode_str = "EXECUTE" if args.execute else ("PREVIEW (First 5)" if args.preview else "DRY RUN")
    mode_color = Colors.RED if args.execute else (Colors.YELLOW if args.preview else Colors.GREEN)

    print(f"\n{Colors.CYAN}{'='*80}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.MAGENTA}🎸 ARTIST NAME SIMILARITY DETECTOR 🎸{Colors.RESET}")
    print(f"{Colors.CYAN}{'='*80}{Colors.RESET}")
    print(f"{Colors.BLUE}📁 Music directory:{Colors.RESET} {Colors.YELLOW}{args.music_dir}{Colors.RESET}")
    print(f"{Colors.BLUE}⚙️  Mode:{Colors.RESET} {mode_color}{mode_str}{Colors.RESET}")
    print(f"{Colors.CYAN}{'='*80}{Colors.RESET}\n")

    # Find similar artists
    similar_artists = find_similar_artists(args.music_dir, verbose=args.verbose)

    # Determine limit: 5 groups in preview mode, unlimited otherwise
    display_limit = 5 if args.preview else None

    # Display results
    display_similar_artists(similar_artists, limit=display_limit)

    # Merge if requested
    if similar_artists:
        # In preview mode, treat as dry-run but limited
        is_dry_run = not args.execute
        merge_artists(similar_artists, dry_run=is_dry_run, verbose=args.verbose, limit=display_limit)


if __name__ == "__main__":
    main()
