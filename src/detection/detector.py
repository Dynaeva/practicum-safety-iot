from ultralytics import YOLO
from src.common.config import load_config
from src.common.contract import validate_detections
import os

# Маппинг классов из PPE-модели в наши классы по контракту
PPE_TO_OUR_CLASSES = {
    "human": "person",
    "helmet": "helmet",
    "vest": "vest",
    # "no-helmet" пока игнорируем (это задача трекинга - понять, что каски нет)
}

_model = None

def get_model() -> YOLO:
    """Инициализирует и возвращает модель YOLO (singleton)."""
    global _model
    if _model is None:
        model_path = "melihuzunoglu/ppe-detection" 
        try:
            from huggingface_hub import hf_hub_download
            actual_path = hf_hub_download(repo_id="melihuzunoglu/ppe-detection", filename="best.pt")
            _model = YOLO(actual_path)
        except ImportError:
            _model = YOLO(model_path)
            
    return _model

def detect(frame) -> list[dict]:
    """
    Детекция объектов на кадре с помощью YOLO.
    """
    config = load_config()
    conf_threshold = config["detection"]["conf_threshold"]
    allowed_classes = config["detection"]["classes"]

    model = get_model()

    # Запуск инференса
    results = model(frame, conf=conf_threshold, verbose=False)

    detections = []
    for result in results:
        if result.boxes is None:
            continue

        for box in result.boxes:
            class_id = int(box.cls[0].item())
            class_name = model.names[class_id]

            our_class = PPE_TO_OUR_CLASSES.get(class_name)
            if our_class is None:
                continue

            if our_class not in allowed_classes:
                continue

            confidence = float(box.conf[0].item())
            bbox = [float(x) for x in box.xyxy[0].tolist()]  # [x1, y1, x2, y2]
            
						# фильтр размера и пропорций
            width = bbox[2] - bbox[0]
            height = bbox[3] - bbox[1]
            
            if our_class == "person":
                if width < 20 or height < 40: # Слишком маленький объект
                    continue
                if width > height * 1.5: # Слишком широкий (машины, блоки)
                    continue

            detection = {
                "cls": our_class,
                "bbox": bbox,
                "conf": confidence,
            }
            detections.append(detection)

    # Валидация по контракту
    validate_detections(detections)

    return detections