import sqlite3
DB = "/mnt/user/appdata/lidarr/lidarr.db"
conn = sqlite3.connect(DB)
c = conn.cursor()

# Get correct paths from Artists table
c.execute("SELECT Path FROM Artists")
correct = {r[0].replace("/music/", "").lower(): r[0].replace("/music/", "") for r in c.fetchall()}

# Get stale folders from TrackFiles
c.execute("""SELECT DISTINCT 
    CASE WHEN instr(substr(Path,8),"/")>0 
    THEN substr(Path,8,instr(substr(Path,8),"/")-1)
    ELSE substr(Path,8) END
FROM TrackFiles WHERE Path LIKE "/music/%"
""")

total = 0
for (old,) in c.fetchall():
    if old.lower() in correct and old != correct[old.lower()]:
        new = correct[old.lower()]
        c.execute("UPDATE TrackFiles SET Path=replace(Path,?,?) WHERE Path LIKE ?",
                  (f"/music/{old}/", f"/music/{new}/", f"/music/{old}/%"))
        print(f"{old} -> {new}: {c.rowcount} tracks")
        total += c.rowcount

conn.commit()
print(f"Total: {total} tracks updated")
