from src.common.contract import validate_detections, validate_tracked_objects


_tracker_state = {
    "next_id": 1,
    "active_tracks": {},
}


def _iou(bbox1, bbox2):
    x1 = max(bbox1[0], bbox2[0])
    y1 = max(bbox1[1], bbox2[1])
    x2 = min(bbox1[2], bbox2[2])
    y2 = min(bbox1[3], bbox2[3])
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    area1 = (bbox1[2] - bbox1[0]) * (bbox1[3] - bbox1[1])
    area2 = (bbox2[2] - bbox2[0]) * (bbox2[3] - bbox2[1])
    union = area1 + area2 - inter
    return inter / union if union > 0 else 0.0


# функция расстояния между центрами
def _center_distance(bbox1, bbox2):
    """Считает расстояние между центрами двух рамок."""
    cx1 = (bbox1[0] + bbox1[2]) / 2
    cy1 = (bbox1[1] + bbox1[3]) / 2
    cx2 = (bbox2[0] + bbox2[2]) / 2
    cy2 = (bbox2[1] + bbox2[3]) / 2
    return ((cx1 - cx2) ** 2 + (cy1 - cy2) ** 2) ** 0.5


def track(objects: list[dict], frame_idx: int) -> list[dict]:
    """
    Принимает список объектов от детекции (контракт 1).
    Возвращает тот же список, но с track_id у person (контракт 2).
    """
    validate_detections(objects)

    persons = [o for o in objects if o["cls"] == "person"]
    others = [o for o in objects if o["cls"] != "person"]

    result = []
    used_tracks = set()

    for person in persons:
        best_iou = 0.0
        best_dist = float('inf')
        best_tid = None
        
        # поиск по пересечению или по центрам
        for tid, tr in _tracker_state["active_tracks"].items():
            iou_val = _iou(person["bbox"], tr["bbox"])
            dist = _center_distance(person["bbox"], tr["bbox"])
            
            # Либо рамки пересеклись (IoU > 0.15), либо центры близко (< 60 пикселей)
            if (iou_val > best_iou and iou_val > 0.15) or (dist < 60 and dist < best_dist):
                best_iou = iou_val
                best_dist = dist
                best_tid = tid

        if best_tid is not None:
            _tracker_state["active_tracks"][best_tid]["bbox"] = person["bbox"]
            _tracker_state["active_tracks"][best_tid]["age"] = 0
            used_tracks.add(best_tid)
            out = dict(person)
            out["track_id"] = best_tid
            result.append(out)
        else:
            tid = _tracker_state["next_id"]
            _tracker_state["next_id"] += 1
            _tracker_state["active_tracks"][tid] = {
                "bbox": person["bbox"],
                "age": 0,
            }
            out = dict(person)
            out["track_id"] = tid
            result.append(out)

    # стареем треки, которые не сопоставились
    for tid in list(_tracker_state["active_tracks"].keys()):
        if tid not in used_tracks:
            _tracker_state["active_tracks"][tid]["age"] += 1
            if _tracker_state["active_tracks"][tid]["age"] > 30:
                del _tracker_state["active_tracks"][tid]

    for obj in others:
        result.append(obj)

    validate_tracked_objects(result)
    return result