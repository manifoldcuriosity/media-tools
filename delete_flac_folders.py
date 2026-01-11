#!/usr/bin/env python3
"""
Script to delete top-level folders containing 'FLAC' in their names.
Default mode is DRY RUN for safety.
"""

import os
import shutil
import argparse
import sys
import stat
import subprocess
import ctypes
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


def remove_readonly_recursive(path):
    """
    Recursively remove read-only attribute from all files and folders.
    Uses Windows API for better network drive support.
    """
    try:
        # First, make the directory itself writable
        remove_windows_readonly(path)
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)

        # Then walk through all subdirectories and files
        for root, dirs, files in os.walk(path):
            # Make all directories writable
            for dirname in dirs:
                dir_path = os.path.join(root, dirname)
                try:
                    remove_windows_readonly(dir_path)
                    os.chmod(dir_path, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
                except Exception:
                    pass  # Continue even if we can't change some permissions

            # Make all files writable
            for filename in files:
                file_path = os.path.join(root, filename)
                try:
                    remove_windows_readonly(file_path)
                    os.chmod(file_path, stat.S_IWRITE | stat.S_IREAD)
                except Exception:
                    pass  # Continue even if we can't change some permissions
    except Exception as e:
        print(f"  Warning: Could not set permissions on {path}: {e}")


def delete_folder_aggressive(folder_path, verbose=False):
    """
    Aggressively delete a folder, especially for network drives.
    Deletes files one by one and uses Windows commands as fallback.

    Returns:
        tuple: (success: bool, error_message: str or None)
    """
    folder_path = Path(folder_path)

    try:
        # First attempt: Remove read-only recursively
        if verbose:
            print(f"  Removing read-only attributes...")
        remove_readonly_recursive(str(folder_path))

        # Second attempt: Delete files manually (better for network drives)
        if verbose:
            print(f"  Deleting files individually...")

        failed_files = []

        # Walk bottom-up to delete files before directories
        for root, dirs, files in os.walk(str(folder_path), topdown=False):
            # Delete files
            for filename in files:
                file_path = os.path.join(root, filename)
                try:
                    remove_windows_readonly(file_path)
                    os.remove(file_path)
                except Exception as e:
                    # Try using Windows del command as fallback
                    try:
                        subprocess.run(['cmd', '/c', 'del', '/f', '/q', file_path],
                                     capture_output=True, check=True, timeout=5)
                    except Exception:
                        failed_files.append((file_path, str(e)))

            # Delete directories
            for dirname in dirs:
                dir_path = os.path.join(root, dirname)
                try:
                    remove_windows_readonly(dir_path)
                    os.rmdir(dir_path)
                except Exception as e:
                    # Try using Windows rd command as fallback
                    try:
                        subprocess.run(['cmd', '/c', 'rd', '/q', dir_path],
                                     capture_output=True, check=True, timeout=5)
                    except Exception:
                        pass  # Will try to delete parent folder anyway

        # Delete the main folder
        try:
            remove_windows_readonly(str(folder_path))
            os.rmdir(str(folder_path))
        except Exception:
            # Final fallback: use Windows rd /s /q
            try:
                subprocess.run(['cmd', '/c', 'rd', '/s', '/q', str(folder_path)],
                             capture_output=True, check=True, timeout=30)
            except Exception as e:
                if failed_files:
                    return (False, f"Failed to delete {len(failed_files)} file(s)")
                return (False, str(e))

        if failed_files and verbose:
            print(f"  Warning: {len(failed_files)} file(s) could not be deleted")

        return (True, None)

    except Exception as e:
        return (False, str(e))


def find_flac_folders(root_dir, verbose=False):
    """
    Find all top-level folders containing 'FLAC' in their name.

    Args:
        root_dir: Directory to search in
        verbose: If True, print detailed progress information

    Returns:
        List of full paths to matching folders
    """
    matching_folders = []

    try:
        # Only look at immediate subdirectories (top-level folders)
        entries = os.listdir(root_dir)

        if verbose:
            print(f"{Colors.BLUE}Scanning top-level folders in:{Colors.RESET} {root_dir}\n")

        for entry in entries:
            full_path = os.path.join(root_dir, entry)

            # Only check directories
            if os.path.isdir(full_path):
                if verbose:
                    print(f"  Checking: {entry}")

                # Check if 'FLAC' is in the folder name (case-insensitive)
                if 'FLAC' in entry.upper():
                    matching_folders.append(full_path)
                    if verbose:
                        print(f"    {Colors.GREEN}✓ Match found!{Colors.RESET}")

        if verbose:
            print(f"\n{Colors.CYAN}Search complete:{Colors.RESET} Found {len(matching_folders)} matching folder(s)")

    except PermissionError as e:
        print(f"{Colors.RED}❌ Error: Permission denied accessing directory: {e}{Colors.RESET}")
    except Exception as e:
        print(f"{Colors.RED}❌ Error during search: {e}{Colors.RESET}")

    return matching_folders


def delete_folders(folders, dry_run=False, force=False, verbose=False):
    """
    Delete the specified folders.

    Args:
        folders: List of folder paths to delete
        dry_run: If True, only show what would be deleted
        force: If True, skip confirmation prompt
        verbose: If True, print detailed progress information
    """
    if not folders:
        print(f"\n{Colors.GREEN}✅ No matching folders found! Nothing to delete. 🎉{Colors.RESET}\n")
        return

    print(f"\n{Colors.YELLOW}Found {Colors.BOLD}{len(folders)}{Colors.RESET}{Colors.YELLOW} matching folder(s):{Colors.RESET}\n")
    for folder in folders:
        folder_name = os.path.basename(folder)
        print(f"  {Colors.RED}🗑️{Colors.RESET}  {folder_name}")
        if verbose:
            print(f"      {Colors.BLUE}Full path:{Colors.RESET} {folder}")

    if dry_run:
        print(f"\n{Colors.GREEN}[DRY RUN]{Colors.RESET} No folders were deleted.")
        print(f"{Colors.CYAN}💡 Tip:{Colors.RESET} Use --execute to actually delete these folders.\n")
        return

    # Ask for confirmation unless force flag is set
    if not force:
        print(f"\n{Colors.RED}{Colors.BOLD}⚠️  WARNING:{Colors.RESET} {Colors.YELLOW}Are you sure you want to delete these {len(folders)} folder(s)?{Colors.RESET}")
        response = input(f"{Colors.CYAN}Type 'yes' to confirm: {Colors.RESET}").strip().lower()
        if response != 'yes':
            print(f"{Colors.GREEN}✓ Deletion cancelled.{Colors.RESET}")
            if verbose:
                print(f"{Colors.BLUE}Verbose mode:{Colors.RESET} User cancelled the operation.")
            return

    # Delete folders
    deleted_count = 0
    failed_count = 0

    print(f"\n{Colors.CYAN}{'='*80}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.RED}💥 DELETING FOLDERS 💥{Colors.RESET}")
    print(f"{Colors.CYAN}{'='*80}{Colors.RESET}\n")

    for idx, folder in enumerate(folders, 1):
        folder_name = os.path.basename(folder)
        print(f"{Colors.CYAN}[{idx}/{len(folders)}]{Colors.RESET} {Colors.BOLD}Processing:{Colors.RESET} {folder_name}")

        if verbose:
            # Calculate folder size
            total_size = 0
            file_count = 0
            try:
                for dirpath, dirnames, filenames in os.walk(folder):
                    for f in filenames:
                        fp = os.path.join(dirpath, f)
                        try:
                            total_size += os.path.getsize(fp)
                            file_count += 1
                        except:
                            pass
                size_mb = total_size / (1024 * 1024)
                print(f"  {Colors.BLUE}Size:{Colors.RESET} {size_mb:.2f} MB, {Colors.BLUE}Files:{Colors.RESET} {file_count}")
            except Exception as e:
                print(f"  {Colors.YELLOW}Could not calculate size: {e}{Colors.RESET}")

        # Use aggressive deletion for network drives
        success, error_msg = delete_folder_aggressive(folder, verbose=verbose)

        if success:
            print(f"  {Colors.GREEN}✓ Deleted:{Colors.RESET} {folder_name}")
            deleted_count += 1
        else:
            print(f"  {Colors.RED}✗ Failed to delete:{Colors.RESET} {folder_name}")
            if error_msg:
                print(f"     {Colors.YELLOW}Error: {error_msg}{Colors.RESET}")
            failed_count += 1

    print(f"\n{Colors.CYAN}{'='*80}{Colors.RESET}")
    print(f"{Colors.BOLD}Deletion complete:{Colors.RESET} {Colors.GREEN}{deleted_count} succeeded{Colors.RESET}, {Colors.RED}{failed_count} failed{Colors.RESET}.")
    if verbose:
        print(f"{Colors.BLUE}Verbose mode:{Colors.RESET} Total folders processed: {len(folders)}")
    print(f"{Colors.CYAN}{'='*80}{Colors.RESET}\n")


def main():
    parser = argparse.ArgumentParser(
        description="Delete top-level folders containing 'FLAC' in their names. Default mode is DRY RUN for safety."
    )
    parser.add_argument(
        'directory',
        help='Directory to search in (only top-level folders will be checked)'
    )
    parser.add_argument(
        '--execute',
        action='store_true',
        help='Actually delete the folders (default is dry-run mode)'
    )
    parser.add_argument(
        '--force',
        action='store_true',
        help='Skip confirmation prompt (only works with --execute)'
    )
    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Print detailed progress information'
    )

    args = parser.parse_args()

    # Validate directory
    if not os.path.isdir(args.directory):
        print(f"{Colors.RED}❌ Error: '{args.directory}' is not a valid directory.{Colors.RESET}")
        sys.exit(1)

    # Dry run is the default unless --execute is specified
    dry_run = not args.execute

    print(f"\n{Colors.CYAN}{'='*80}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.MAGENTA}🗑️  FLAC FOLDER DELETION TOOL 🗑️{Colors.RESET}")
    print(f"{Colors.CYAN}{'='*80}{Colors.RESET}\n")

    if dry_run:
        print(f"{Colors.YELLOW}[DRY RUN MODE]{Colors.RESET} No files will be deleted. Use --execute to actually delete.")
    if args.verbose:
        print(f"{Colors.BLUE}[VERBOSE MODE]{Colors.RESET} Detailed output enabled.")

    print(f"\n{Colors.CYAN}🔍 Searching for top-level folders containing:{Colors.RESET} {Colors.YELLOW}'FLAC'{Colors.RESET}")
    print(f"{Colors.BLUE}📁 In directory:{Colors.RESET} {Colors.YELLOW}{args.directory}{Colors.RESET}\n")

    matching_folders = find_flac_folders(args.directory, verbose=args.verbose)

    delete_folders(matching_folders, dry_run=dry_run, force=args.force, verbose=args.verbose)


if __name__ == "__main__":
    main()
