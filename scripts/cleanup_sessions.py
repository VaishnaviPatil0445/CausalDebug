import sqlite3

def clean_duplicate_sessions():
    con = sqlite3.connect('data/causaldebug.db')
    cursor = con.cursor()

    rows = cursor.execute(
        "SELECT session_id FROM sessions WHERE session_id LIKE 'payment_lifecycle_sess_%' ORDER BY started_at DESC"
    ).fetchall()
    all_sids = [r[0] for r in rows]

    if all_sids:
        keep_sid = all_sids[0]
        delete_sids = all_sids[1:]

        print(f"Keeping latest session: {keep_sid}")
        print(f"Deleting {len(delete_sids)} duplicate trial sessions: {delete_sids}")

        for sid in delete_sids:
            cursor.execute("DELETE FROM sessions WHERE session_id = ?", (sid,))
            cursor.execute("DELETE FROM errors WHERE session_id = ?", (sid,))
            cursor.execute("DELETE FROM root_causes WHERE session_id = ?", (sid,))
            cursor.execute("DELETE FROM fixes WHERE session_id = ?", (sid,))
            cursor.execute("DELETE FROM files WHERE session_id = ?", (sid,))
            cursor.execute("DELETE FROM edges WHERE session_id = ?", (sid,))

        new_name = "payment_service_lifecycle_session"
        cursor.execute("UPDATE sessions SET session_id = ? WHERE session_id = ?", (new_name, keep_sid))
        cursor.execute("UPDATE errors SET session_id = ? WHERE session_id = ?", (new_name, keep_sid))
        cursor.execute("UPDATE root_causes SET session_id = ? WHERE session_id = ?", (new_name, keep_sid))
        cursor.execute("UPDATE fixes SET session_id = ? WHERE session_id = ?", (new_name, keep_sid))
        cursor.execute("UPDATE files SET session_id = ? WHERE session_id = ?", (new_name, keep_sid))
        cursor.execute("UPDATE edges SET session_id = ? WHERE session_id = ?", (new_name, keep_sid))

        con.commit()

    print("\n✅ Active Clean Sessions in Knowledge Graph:")
    for r in cursor.execute("SELECT session_id, started_at FROM sessions ORDER BY started_at DESC").fetchall():
        print(f"  • {r[0]} ({r[1]})")

    con.close()

if __name__ == "__main__":
    clean_duplicate_sessions()
