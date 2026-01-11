import os
import sqlite3
import unicodedata

MUSIC = "/mnt/user/Media/Data/Sorted-Music"
DB = "/mnt/user/appdata/lidarr/lidarr.db"

def normalize(s):
    """Remove accents and convert to lowercase"""
    return unicodedata.normalize("NFD", s.lower()).encode("ascii", "ignore").decode()

conn = sqlite3.connect(DB)
c = conn.cursor()

# Get all artist paths from DB
c.execute("SELECT Path FROM Artists")
db_artists = {r[0].replace("/music/", "") for r in c.fetchall()}

# Get all folders from filesystem
fs_folders = set(os.listdir(MUSIC))

# Find DB artists missing from filesystem
mappings = []
for artist in sorted(db_artists):
    if artist not in fs_folders:
        artist_norm = normalize(artist)
        for folder in fs_folders:
            folder_norm = normalize(folder)
            # Exact normalized match or folder starts with normalized artist
            if artist_norm == folder_norm:
                mappings.append((folder, artist, "exact_norm"))
                break
            elif folder_norm.startswith(artist_norm + " ("):
                mappings.append((folder, artist, "disambiguation"))
                break
            elif folder.rstrip("_") == artist or artist.rstrip("_") == folder:
                mappings.append((folder, artist, "trailing_char"))
                break

print("=== Folder Renames Needed ===")
print(f"Found {len(mappings)} mappings\n")
for fs, db, reason in mappings:
    print(f"FROM: {fs}")
    print(f"  TO: {db}")
    print(f"  Reason: {reason}\n")
