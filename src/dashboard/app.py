import sys
import os
import cv2
import numpy as np
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QLabel, QFrame, QTableWidget, QTableWidgetItem, QHeaderView)
from PyQt5.QtCore import QTimer, Qt
from PyQt5.QtGui import QImage, QPixmap, QFont, QColor
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from src.detection.detector import detect
from src.tracking.tracker import track
from src.tracking.events import build_events 
from src.db.database import init_db, clear_db, save_events, get_stats, get_recent_events, get_violations_by_type

class MonitoringApp(QMainWindow):
    def __init__(self, video_path):
        super().__init__()
        self.video_path = video_path
        self.cap = cv2.VideoCapture(video_path)
        self.frame_idx = 0
        
        self.history_time = []
        self.history_pct = []
        
        clear_db()
        init_db()

        self.setWindowTitle("Мониторинг СИЗ в реальном времени")
        self.resize(1400, 850)
        
        self.setStyleSheet("""
            QMainWindow { background-color: qlineargradient(spread:pad, x1:0, y1:0, x2:1, y2:0, stop:0 #f5f7fa, stop:1 #e2d1f9); }
            QFrame { background-color: white; border-radius: 15px; }
            QLabel { font-family: Arial; }
            QTableWidget { border: none; background-color: white; }
        """)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(15)

        # 1. ВЕРХНИЙ РЯД
        top_layout = QHBoxLayout()
        self.card_people = self.create_card("👥", "0", "Всего людей\nна объекте", "#1f77b4")
        self.card_helmet = self.create_card("🛡️", "0%", "СИЗ надеты\n(норма >= 90%)", "#2ca02c")
        self.card_viol = self.create_card("⚠️", "0", "Нарушения\nза сегодня", "#d62728")
        self.card_time = self.create_card("⏱️", "14 мин", "Среднее время\nреагирования", "#9467bd")
        
        top_layout.addWidget(self.card_people)
        top_layout.addWidget(self.card_helmet)
        top_layout.addWidget(self.card_viol)
        top_layout.addWidget(self.card_time)
        main_layout.addLayout(top_layout)

        # 2. СРЕДНИЙ РЯД
        middle_layout = QHBoxLayout()
        video_frame = QFrame()
        video_layout = QVBoxLayout(video_frame)
        video_layout.setContentsMargins(10, 10, 10, 10)
        
        video_header = QLabel("Видео с камеры №1")
        video_header.setStyleSheet("background-color: #3b3a4f; color: white; padding: 12px; border-radius: 10px; font-weight: bold; font-size: 14px;")
        self.video_label = QLabel()
        self.video_label.setAlignment(Qt.AlignCenter)
        
        video_layout.addWidget(video_header)
        video_layout.addWidget(self.video_label)
        
        charts_layout = QVBoxLayout()
        chart_ppe_frame = QFrame()
        chart_ppe_layout = QVBoxLayout(chart_ppe_frame)
        chart_ppe_layout.addWidget(QLabel("<b>Статистика по СИЗ</b>"))
        self.fig_ppe = Figure(figsize=(5, 3), facecolor='none')
        self.canvas_ppe = FigureCanvas(self.fig_ppe)
        chart_ppe_layout.addWidget(self.canvas_ppe)
        
        chart_line_frame = QFrame()
        chart_line_layout = QVBoxLayout(chart_line_frame)
        chart_line_layout.addWidget(QLabel("<b>Динамика соблюдения требований</b>"))
        self.fig_line = Figure(figsize=(5, 2.5), facecolor='none')
        self.canvas_line = FigureCanvas(self.fig_line)
        chart_line_layout.addWidget(self.canvas_line)
        
        charts_layout.addWidget(chart_ppe_frame)
        charts_layout.addWidget(chart_line_frame)
        
        middle_layout.addWidget(video_frame, stretch=6)
        middle_layout.addLayout(charts_layout, stretch=4)
        main_layout.addLayout(middle_layout, stretch=5)

        # 3. НИЖНИЙ РЯД
        bottom_layout = QHBoxLayout()
        table_frame = QFrame()
        table_layout = QVBoxLayout(table_frame)
        table_layout.addWidget(QLabel("<b>Последние события</b>"))
        
        # ИЗМЕНЕНО: Теперь 5 колонок (добавили Человека)
        self.table = QTableWidget(5, 5) 
        self.table.setHorizontalHeaderLabels(["Время", "Событие", "Человек (ID)", "Камера", "Статус"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(26)
        table_layout.addWidget(self.table)
        
        chart_viol_frame = QFrame()
        chart_viol_layout = QVBoxLayout(chart_viol_frame)
        chart_viol_layout.addWidget(QLabel("<b>Типы нарушений</b>"))
        self.fig_viol = Figure(figsize=(5, 3), facecolor='none')
        self.canvas_viol = FigureCanvas(self.fig_viol)
        chart_viol_layout.addWidget(self.canvas_viol)
        
        bottom_layout.addWidget(table_frame)
        bottom_layout.addWidget(chart_viol_frame)
        main_layout.addLayout(bottom_layout, stretch=3)

        self.timer = QTimer()
        self.timer.timeout.connect(self.update_frame)
        self.timer.start(30) 

        self.update_dashboard_data()

    def create_card(self, icon, value, title, color):
        frame = QFrame()
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(15)
        
        lbl_icon = QLabel(icon)
        lbl_icon.setStyleSheet("font-size: 45px; background: transparent;")
        lbl_val = QLabel(value)
        lbl_val.setStyleSheet(f"color: {color}; font-size: 38px; font-weight: bold; background: transparent;")
        lbl_title = QLabel(title)
        lbl_title.setStyleSheet("color: gray; font-size: 13px; background: transparent;")
        lbl_title.setWordWrap(True)
        
        layout.addWidget(lbl_icon)
        layout.addWidget(lbl_val)
        layout.addWidget(lbl_title)
        layout.addStretch()
        frame.value_label = lbl_val 
        return frame

    def update_frame(self):
        ret, frame = self.cap.read()
        if not ret:
            self.timer.stop()
            return

        detections = detect(frame)
        tracked = track(detections, self.frame_idx)
        
        events = build_events(tracked, self.frame_idx)
        save_events(events, camera_id="Камера №1")
        
        for obj in tracked:
            x1, y1, x2, y2 = map(int, obj["bbox"])
            color = (0, 255, 0) if obj["cls"] == "person" else (0, 165, 255)
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            label = obj["cls"]
            if "track_id" in obj:
                label += f' #{obj["track_id"]}'
            cv2.putText(frame, label, (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)

        rgb_image = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb_image.shape
        qt_img = QImage(rgb_image.data, w, h, ch * w, QImage.Format_RGB888)
        self.video_label.setPixmap(QPixmap.fromImage(qt_img).scaled(800, 480, Qt.KeepAspectRatio, Qt.SmoothTransformation))

        if self.frame_idx % 10 == 0:
            self.update_dashboard_data()

        if self.frame_idx % 30 == 0 and self.frame_idx > 0:
            stats = get_stats()
            total = stats["total_persons"]
            no_helmet = stats["persons_without_helmet"]
            no_vest = stats["persons_without_vest"]
            
            h_pct = int(100 - (no_helmet / total * 100)) if total > 0 else 100
            v_pct = int(100 - (no_vest / total * 100)) if total > 0 else 100
            o_pct = int((h_pct + v_pct) / 2)
            
            self.history_time.append(self.frame_idx // 30)
            self.history_pct.append(o_pct)

        self.frame_idx += 1

    def update_dashboard_data(self):
        stats = get_stats()
        total = stats["total_persons"]
        no_helmet = stats["persons_without_helmet"]
        no_vest = stats["persons_without_vest"]
        total_violations = stats["total_violations"]
        
        helmet_pct = int(100 - (no_helmet / total * 100)) if total > 0 else 100
        vest_pct = int(100 - (no_vest / total * 100)) if total > 0 else 100
        overall_pct = int((helmet_pct + vest_pct) / 2)

        self.card_people.value_label.setText(str(total))
        self.card_viol.value_label.setText(str(total_violations)) 
        self.card_helmet.value_label.setText(f"{overall_pct}%")
        
        if overall_pct >= 90:
            self.card_helmet.value_label.setStyleSheet("color: #2ca02c; font-size: 38px; font-weight: bold; background: transparent;")
        else:
            self.card_helmet.value_label.setStyleSheet("color: #d62728; font-size: 38px; font-weight: bold; background: transparent;")

        # ИЗМЕНЕНО: Обновление таблицы (5 колонок)
        events = get_recent_events(limit=5)
        self.table.setRowCount(len(events))
        for row, ev in enumerate(events):
            self.table.setItem(row, 0, QTableWidgetItem(ev["timestamp"][11:19]))
            
            event_map = {
                "helmet_on": "Есть каска", "helmet_off": "Нет каски",
                "vest_on": "Есть жилет", "vest_off": "Нет жилета",
                "person_appeared": "Появился", "person_left": "Ушел"
            }
            self.table.setItem(row, 1, QTableWidgetItem(event_map.get(ev["event_type"], ev["event_type"])))
            
            # НОВОЕ: Выводим ID человека
            self.table.setItem(row, 2, QTableWidgetItem(f"#{ev['track_id']}"))
            
            self.table.setItem(row, 3, QTableWidgetItem("Камера №1"))
            
            is_violation = ev["event_type"] in ["helmet_off", "vest_off"]
            status_item = QTableWidgetItem("Нарушение" if is_violation else "В норме")
            status_item.setForeground(QColor("#d62728") if is_violation else QColor("#2ca02c"))
            self.table.setItem(row, 4, status_item)

        # --- ГРАФИК СИЗ ---
        self.fig_ppe.clear()
        
        ax1 = self.fig_ppe.add_axes([0.0, 0.1, 0.35, 0.8])
        pie_color = '#2ca02c' if overall_pct >= 90 else '#d62728'
        ax1.pie([overall_pct, 100-overall_pct], colors=[pie_color, '#eeeeee'], 
                startangle=90, counterclock=False, wedgeprops=dict(width=0.3, edgecolor='w'))
        
        text_label = "в норме" if overall_pct >= 90 else "тревога"
        ax1.text(0, 0, f"{overall_pct}%\n{text_label}", ha='center', va='center', fontsize=11, fontweight='bold', color=pie_color)
        ax1.axis('equal')

        ax2 = self.fig_ppe.add_axes([0.38, 0.1, 0.6, 0.8])
        ax2.axis('off')
        
        ax2.plot([0, 1], [0.7, 0.7], color='#e0e0e0', lw=8, solid_capstyle='round')
        ax2.plot([0, helmet_pct/100], [0.7, 0.7], color='#ffcc00', lw=8, solid_capstyle='round')
        ax2.text(0, 0.85, "Каска", fontsize=11, fontweight='bold')
        ax2.text(1.05, 0.7, f"{helmet_pct}%", va='center', fontsize=11, color='#ffcc00', fontweight='bold')

        ax2.plot([0, 1], [0.3, 0.3], color='#e0e0e0', lw=8, solid_capstyle='round')
        ax2.plot([0, vest_pct/100], [0.3, 0.3], color='#ff7f0e', lw=8, solid_capstyle='round')
        ax2.text(0, 0.45, "Жилет", fontsize=11, fontweight='bold')
        ax2.text(1.05, 0.3, f"{vest_pct}%", va='center', fontsize=11, color='#ff7f0e', fontweight='bold')

        ax2.set_xlim(-0.05, 1.2)
        ax2.set_ylim(0, 1)
        self.canvas_ppe.draw()

        # --- ГРАФИК ДИНАМИКИ ---
        self.fig_line.clear()
        ax_line = self.fig_line.add_subplot(111)
        
        if self.history_time:
            ax_line.plot(self.history_time, self.history_pct, marker='o', color='#9467bd', linewidth=2)
            ax_line.set_ylim(0, 105)
            ax_line.set_xlabel("Время видео (сек)", fontsize=9)
            ax_line.set_ylabel("% соблюдения", fontsize=9)
            ax_line.axhline(y=90, color='#d62728', linestyle='--', alpha=0.5)
        else:
            ax_line.text(0.5, 0.5, "График появится при воспроизведении", ha='center', va='center', transform=ax_line.transAxes)
            ax_line.set_xticks([])
            ax_line.set_yticks([])
            
        ax_line.spines['top'].set_visible(False)
        ax_line.spines['right'].set_visible(False)
        self.canvas_line.draw()

        # --- ГРАФИК НАРУШЕНИЙ ---
        self.fig_viol.clear()
        viol_data = get_violations_by_type()
        
        helmet_viols = sum(v["count"] for v in viol_data if v["type"] == "helmet_off")
        vest_viols = sum(v["count"] for v in viol_data if v["type"] == "vest_off")
        total_viols = helmet_viols + vest_viols
        
        h_viol_pct = int(helmet_viols / total_viols * 100) if total_viols > 0 else 0
        v_viol_pct = int(vest_viols / total_viols * 100) if total_viols > 0 else 0
        
        ax_v1 = self.fig_viol.add_axes([0.0, 0.1, 0.35, 0.8])
        if total_viols > 0:
            ax_v1.pie([helmet_viols, vest_viols], colors=['#d62728', '#ff7f0e'], startangle=90, wedgeprops=dict(width=0.4, edgecolor='w'))
            ax_v1.text(0, 0, f"{total_viols}\nвсего", ha='center', va='center', fontsize=12, fontweight='bold')
        else:
            ax_v1.pie([1], colors=['#eeeeee'], wedgeprops=dict(width=0.4, edgecolor='w'))
            ax_v1.text(0, 0, "0\nнарушений", ha='center', va='center', fontsize=10, color='gray')
        ax_v1.axis('equal')

        ax_v2 = self.fig_viol.add_axes([0.38, 0.1, 0.6, 0.8])
        ax_v2.axis('off')
        
        ax_v2.plot([0, 1], [0.7, 0.7], color='#e0e0e0', lw=8, solid_capstyle='round')
        ax_v2.plot([0, h_viol_pct/100], [0.7, 0.7], color='#d62728', lw=8, solid_capstyle='round')
        ax_v2.text(0, 0.85, "Без каски", fontsize=11, fontweight='bold')
        ax_v2.text(1.05, 0.7, f"{h_viol_pct}%", va='center', fontsize=11, color='#d62728', fontweight='bold')

        ax_v2.plot([0, 1], [0.3, 0.3], color='#e0e0e0', lw=8, solid_capstyle='round')
        ax_v2.plot([0, v_viol_pct/100], [0.3, 0.3], color='#ff7f0e', lw=8, solid_capstyle='round')
        ax_v2.text(0, 0.45, "Без жилета", fontsize=11, fontweight='bold')
        ax_v2.text(1.05, 0.3, f"{v_viol_pct}%", va='center', fontsize=11, color='#ff7f0e', fontweight='bold')

        ax_v2.set_xlim(-0.05, 1.2)
        ax_v2.set_ylim(0, 1)
        self.canvas_viol.draw()

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Использование: python app.py <путь_к_видео>")
        sys.exit(1)
    app = QApplication(sys.argv)
    window = MonitoringApp(sys.argv[1])
    window.show()
    sys.exit(app.exec_())