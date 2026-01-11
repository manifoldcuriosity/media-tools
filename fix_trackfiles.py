#!/usr/bin/env python3
"""
Fix stale TrackFiles paths to match renamed artist folders.
"""
import sqlite3
import os

DB_PATH = "/mnt/user/appdata/lidarr/lidarr.db"
MUSIC_PATH = "/mnt/user/Media/Data/Sorted-Music"

def main():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Get all artist paths from Artists table (the correct ones)
    cursor.execute("SELECT Path FROM Artists")
    artist_paths = {row[0].replace('/music/', '').lower(): row[0].replace('/music/', '') 
                    for row in cursor.fetchall()}
    
    # Get unique stale artist folders from TrackFiles
    cursor.execute("""
        SELECT DISTINCT 
            CASE 
                WHEN instr(substr(Path, 8), '/') > 0 
                THEN substr(Path, 8, instr(substr(Path, 8), '/') - 1)
                ELSE substr(Path, 8)
            END as artist_folder
        FROM TrackFiles
        WHERE Path LIKE '/music/%'
    """)
    
    updates = []
    for row in cursor.fetchall():
        old_folder = row[0]
        if old_folder.lower() in artist_paths:
            correct_folder = artist_paths[old_folder.lower()]
            if old_folder != correct_folder:
                updates.append((old_folder, correct_folder))
    
    print(f"Found {len(updates)} path corrections needed:")
    for old, new in updates[:10]:
        print(f"  {old} -> {new}")
    if len(updates) > 10:
        print(f"  ... and {len(updates) - 10} more")
    
    # Perform updates
    total_updated = 0
    for old_folder, correct_folder in updates:
        old_prefix = f"/music/{old_folder}/"
        new_prefix = f"/music/{correct_folder}/"
        
        cursor.execute("""
            UPDATE TrackFiles 
            SET Path = replace(Path, ?, ?)
            WHERE Path LIKE ?
        """, (old_prefix, new_prefix, f"{old_prefix}%"))
        
        count = cursor.rowcount
        total_updated += count
        print(f"Updated {count} tracks: {old_folder} -> {correct_folder}")
    
    conn.commit()
    print(f"\nTotal: {total_updated} track records updated")
    conn.close()

if __name__ == "__main__":
    main()
