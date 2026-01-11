#!/usr/bin/env python3
"""
Script to delete folders that don't contain any music files.
Checks recursively - keeps folders if any subfolder contains music.
"""

import os
import shutil
import argparse
from pathlib import Path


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


# Comprehensive list of music file extensions
MUSIC_EXTENSIONS = {
    '.mp3', '.flac', '.wav', '.m4a', '.aac', '.ogg', '.wma', '.opus',
    '.ape', '.alac', '.aiff', '.aif', '.dsf', '.dff', '.wv', '.tta',
    '.mka', '.mp2', '.mpc', '.ac3', '.dts'
}

def contains_music_files(folder_path, verbose=False):
    """
    Recursively check if a folder or any of its subfolders contain music files.

    Args:
        folder_path: Path object or string of the folder to check
        verbose: If True, print detailed logging

    Returns:
        bool: True if music files are found, False otherwise
    """
    folder_path = Path(folder_path)

    if verbose:
        print(f"  {Colors.CYAN}🔍 Checking:{Colors.RESET} {folder_path}")

    try:
        for item in folder_path.rglob('*'):
            if item.is_file() and item.suffix.lower() in MUSIC_EXTENSIONS:
                if verbose:
                    print(f"    {Colors.GREEN}✓ Found music file:{Colors.RESET} {item.name}")
                return True
    except PermissionError:
        print(f"  {Colors.YELLOW}⚠️  Permission denied:{Colors.RESET} {folder_path}")
        return True  # Keep folders we can't access to avoid accidental deletion

    if verbose:
        print(f"    {Colors.RED}✗ No music files found{Colors.RESET}")

    return False

def delete_non_music_folders(root_path, dry_run=True, verbose=False):
    """
    Delete folders that don't contain music files.

    Args:
        root_path: Starting directory to scan
        dry_run: If True, only show what would be deleted without actually deleting
        verbose: If True, print detailed logging
    """
    root_path = Path(root_path)

    if not root_path.exists():
        print(f"{Colors.RED}❌ Error: Path does not exist: {root_path}{Colors.RESET}")
        return

    if not root_path.is_dir():
        print(f"{Colors.RED}❌ Error: Path is not a directory: {root_path}{Colors.RESET}")
        return

    folders_to_delete = []
    folders_kept = []

    print(f"\n{Colors.CYAN}{'='*80}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.MAGENTA}🎵 EMPTY MUSIC FOLDER CLEANER 🎵{Colors.RESET}")
    print(f"{Colors.CYAN}{'='*80}{Colors.RESET}\n")

    print(f"{Colors.CYAN}🔍 Scanning:{Colors.RESET} {Colors.YELLOW}{root_path}{Colors.RESET}")
    print(f"{Colors.BLUE}🎵 Looking for music files with extensions:{Colors.RESET}")
    print(f"   {Colors.GREEN}{', '.join(sorted(MUSIC_EXTENSIONS))}{Colors.RESET}")
    if verbose:
        print(f"{Colors.BLUE}📊 Verbose mode: ON{Colors.RESET}\n")
    else:
        print()

    # Walk the directory tree bottom-up to handle nested folders correctly
    folder_count = 0
    for dirpath, dirnames, filenames in os.walk(root_path, topdown=False):
        current_folder = Path(dirpath)

        # Skip the root folder itself
        if current_folder == root_path:
            continue

        folder_count += 1
        if verbose:
            print(f"\n{Colors.BLUE}📁 [{folder_count}]{Colors.RESET} {Colors.BOLD}Processing:{Colors.RESET} {current_folder}")

        # Check if this folder contains music files (recursively)
        if not contains_music_files(current_folder, verbose):
            folders_to_delete.append(current_folder)
            if verbose:
                print(f"  {Colors.RED}❌ Marked for deletion{Colors.RESET}")
        else:
            folders_kept.append(current_folder)
            if verbose:
                print(f"  {Colors.GREEN}✅ Keeping (has music files){Colors.RESET}")

    if verbose:
        print(f"\n{Colors.CYAN}{'='*60}{Colors.RESET}")
        print(f"{Colors.BOLD}📊 Scan Summary:{Colors.RESET}")
        print(f"  {Colors.GREEN}Total folders scanned:{Colors.RESET} {folder_count}")
        print(f"  {Colors.GREEN}Folders with music:{Colors.RESET} {len(folders_kept)}")
        print(f"  {Colors.RED}Folders without music:{Colors.RESET} {len(folders_to_delete)}")
        print(f"{Colors.CYAN}{'='*60}{Colors.RESET}\n")

    if not folders_to_delete:
        print(f"{Colors.GREEN}✅ No folders to delete. All folders contain music files! 🎉{Colors.RESET}")
        return

    print(f"\n{Colors.YELLOW}Found {Colors.BOLD}{len(folders_to_delete)}{Colors.RESET}{Colors.YELLOW} folder(s) without music files:{Colors.RESET}\n")
    for folder in folders_to_delete:
        print(f"  {Colors.RED}📁{Colors.RESET} {folder}")

    print()

    if dry_run:
        print(f"{Colors.GREEN}🔒 DRY RUN MODE{Colors.RESET} - No folders were deleted.")
        print(f"{Colors.YELLOW}   Run with --delete flag to actually delete these folders.{Colors.RESET}")
    else:
        response = input(f"{Colors.RED}⚠️  Are you sure you want to DELETE these folders? {Colors.RESET}{Colors.CYAN}(yes/no): {Colors.RESET}")
        if response.lower() in ['yes', 'y']:
            deleted_count = 0
            print(f"\n{Colors.CYAN}{'='*80}{Colors.RESET}")
            print(f"{Colors.BOLD}{Colors.RED}💥 DELETING EMPTY FOLDERS 💥{Colors.RESET}")
            print(f"{Colors.CYAN}{'='*80}{Colors.RESET}\n")

            for folder in folders_to_delete:
                try:
                    shutil.rmtree(folder)
                    print(f"  {Colors.GREEN}✓ Deleted:{Colors.RESET} {folder}")
                    deleted_count += 1
                except Exception as e:
                    print(f"  {Colors.RED}✗ Error deleting{Colors.RESET} {folder}: {e}")

            print(f"\n{Colors.GREEN}✅ Deleted {deleted_count} folder(s).{Colors.RESET}")
        else:
            print("❌ Operation cancelled.")

def main():
    parser = argparse.ArgumentParser(
        description='Delete folders that do not contain music files.',
        epilog='Example: python delete_empty_music_folders.py /path/to/music --delete --verbose'
    )
    parser.add_argument(
        'path',
        nargs='?',
        default='.',
        help='Path to scan (default: current directory)'
    )
    parser.add_argument(
        '--delete',
        action='store_true',
        help='Actually delete folders (default is dry-run mode)'
    )
    parser.add_argument(
        '-v', '--verbose',
        action='store_true',
        help='Enable verbose logging to see detailed progress'
    )

    args = parser.parse_args()

    delete_non_music_folders(args.path, dry_run=not args.delete, verbose=args.verbose)

if __name__ == '__main__':
    main()
