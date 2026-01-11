#!/usr/bin/env python3
"""
Audiobooks Duplicate Detection Script
Specifically designed for detecting duplicate audiobook folders in Z:\Data\Audiobooks
"""

import os
from pathlib import Path
from collections import defaultdict
import argparse
from datetime import datetime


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


def get_folder_info(folder_path):
    """Get size, file count, and last modified date for a folder."""
    total_size = 0
    file_count = 0
    last_modified = 0

    try:
        for dirpath, dirnames, filenames in os.walk(folder_path):
            for filename in filenames:
                filepath = os.path.join(dirpath, filename)
                try:
                    stat = os.stat(filepath)
                    total_size += stat.st_size
                    file_count += 1
                    last_modified = max(last_modified, stat.st_mtime)
                except (OSError, FileNotFoundError):
                    pass
    except (OSError, PermissionError):
        pass

    return {
        'size_mb': total_size / (1024 * 1024),
        'file_count': file_count,
        'last_modified': datetime.fromtimestamp(last_modified) if last_modified > 0 else None
    }


def find_audiobook_duplicates(audiobooks_dir, verbose=False):
    """
    Find duplicate audiobook folders (case-insensitive).

    Args:
        audiobooks_dir: Path to audiobooks directory
        verbose: Show progress information

    Returns:
        dict mapping normalized names to list of folder data
    """
    audiobooks_path = Path(audiobooks_dir)

    if not audiobooks_path.exists():
        print(f"{Colors.RED}❌ Error: Directory does not exist: {audiobooks_dir}{Colors.RESET}")
        return {}

    # Map normalized names to folders
    folder_map = defaultdict(list)

    if verbose:
        print(f"{Colors.CYAN}🔍 Scanning audiobooks directory: {Colors.YELLOW}{audiobooks_dir}{Colors.RESET}\n")

    try:
        subdirs = [d for d in audiobooks_path.iterdir() if d.is_dir()]
    except PermissionError:
        print(f"{Colors.RED}❌ Error: Permission denied accessing {audiobooks_dir}{Colors.RESET}")
        return {}

    total = len(subdirs)
    print(f"{Colors.GREEN}Found {Colors.BOLD}{total}{Colors.RESET}{Colors.GREEN} audiobook folder(s) to analyze...{Colors.RESET} 🎧\n")

    for idx, folder in enumerate(subdirs, 1):
        if verbose:
            print(f"[{idx}/{total}] Analyzing: {folder.name}")

        # Normalize name (lowercase, strip whitespace)
        normalized = folder.name.lower().strip()

        # Get folder info
        info = get_folder_info(folder)

        folder_map[normalized].append({
            'path': str(folder),
            'original_name': folder.name,
            'size_mb': info['size_mb'],
            'file_count': info['file_count'],
            'last_modified': info['last_modified']
        })

    # Filter to only duplicates
    duplicates = {k: v for k, v in folder_map.items() if len(v) > 1}

    if verbose:
        print(f"\n{'='*80}")
        print(f"Scan complete: Found {len(duplicates)} duplicate set(s)")
        print(f"{'='*80}\n")

    return duplicates


