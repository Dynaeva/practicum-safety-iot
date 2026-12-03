from ultralytics import YOLO
from src.common.config import load_config
from src.common.contract import validate_detections

# Маппинг COCO class_id -> наши классы
# В COCO: 0 = person, helmet/vest отсутствуют
COCO_TO_OUR_CLASSES = {
    0: "person",
    # 81: "helmet",  # нужна кастомная модель
    # 82: "vest",    # нужна кастомная модель
}

_model = None


def get_model() -> YOLO:
    """Инициализирует и возвращает модель YOLO (singleton)."""
    global _model
    if _model is None:
        config = load_config("config/config.yaml")  # <-- явный путь
        model_path = config["detection"]["model_path"]
        _model = YOLO(model_path)
    return _model


def detect(frame) -> list[dict]:
    """
    Детекция объектов на кадре с помощью YOLO.
    
    Args:
        frame: Кадр изображения (numpy array из OpenCV).
        
    Returns:
        Список словарей по контракту:
        {"cls": "person", "bbox": [x1, y1, x2, y2], "conf": 0.95}
    """
    config = load_config("config/config.yaml")  # <-- явный путь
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
            coco_class_id = int(box.cls[0].item())
            
            # Проверяем, есть ли этот класс в нашем маппинге
            if coco_class_id not in COCO_TO_OUR_CLASSES:
                continue
                
            our_class = COCO_TO_OUR_CLASSES[coco_class_id]
            
            # Проверяем, разрешён ли этот класс в конфиге
            if our_class not in allowed_classes:
                continue
            
            confidence = float(box.conf[0].item())
            bbox = [float(x) for x in box.xyxy[0].tolist()]  # [x1, y1, x2, y2]
            
            detection = {
                "cls": our_class,
                "bbox": bbox,
                "conf": confidence,
            }
            detections.append(detection)
    
    # Валидация по контракту
    validate_detections(detections)
    
    return detections