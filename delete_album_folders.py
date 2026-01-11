#!/usr/bin/env python3
"""
Script to delete folders and subfolders containing ' - Album - 1 - ', '- EP - 1 - ', or '- Single - 1 - ' in their names.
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


def handle_remove_readonly(func, path, exc_info):
    """
    Error handler for shutil.rmtree to handle permission errors.
    Removes read-only attribute and retries deletion.
    """
    try:
        # Remove read-only attribute using Windows API
        remove_windows_readonly(path)
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        # Retry the operation
        func(path)
    except Exception as e:
        # If it still fails, just continue
        print(f"  Warning: Could not delete {path}: {e}")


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


def find_matching_folders(root_dir, search_strings, verbose=False):
    """
    Find all folders containing any of the search strings in their name.

    Args:
        root_dir: Directory to search in
        search_strings: List of strings to search for in folder names
        verbose: If True, print detailed progress information

    Returns:
        List of full paths to matching folders
    """
    matching_folders = []
    dirs_searched = 0

    try:
        for dirpath, dirnames, filenames in os.walk(root_dir, topdown=False):
            dirs_searched += len(dirnames)
            if verbose:
                print(f"Searching: {dirpath}")

            for dirname in dirnames:
                for search_string in search_strings:
                    if search_string in dirname:
                        full_path = os.path.join(dirpath, dirname)
                        if full_path not in matching_folders:  # Avoid duplicates
                            matching_folders.append(full_path)
                            if verbose:
                                print(f"  → Found match ('{search_string}'): {dirname}")
                        break  # No need to check other strings for this folder
    except PermissionError as e:
        print(f"Warning: Permission denied accessing some directories: {e}")

    if verbose:
        print(f"\nSearch complete: Scanned {dirs_searched} directories")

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
        print(f"{Colors.GREEN}✅ No matching folders found! Nothing to delete. 🎉{Colors.RESET}")
        return

    print(f"\n{Colors.YELLOW}Found {Colors.BOLD}{len(folders)}{Colors.RESET}{Colors.YELLOW} matching folder(s):{Colors.RESET}\n")
    for folder in folders:
        print(f"  {Colors.RED}🗑️{Colors.RESET}  {folder}")

    if dry_run:
        print(f"\n{Colors.GREEN}[DRY RUN]{Colors.RESET} No folders were deleted.")
        if verbose:
            print(f"{Colors.BLUE}Verbose mode:{Colors.RESET} This was a dry run, so no actual deletion occurred.")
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
    print(f"{Colors.CYAN}{'='*80}{Colors.RESET}")
    print(f"{Colors.YELLOW}Using aggressive network drive deletion method...{Colors.RESET}\n")

    for idx, folder in enumerate(folders, 1):
        print(f"{Colors.CYAN}[{idx}/{len(folders)}]{Colors.RESET} {Colors.BOLD}Processing:{Colors.RESET} {folder}")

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
            print(f"  {Colors.GREEN}✓ Deleted:{Colors.RESET} {folder}")
            deleted_count += 1
        else:
            print(f"  {Colors.RED}✗ Failed to delete:{Colors.RESET} {folder}")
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
        description="Delete folders containing ' - Album - 1 - ', '- EP - 1 - ', or '- Single - 1 - ' in their names. Default mode is DRY RUN."
    )
    parser.add_argument(
        'directory',
        help='Directory to search in'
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

    search_strings = [" - Album - 1 - ", "- EP - 1 - ", "- Single - 1 - "]

    # Dry run is the default unless --execute is specified
    dry_run = not args.execute

    print(f"\n{Colors.CYAN}{'='*80}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.MAGENTA}🗑️  MUSIC FOLDER DELETION TOOL 🗑️{Colors.RESET}")
    print(f"{Colors.CYAN}{'='*80}{Colors.RESET}\n")

    if dry_run:
        print(f"{Colors.YELLOW}[DRY RUN MODE]{Colors.RESET} No files will be deleted. Use --execute to actually delete.")
    if args.verbose:
        print(f"{Colors.BLUE}[VERBOSE MODE]{Colors.RESET} Detailed output enabled.")

    print(f"\n{Colors.CYAN}🔍 Searching for folders containing any of:{Colors.RESET}")
    for s in search_strings:
        print(f"   {Colors.YELLOW}•{Colors.RESET} {repr(s)}")
    print(f"\n{Colors.BLUE}📁 In directory:{Colors.RESET} {Colors.YELLOW}{args.directory}{Colors.RESET}\n")
    matching_folders = find_matching_folders(args.directory, search_strings, verbose=args.verbose)

    delete_folders(matching_folders, dry_run=dry_run, force=args.force, verbose=args.verbose)


if __name__ == "__main__":
    main()
