import sqlite3
import os
from src.common.contract import validate_events

# Файл базы данных будет создан в корне проекта
DB_PATH = "events.db"

def get_connection():
    """Возвращает соединение с БД."""
    return sqlite3.connect(DB_PATH)

def init_db():
    """Создает таблицу событий, если её еще нет."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                camera_id TEXT,          -- НОВОЕ: с какой камеры/видео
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
    """Возвращает статистику. Если camera_id передан, то только по этой камере."""
    with get_connection() as conn:
        cursor = conn.cursor()
        
        # Формируем условие WHERE, если нужна конкретная камера
        where_clause = "WHERE camera_id = ?" if camera_id else ""
        params = (camera_id,) if camera_id else ()
        
        cursor.execute(f"SELECT COUNT(DISTINCT track_id) FROM events {where_clause}", params)
        total_persons = cursor.fetchone()[0] or 0
        
        cursor.execute(f"SELECT COUNT(DISTINCT track_id) FROM events {where_clause} {'AND' if camera_id else 'WHERE'} event_type = 'helmet_off'", params)
        persons_without_helmet = cursor.fetchone()[0] or 0
        
        cursor.execute(f"SELECT COUNT(*) FROM events {where_clause}", params)
        total_events = cursor.fetchone()[0] or 0
        
        return {
            "total_persons": total_persons,
            "persons_without_helmet": persons_without_helmet,
            "persons_without_vest": 0,
            "total_events": total_events
        }

def get_events_by_hour() -> list[dict]:
    """Группирует события по часам (упрощенно)."""
    with get_connection() as conn:
        cursor = conn.cursor()
        # Берем первые 13 символов timestamp (например, '2026-11-24T12')
        cursor.execute("""
            SELECT substr(timestamp, 1, 13) as hour, COUNT(*) as count 
            FROM events 
            GROUP BY hour 
            ORDER BY hour
        """)
        rows = cursor.fetchall()
        return [{"hour": row[0], "count": row[1]} for row in rows]

def get_recent_events(limit: int = 5) -> list[dict]:
    """Возвращает последние N событий для таблицы на дашборде."""
    with get_connection() as conn:
        cursor = conn.cursor()
        # Берем последние события, сортируя по id по убыванию (новые сверху)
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
        # Считаем только плохие события
        cursor.execute("""
            SELECT event_type, COUNT(*) as count 
            FROM events 
            WHERE event_type IN ('helmet_off', 'vest_off')
            GROUP BY event_type
        """)
        rows = cursor.fetchall()
        return [{"type": row[0], "count": row[1]} for row in rows]

def get_violations_by_hour() -> list[dict]:
    """Возвращает количество нарушений по часам (для графика динамики)."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT substr(timestamp, 12, 5) as time_hour, COUNT(*) as count 
            FROM events 
            WHERE event_type IN ('helmet_off', 'vest_off')
            GROUP BY time_hour
            ORDER BY time_hour
        """)
        rows = cursor.fetchall()
        return [{"hour": row[0], "count": row[1]} for row in rows]

# from src.common.contract import validate_events

# def save_events(events):
#     validate_events(events)   # защита от прямых вызовов и тестов
#     with sqlite3.connect(DB_PATH) as conn:
#         ...