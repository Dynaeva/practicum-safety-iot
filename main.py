""" !!! БЕЗ ПРОВЕРКИ НА ПРАВИЛЬНОСТЬ КОНТРАКТОВ !!! """

import argparse

import cv2

from src.detection.detector import detect
from src.tracking.tracker import track
from src.db.database import init_db, save_events


def build_events(objects: list[dict], frame_idx: int) -> list[dict]:
    """Заглушка: Ксюша заменит на реальную логику событий."""
    return []


def draw(frame, objects: list[dict]):
    for obj in objects:
        x1, y1, x2, y2 = map(int, obj["bbox"])
        
        # Цвета: зеленый для людей, оранжевый для СИЗ
        color = (0, 255, 0) if obj["cls"] == "person" else (0, 165, 255)
        
        # Толщина рамки (сделал 2, чтобы было виднее)
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)

        # Формируем текст
        label = obj["cls"]
        if "track_id" in obj:
            label += f' #{obj["track_id"]}'
        
        # Настройки шрифта (увеличил масштаб до 0.8 и толщину до 2)
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.8
        thickness = 2
        
        # Узнаем размер текста, чтобы нарисовать под него черную подложку
        (text_w, text_h), baseline = cv2.getTextSize(label, font, font_scale, thickness)
        
        # Координаты для текста (чуть выше верхнего левого угла рамки)
        text_x = x1
        text_y = y1 - 10 if y1 - 10 > text_h else y1 + text_h + 10
        
        # Рисуем черную подложку (прямоугольник)
        cv2.rectangle(frame, (text_x, text_y - text_h - 5), (text_x + text_w, text_y + baseline - 5), (0, 0, 0), -1)
        
        # Рисуем сам текст белым цветом поверх подложки
        cv2.putText(frame, label, (text_x, text_y), font, font_scale, (255, 255, 255), thickness)


def run(video_path: str, show: bool = True):
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise FileNotFoundError(f"Не удалось открыть видео: {video_path}")

    init_db()
    frame_idx = 0
    
    while True:
        ok, frame = cap.read()
        if not ok:
            break

        detections = detect(frame)               # список dict по контракту
        tracked = track(detections, frame_idx)   # + track_id у person
        events = build_events(tracked, frame_idx)
        save_events(events)

        if show:
            draw(frame, tracked)
            display_frame = frame.copy()
            h, w = display_frame.shape[:2]
            if w > 1280: # Если ширина больше 1280 пикселей
              scale = 1280 / w
              display_frame = cv2.resize(display_frame, (1280, int(h * scale)))
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
            cv2.imshow("PPE detection", display_frame)
        frame_idx += 1

    cap.release()
    cv2.destroyAllWindows()
    print(f"Готово. Обработано кадров: {frame_idx}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", required=True, help="путь к видео")
    parser.add_argument("--no-show", action="store_true", help="без окна")
    args = parser.parse_args()

    run(args.video, show=not args.no_show)