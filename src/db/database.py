import sqlite3
import os
from src.common.contract import validate_events

DB_PATH = "events.db"

def get_connection():
    """Возвращает соединение с БД."""
    return sqlite3.connect(DB_PATH)

def clear_db():
    """Полностью удаляет таблицу (для чистого запуска)."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DROP TABLE IF EXISTS events")
        conn.commit()

def init_db():
    """Создает таблицу событий, если её еще нет."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                camera_id TEXT,
                track_id INTEGER,
                event_type TEXT,
                frame INTEGER,
                timestamp TEXT,
                confidence REAL
            )
        """)
        conn.commit()

def save_events(events: list[dict], camera_id: str = "camera_1"):
    """Записывает список событий в базу данных."""
    if not events:
        return
    validate_events(events)
    
    with get_connection() as conn:
        cursor = conn.cursor()
        for ev in events:
            cursor.execute("""
                INSERT INTO events (camera_id, track_id, event_type, frame, timestamp, confidence)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (camera_id, ev["track_id"], ev["event_type"], ev["frame"], ev["timestamp"], ev["confidence"]))
        conn.commit()

def get_stats(camera_id: str = None) -> dict:
    """Возвращает статистику на основе ПОСЛЕДНЕГО события для каждого человека."""
    with get_connection() as conn:
        cursor = conn.cursor()
        
        where_clause = "WHERE camera_id = ?" if camera_id else ""
        params = (camera_id,) if camera_id else ()
        
        # Всего людей
        cursor.execute(f"SELECT COUNT(DISTINCT track_id) FROM events {where_clause}", params)
        total_persons = cursor.fetchone()[0] or 0
        
        # ИСПРАВЛЕНО: Люди без каски (смотрим только на ПОСЛЕДНЕЕ событие с каской для каждого)
        query_helmet = f"""
            SELECT event_type FROM events
            WHERE { 'camera_id = ? AND ' if camera_id else '' } event_type IN ('helmet_on', 'helmet_off')
            AND id IN (
                SELECT MAX(id) FROM events
                WHERE { 'camera_id = ? AND ' if camera_id else '' } event_type IN ('helmet_on', 'helmet_off')
                GROUP BY track_id
            )
        """
        cursor.execute(query_helmet, params * 2)
        helmet_states = [row[0] for row in cursor.fetchall()]
        persons_without_helmet = helmet_states.count('helmet_off')

        # ИСПРАВЛЕНО: Люди без жилета
        query_vest = f"""
            SELECT event_type FROM events
            WHERE { 'camera_id = ? AND ' if camera_id else '' } event_type IN ('vest_on', 'vest_off')
            AND id IN (
                SELECT MAX(id) FROM events
                WHERE { 'camera_id = ? AND ' if camera_id else '' } event_type IN ('vest_on', 'vest_off')
                GROUP BY track_id
            )
        """
        cursor.execute(query_vest, params * 2)
        vest_states = [row[0] for row in cursor.fetchall()]
        persons_without_vest = vest_states.count('vest_off')
        
        # Общее количество нарушений (исторически)
        cursor.execute(f"SELECT COUNT(*) FROM events {where_clause} {'AND' if camera_id else 'WHERE'} event_type IN ('helmet_off', 'vest_off')", params)
        total_violations = cursor.fetchone()[0] or 0
        
        return {
            "total_persons": total_persons,
            "persons_without_helmet": persons_without_helmet,
            "persons_without_vest": persons_without_vest,
            "total_violations": total_violations
        }

def get_recent_events(limit: int = 5) -> list[dict]:
    """Возвращает последние N событий для таблицы на дашборде."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT timestamp, event_type, track_id 
            FROM events 
            ORDER BY id DESC LIMIT ?
        """, (limit,))
        rows = cursor.fetchall()
        
        result = []
        for row in rows:
            result.append({
                "timestamp": row[0],
                "event_type": row[1],
                "track_id": row[2]
            })
        return result

def get_violations_by_type() -> list[dict]:
    """Считает количество нарушений по типам (для пончика)."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT event_type, COUNT(*) as count 
            FROM events 
            WHERE event_type IN ('helmet_off', 'vest_off')
            GROUP BY event_type
        """)
        rows = cursor.fetchall()
        return [{"type": row[0], "count": row[1]} for row in rows]