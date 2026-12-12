import argparse
import cv2

from src.common.config import load_config
from src.common.contract import validate_detections, validate_tracked_objects, validate_events
from src.detection.detector import detect
from src.tracking.tracker import track
from src.tracking.events import build_events
from src.db.database import init_db, save_events


def draw(frame, objects: list[dict]):
    for obj in objects:
        x1, y1, x2, y2 = map(int, obj["bbox"])
        
        color = (0, 255, 0) if obj["cls"] == "person" else (0, 165, 255)
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)

        label = obj["cls"]
        if "track_id" in obj:
            label += f' #{obj["track_id"]}'
        
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.8
        thickness = 2
        (text_w, text_h), baseline = cv2.getTextSize(label, font, font_scale, thickness)
        
        text_x = x1
        text_y = y1 - 10 if y1 - 10 > text_h else y1 + text_h + 10
        
        cv2.rectangle(frame, (text_x, text_y - text_h - 5), (text_x + text_w, text_y + baseline - 5), (0, 0, 0), -1)
        cv2.putText(frame, label, (text_x, text_y), font, font_scale, (255, 255, 255), thickness)


def run(video_path: str, camera_id: str, show: bool = True):
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise FileNotFoundError(f"Не удалось открыть видео: {video_path}")

    init_db()
    frame_idx = 0
    
    while True:
        ok, frame = cap.read()
        if not ok:
            break

        detections = detect(frame)
        validate_detections(detections)  # Включили проверку обратно
        
        tracked = track(detections, frame_idx)
        validate_tracked_objects(tracked)
        
        events = build_events(tracked, frame_idx)
        validate_events(events)
        
        save_events(events, camera_id=camera_id)

        if show:
            draw(frame, tracked)
            display_frame = frame.copy()
            h, w = display_frame.shape[:2]
            if w > 1280:
                scale = 1280 / w
                display_frame = cv2.resize(display_frame, (1280, int(h * scale)))
            
            # Сначала показываем кадр!
            cv2.imshow("PPE detection", display_frame)
            
            # Потом ждем нажатия кнопки (если 'q', то выходим)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
                
        frame_idx += 1

    cap.release()
    cv2.destroyAllWindows()
    print(f"Готово. Обработано кадров: {frame_idx}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", required=True, help="путь к видео")
    parser.add_argument("--no-show", action="store_true", help="без окна")
    parser.add_argument("--camera", default="camera_1", help="ID камеры")
    args = parser.parse_args()

    run(args.video, args.camera, show=not args.no_show)