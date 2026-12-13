from datetime import datetime, timezone
from src.common.contract import validate_events


class EventTracker:
    def __init__(self):
        self.person_state = {}

    def _is_helmet_on_person(self, person_bbox, helmet_bbox):
        """Центр каски внутри bbox человека."""
        px1, py1, px2, py2 = person_bbox
        hx1, hy1, hx2, hy2 = helmet_bbox
        cx = (hx1 + hx2) / 2
        cy = (hy1 + hy2) / 2
        return px1 <= cx <= px2 and py1 <= cy <= py2

    def build_events(self, frame_idx: int, tracked_objects: list) -> list[dict]:
        """Генерирует события по списку объектов с track_id."""
        events = []
        current_ids = set()
        
        # Порог пропусков в кадрах (чтобы отсечь ложные срабатывания нейросети)
        # Если каска/жилет пропали меньше, чем на 30 кадров, мы считаем, что они надеты
        MISS_THRESHOLD = 45 

        persons = {
            o["track_id"]: o
            for o in tracked_objects
            if o["cls"] == "person" and "track_id" in o
        }
        helmets = [
            o for o in tracked_objects if o["cls"] in ["helmet", "hardhat"]
        ]
        vests = [
            o for o in tracked_objects if o["cls"] in ["vest", "hi-vis", "safety_vest"]
        ]

        # Формируем timestamp в формате ISO 8601 (строка)
        timestamp = datetime.now(timezone.utc).isoformat()

        for tid, person in persons.items():
            current_ids.add(tid)
            
            # Если человека видим впервые — создаем для него запись
            if tid not in self.person_state:
                events.append({
                    "event_type": "person_appeared",
                    "track_id": tid,
                    "frame": frame_idx,
                    "timestamp": timestamp,
                    "confidence": person.get("conf", 1.0),
                })
                self.person_state[tid] = {
                    "has_helmet": False,
                    "has_vest": False,
                    "last_seen": frame_idx,
                    "helmet_miss_count": 0,  # НОВОЕ: счетчик пропусков каски
                    "vest_miss_count": 0     # НОВОЕ: счетчик пропусков жилета
                }

            self.person_state[tid]["last_seen"] = frame_idx

            # --- ПРОВЕРКА КАСКИ ---
            has_helmet = False
            for h in helmets:
                if self._is_helmet_on_person(person["bbox"], h["bbox"]):
                    has_helmet = True
                    break

            if has_helmet:
                # Если каску видим, сбрасываем счетчик пропусков
                self.person_state[tid]["helmet_miss_count"] = 0
                
                # Если до этого ее не было, генерируем событие "надел"
                if not self.person_state[tid]["has_helmet"]:
                    events.append({
                        "event_type": "helmet_on",
                        "track_id": tid,
                        "frame": frame_idx,
                        "timestamp": timestamp,
                        "confidence": person.get("conf", 1.0),
                    })
                    self.person_state[tid]["has_helmet"] = True
            else:
                # Если каски не видим, но она была надета
                if self.person_state[tid]["has_helmet"]:
                    self.person_state[tid]["helmet_miss_count"] += 1
                    
                    # Фиксируем нарушение только если пропала дольше порога
                    if self.person_state[tid]["helmet_miss_count"] > MISS_THRESHOLD:
                        events.append({
                            "event_type": "helmet_off",
                            "track_id": tid,
                            "frame": frame_idx,
                            "timestamp": timestamp,
                            "confidence": person.get("conf", 1.0),
                        })
                        self.person_state[tid]["has_helmet"] = False


            # --- ПРОВЕРКА ЖИЛЕТА ---
            has_vest = False
            for v in vests:
                if self._is_helmet_on_person(person["bbox"], v["bbox"]):
                    has_vest = True
                    break

            if has_vest:
                self.person_state[tid]["vest_miss_count"] = 0
                
                if not self.person_state[tid]["has_vest"]:
                    events.append({
                        "event_type": "vest_on",
                        "track_id": tid,
                        "frame": frame_idx,
                        "timestamp": timestamp,
                        "confidence": person.get("conf", 1.0),
                    })
                    self.person_state[tid]["has_vest"] = True
            else:
                if self.person_state[tid]["has_vest"]:
                    self.person_state[tid]["vest_miss_count"] += 1
                    
                    if self.person_state[tid]["vest_miss_count"] > MISS_THRESHOLD:
                        events.append({
                            "event_type": "vest_off",
                            "track_id": tid,
                            "frame": frame_idx,
                            "timestamp": timestamp,
                            "confidence": person.get("conf", 1.0),
                        })
                        self.person_state[tid]["has_vest"] = False


        # Человек ушёл из кадра (если его нет больше 30 кадров)
        for tid, state in list(self.person_state.items()):
            if tid not in current_ids and frame_idx - state["last_seen"] > 30:
                events.append({
                    "event_type": "person_left",
                    "track_id": tid,
                    "frame": frame_idx,
                    "timestamp": timestamp,
                    "confidence": 1.0,
                })
                del self.person_state[tid]

        validate_events(events)
        return events


# Глобальный экземпляр — состояние сохраняется между кадрами
_tracker = EventTracker()


def build_events(tracked_objects: list[dict], frame_idx: int) -> list[dict]:
    """
    Обёртка под интерфейс main.py: build_events(tracked, frame_idx).
    Оля заменит заглушку в main.py на:
        from src.tracking.events import build_events
    """
    return _tracker.build_events(frame_idx, tracked_objects)