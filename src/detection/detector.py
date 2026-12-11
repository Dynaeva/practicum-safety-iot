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
        # Для теста мы жестко задаем путь к скачанной PPE-модели.
        # В будущем сюда можно добавить проверку: если в конфиге указана модель,
        # которая умеет распознавать СИЗ, брать её. 
        # Сейчас мы принудительно используем лучшую открытую модель для СИЗ.
        
        # Если файла нет, YOLO попытается его скачать (так как он есть на HF)
        model_path = "melihuzunoglu/ppe-detection" 
        
        # Пытаемся загрузить модель. Ultralytics умеет сам скачивать модели с HuggingFace,
        # если передать ему имя репозитория. Но надежнее скачать напрямую.
        try:
            from huggingface_hub import hf_hub_download
            actual_path = hf_hub_download(repo_id="melihuzunoglu/ppe-detection", filename="best.pt")
            _model = YOLO(actual_path)
        except ImportError:
            # Фоллбэк, если huggingface_hub не установлен (но мы его поставили)
            _model = YOLO(model_path)
            
    return _model


def detect(frame) -> list[dict]:
    """
    Детекция объектов на кадре с помощью YOLO.

    Args:
        frame: Кадр изображения (numpy array из OpenCV).

    Returns:
        Список словарей по контракту:
        {"cls": "person" | "helmet" | "vest", "bbox": [x1, y1, x2, y2], "conf": 0.95}
    """
    config = load_config("config/config.yaml")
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
            # Получаем имя класса, которое предсказала модель (например, "Human" или "Helmet")
            class_name = model.names[class_id]

            # Проверяем, есть ли этот класс в нашем маппинге
            our_class = PPE_TO_OUR_CLASSES.get(class_name)
            if our_class is None:
                continue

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