def display_duplicates(duplicates):
    """Display duplicate audiobook folders with recommendations."""
    if not duplicates:
        print(f"{Colors.GREEN}✅ No duplicate audiobook folders found! Your library is clean! 🎉{Colors.RESET}")
        return

    total_duplicate_folders = sum(len(folders) for folders in duplicates.values())

    print(f"\n{Colors.CYAN}{'='*80}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.RED}⚠️  AUDIOBOOK DUPLICATES REPORT ⚠️{Colors.RESET}")
    print(f"{Colors.CYAN}{'='*80}{Colors.RESET}")
    print(f"{Colors.YELLOW}Found {Colors.BOLD}{len(duplicates)}{Colors.RESET}{Colors.YELLOW} duplicate set(s) containing {Colors.BOLD}{total_duplicate_folders}{Colors.RESET}{Colors.YELLOW} folders{Colors.RESET}\n")

    for idx, (normalized_name, folders) in enumerate(sorted(duplicates.items()), 1):
        print(f"\n{Colors.MAGENTA}[{idx}] 📖 '{folders[0]['original_name']}'{Colors.RESET}")
        print(f"    {Colors.YELLOW}{len(folders)} duplicate(s) found:{Colors.RESET}")
        print(f"    {Colors.CYAN}{'-'*76}{Colors.RESET}")

        # Sort by size (largest first) to help identify the most complete version
        folders_sorted = sorted(folders, key=lambda x: x['size_mb'], reverse=True)

        for i, folder_data in enumerate(folders_sorted, 1):
            is_largest = (i == 1)
            marker = f"{Colors.GREEN}⭐ LARGEST{Colors.RESET}" if is_largest else "  "

            print(f"\n    {marker} {Colors.BOLD}Copy {i}:{Colors.RESET}")
            print(f"        {Colors.BLUE}Path:{Colors.RESET} {folder_data['path']}")
            print(f"        {Colors.BLUE}Name:{Colors.RESET} {folder_data['original_name']}")
            print(f"        {Colors.BLUE}Size:{Colors.RESET} {folder_data['size_mb']:.2f} MB")
            print(f"        {Colors.BLUE}Files:{Colors.RESET} {folder_data['file_count']}")

            if folder_data['last_modified']:
                print(f"        {Colors.BLUE}Last Modified:{Colors.RESET} {folder_data['last_modified'].strftime('%Y-%m-%d')}")

        # Recommendation
        print(f"\n    {Colors.YELLOW}💡 RECOMMENDATION:{Colors.RESET}")
        largest = folders_sorted[0]
        if all(f['size_mb'] == largest['size_mb'] for f in folders_sorted):
            print(f"        {Colors.GREEN}All copies are the same size. Keep the most recently modified.{Colors.RESET}")
        else:
            print(f"        {Colors.GREEN}✓ Keep:{Colors.RESET} {largest['original_name']} (largest copy)")
            others = [f['original_name'] for f in folders_sorted[1:]]
            print(f"        {Colors.RED}⚠ Review and consider removing:{Colors.RESET} {', '.join(others)}")

    print(f"\n{Colors.CYAN}{'='*80}{Colors.RESET}")
    print(f"\n{Colors.RED}{Colors.BOLD}⚠️  IMPORTANT:{Colors.RESET} {Colors.YELLOW}Review each duplicate carefully before deleting!{Colors.RESET}")
    print(f"   {Colors.BLUE}•{Colors.RESET} Check that content is identical")
    print(f"   {Colors.BLUE}•{Colors.RESET} Back up before making changes")
    print(f"   {Colors.BLUE}•{Colors.RESET} Consider using a file comparison tool for verification\n")


def save_report(duplicates, output_file):
    """Save detailed report to file."""
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("AUDIOBOOK DUPLICATES REPORT\n")
        f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write("="*80 + "\n\n")

        if not duplicates:
            f.write("No duplicate audiobook folders found.\n")
            return

        total = sum(len(folders) for folders in duplicates.values())
        f.write(f"Found {len(duplicates)} duplicate set(s) with {total} total folders\n\n")

        for idx, (normalized_name, folders) in enumerate(sorted(duplicates.items()), 1):
            folders_sorted = sorted(folders, key=lambda x: x['size_mb'], reverse=True)

            f.write(f"[{idx}] {folders[0]['original_name']}\n")
            f.write(f"    {len(folders)} duplicates found\n\n")

            for i, folder_data in enumerate(folders_sorted, 1):
                marker = "[LARGEST]" if i == 1 else ""
                f.write(f"    Copy {i} {marker}:\n")
                f.write(f"      Path: {folder_data['path']}\n")
                f.write(f"      Size: {folder_data['size_mb']:.2f} MB\n")
                f.write(f"      Files: {folder_data['file_count']}\n")

                if folder_data['last_modified']:
                    f.write(f"      Modified: {folder_data['last_modified'].strftime('%Y-%m-%d')}\n")
                f.write("\n")

            f.write("\n")

    print(f"{Colors.GREEN}✅ Report saved to: {Colors.BOLD}{output_file}{Colors.RESET} 📄")


def main():
    parser = argparse.ArgumentParser(
        description="Detect duplicate audiobook folders in Z:\\Data\\Audiobooks",
        epilog='Example: python audiobooks_duplicate_detector.py "Z:\\Data\\Audiobooks" --report duplicates.txt'
    )
    parser.add_argument(
        'audiobooks_dir',
        nargs='?',
        default=r'Z:\Data\Audiobooks',
        help='Path to audiobooks directory (default: Z:\\Data\\Audiobooks)'
    )
    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Show detailed progress information'
    )
    parser.add_argument(
        '--report', '-r',
        metavar='FILE',
        help='Save detailed report to a text file'
    )

    args = parser.parse_args()

    print(f"\n{Colors.CYAN}{'='*80}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.MAGENTA}📚 AUDIOBOOK DUPLICATE DETECTION 📚{Colors.RESET}")
    print(f"{Colors.CYAN}{'='*80}{Colors.RESET}")
    print(f"{Colors.BLUE}🔍 Scanning: {Colors.YELLOW}{args.audiobooks_dir}{Colors.RESET}")
    print(f"{Colors.CYAN}{'='*80}{Colors.RESET}\n")

    # Find duplicates
    duplicates = find_audiobook_duplicates(args.audiobooks_dir, verbose=args.verbose)

    # Display results
    display_duplicates(duplicates)

    # Save report if requested
    if args.report:
        save_report(duplicates, args.report)


if __name__ == "__main__":
    main()
