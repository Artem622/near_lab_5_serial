import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import serial
import serial.tools.list_ports
import time
from collections import deque
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import threading
import csv
import os
from datetime import datetime


class GSRMonitor:
    def __init__(self, root):
        self.root = root
        self.root.title("Advanced Sensor Monitor - Real Time")
        self.root.geometry("1400x900")

        # Переменные для записи
        self.recording = False
        self.record_start_time = None
        self.csv_file = None
        self.csv_writer = None
        self.recorded_data = []

        # Настройки по умолчанию
        self.PORT = None
        self.BAUDRATE = 115200
        self.CHANNEL = 'A0'
        self.ser = None

        # Данные для графика
        self.x_data = deque(maxlen=1000)  # Увеличим буфер для прокрутки
        self.y_data = deque(maxlen=1000)
        self.counter = 0
        self.running = True

        # Переменные для прокрутки
        self.visible_points = 500  # Количество видимых точек
        self.scroll_position = 0  # Текущая позиция прокрутки

        self.setup_ui()
        self.refresh_ports()
        self.start_serial_reading()

    def setup_ui(self):
        # Основной фрейм
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)

        # Верхняя панель настроек
        self.setup_control_panel(main_frame)

        # Панель информации
        self.setup_info_panel(main_frame)

        # График с прокруткой
        self.setup_plot_with_scroll(main_frame)

        # Панель управления записью
        self.setup_recording_panel(main_frame)

    def setup_control_panel(self, parent):
        control_frame = ttk.LabelFrame(parent, text="⚙️ Connection Settings", padding=15)
        control_frame.pack(fill=tk.X, pady=(0, 15))

        # Первая строка настроек
        row1 = ttk.Frame(control_frame)
        row1.pack(fill=tk.X, pady=5)

        # Выбор порта
        ttk.Label(row1, text="Port:", font=("Arial", 10)).pack(side=tk.LEFT, padx=(0, 5))
        self.port_var = tk.StringVar()
        self.port_combo = ttk.Combobox(row1, textvariable=self.port_var, width=20, state="readonly")
        self.port_combo.pack(side=tk.LEFT, padx=5)

        # Кнопка обновления портов
        ttk.Button(row1, text="🔄 Refresh", command=self.refresh_ports).pack(side=tk.LEFT, padx=5)

        # Выбор скорости
        ttk.Label(row1, text="Baudrate:", font=("Arial", 10)).pack(side=tk.LEFT, padx=(20, 5))
        self.baudrate_var = tk.StringVar(value="115200")
        baudrates = ["9600", "19200", "38400", "57600", "115200"]
        self.baudrate_combo = ttk.Combobox(row1, textvariable=self.baudrate_var,
                                           values=baudrates, width=10, state="readonly")
        self.baudrate_combo.pack(side=tk.LEFT, padx=5)

        # Выбор канала
        ttk.Label(row1, text="Channel:", font=("Arial", 10)).pack(side=tk.LEFT, padx=(20, 5))
        self.channel_var = tk.StringVar(value="A0")
        channels = ["A0", "A1", "A2", "A3", "A4", "A5"]
        self.channel_combo = ttk.Combobox(row1, textvariable=self.channel_var,
                                          values=channels, width=8, state="readonly")
        self.channel_combo.pack(side=tk.LEFT, padx=5)

        # Кнопка подключения
        self.connect_btn = ttk.Button(row1, text="🔌 Connect", command=self.toggle_connection)
        self.connect_btn.pack(side=tk.RIGHT, padx=5)

    def setup_info_panel(self, parent):
        info_frame = ttk.Frame(parent)
        info_frame.pack(fill=tk.X, pady=(0, 15))

        # Статус подключения
        self.status_var = tk.StringVar(value="🔌 Disconnected")
        status_label = ttk.Label(info_frame, textvariable=self.status_var,
                                 font=("Arial", 11), foreground="red")
        status_label.pack(side=tk.LEFT, padx=10)

        # Счетчик данных
        self.counter_var = tk.StringVar(value="📊 Data points: 0")
        counter_label = ttk.Label(info_frame, textvariable=self.counter_var,
                                  font=("Arial", 11))
        counter_label.pack(side=tk.LEFT, padx=20)

        # Текущее значение
        self.value_var = tk.StringVar(value="🎯 Current value: --")
        value_label = ttk.Label(info_frame, textvariable=self.value_var,
                                font=("Arial", 11))
        value_label.pack(side=tk.LEFT, padx=20)

        # Статус записи
        self.record_status_var = tk.StringVar(value="🔴 Recording: OFF")
        record_status_label = ttk.Label(info_frame, textvariable=self.record_status_var,
                                        font=("Arial", 11), foreground="red")
        record_status_label.pack(side=tk.RIGHT, padx=10)

    def setup_plot_with_scroll(self, parent):
        """Настройка графика с полосой прокрутки"""
        plot_frame = ttk.LabelFrame(parent, text="📈 Real-time Data with Scroll", padding=10)
        plot_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 15))

        # Фрейм для графика и прокрутки
        graph_scroll_frame = ttk.Frame(plot_frame)
        graph_scroll_frame.pack(fill=tk.BOTH, expand=True)

        # Создаем фигуру matplotlib
        self.fig, self.ax = plt.subplots(figsize=(12, 5))
        self.ax.set_facecolor('#f8f9fa')
        self.fig.patch.set_facecolor('#ffffff')

        # Настройки графика
        self.ax.set_ylim(0, 300)
        self.ax.set_xlim(0, self.visible_points)
        self.ax.set_title(f'Sensor Data - Channel {self.channel_var.get()} (Scroll to navigate)', fontsize=14, pad=20)
        self.ax.set_xlabel('Time (samples)', fontsize=12)
        self.ax.set_ylabel('Sensor Value', fontsize=12)
        self.ax.grid(True, alpha=0.3, linestyle='--')

        # Линия графика
        self.line, = self.ax.plot([], [], 'b-', linewidth=2, alpha=0.8)

        # Canvas для встраивания в Tkinter
        self.canvas = FigureCanvasTkAgg(self.fig, master=graph_scroll_frame)
        self.canvas.draw()
        self.canvas.get_tk_widget().pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Полоса прокрутки для графика
        scroll_frame = ttk.Frame(graph_scroll_frame)
        scroll_frame.pack(side=tk.RIGHT, fill=tk.Y)

        ttk.Label(scroll_frame, text="Scroll:", font=("Arial", 9)).pack(pady=(0, 5))

        self.scroll_var = tk.IntVar(value=0)
        self.scrollbar = ttk.Scale(scroll_frame,
                                   from_=0,
                                   to=100,
                                   orient=tk.VERTICAL,
                                   variable=self.scroll_var,
                                   command=self.on_scroll,
                                   length=300)
        self.scrollbar.pack(fill=tk.Y, padx=5)

        # Кнопки управления прокруткой
        scroll_buttons_frame = ttk.Frame(scroll_frame)
        scroll_buttons_frame.pack(pady=10)

        ttk.Button(scroll_buttons_frame, text="⬆️", width=3,
                   command=self.scroll_up).pack(pady=2)
        ttk.Button(scroll_buttons_frame, text="⬇️", width=3,
                   command=self.scroll_down).pack(pady=2)
        ttk.Button(scroll_buttons_frame, text="🎯", width=3,
                   command=self.scroll_to_latest).pack(pady=2)

        # Информация о прокрутке
        self.scroll_info_var = tk.StringVar(value="Viewing: latest data")
        scroll_info_label = ttk.Label(scroll_frame, textvariable=self.scroll_info_var,
                                      font=("Arial", 8), foreground="gray")
        scroll_info_label.pack(pady=5)

    def setup_recording_panel(self, parent):
        record_frame = ttk.LabelFrame(parent, text="💾 Data Recording", padding=15)
        record_frame.pack(fill=tk.X)

        # Инструкция
        instruction_label = ttk.Label(record_frame,
                                      text="1. Connect to device → 2. Set save path → 3. Start recording",
                                      font=("Arial", 9), foreground="gray")
        instruction_label.pack(anchor=tk.W, pady=(0, 10))

        # Путь для сохранения
        path_row = ttk.Frame(record_frame)
        path_row.pack(fill=tk.X, pady=5)

        ttk.Label(path_row, text="Save to:", font=("Arial", 10)).pack(side=tk.LEFT)
        self.path_var = tk.StringVar(value=os.path.join(os.path.expanduser("~"), "sensor_data.csv"))
        path_entry = ttk.Entry(path_row, textvariable=self.path_var, width=50)
        path_entry.pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)

        ttk.Button(path_row, text="📁 Browse", command=self.browse_save_path).pack(side=tk.RIGHT, padx=5)

        # Кнопки управления записью
        button_row = ttk.Frame(record_frame)
        button_row.pack(fill=tk.X, pady=10)

        self.start_record_btn = ttk.Button(button_row, text="⏺️ START Recording",
                                           command=self.start_recording,
                                           state="disabled")
        self.start_record_btn.pack(side=tk.LEFT, padx=5)

        self.stop_record_btn = ttk.Button(button_row, text="⏹️ STOP Recording",
                                          command=self.stop_recording,
                                          state="disabled")
        self.stop_record_btn.pack(side=tk.LEFT, padx=5)

        # Информация о записи
        self.record_info_var = tk.StringVar(value="No active recording")
        record_info_label = ttk.Label(record_frame, textvariable=self.record_info_var,
                                      font=("Arial", 9), foreground="blue")
        record_info_label.pack(anchor=tk.W, pady=(5, 0))

        # Кнопки управления
        control_row = ttk.Frame(record_frame)
        control_row.pack(fill=tk.X, pady=10)

        ttk.Button(control_row, text="🗑️ Clear Graph", command=self.clear_plot).pack(side=tk.LEFT, padx=5)
        ttk.Button(control_row, text="📏 Auto Scroll", command=self.scroll_to_latest).pack(side=tk.LEFT, padx=5)
        ttk.Button(control_row, text="🚪 Exit", command=self.stop).pack(side=tk.RIGHT, padx=5)

    def on_scroll(self, value):
        """Обработчик прокрутки"""
        if len(self.x_data) > self.visible_points:
            max_scroll = len(self.x_data) - self.visible_points
            self.scroll_position = int(float(value) / 100 * max_scroll)
            self.update_plot_view()

    def scroll_up(self):
        """Прокрутка вверх (к более старым данным)"""
        if self.scroll_position > 0:
            self.scroll_position -= 10
            if self.scroll_position < 0:
                self.scroll_position = 0
            self.update_scrollbar_position()
            self.update_plot_view()

    def scroll_down(self):
        """Прокрутка вниз (к более новым данным)"""
        max_scroll = max(0, len(self.x_data) - self.visible_points)
        if self.scroll_position < max_scroll:
            self.scroll_position += 10
            if self.scroll_position > max_scroll:
                self.scroll_position = max_scroll
            self.update_scrollbar_position()
            self.update_plot_view()

    def scroll_to_latest(self):
        """Прокрутка к самым свежим данным"""
        self.scroll_position = max(0, len(self.x_data) - self.visible_points)
        self.update_scrollbar_position()
        self.update_plot_view()

    def update_scrollbar_position(self):
        """Обновление позиции полосы прокрутки"""
        max_scroll = max(1, len(self.x_data) - self.visible_points)
        if max_scroll > 0:
            scroll_percentage = (self.scroll_position / max_scroll) * 100
            self.scroll_var.set(scroll_percentage)

    def update_plot_view(self):
        """Обновление видимой области графика"""
        if len(self.x_data) > 0:
            start_idx = self.scroll_position
            end_idx = start_idx + self.visible_points

            # Обновляем отображаемые данные
            if len(self.x_data) >= end_idx:
                x_view = list(self.x_data)[start_idx:end_idx]
                y_view = list(self.y_data)[start_idx:end_idx]
            else:
                x_view = list(self.x_data)
                y_view = list(self.y_data)

            self.line.set_data(x_view, y_view)

            # Обновляем пределы оси X
            self.ax.set_xlim(start_idx, end_idx)

            # Обновляем информацию о прокрутке
            total_points = len(self.x_data)
            if total_points > self.visible_points:
                view_info = f"Viewing: {start_idx}-{min(end_idx, total_points)} of {total_points}"
                if end_idx >= total_points:
                    view_info += " (LATEST)"
            else:
                view_info = "Viewing: all data"

            self.scroll_info_var.set(view_info)

            self.canvas.draw_idle()

    def refresh_ports(self):
        """Обновление списка доступных портов"""
        ports = serial.tools.list_ports.comports()
        port_list = [port.device for port in ports]
        self.port_combo['values'] = port_list
        if port_list and not self.port_var.get():
            self.port_var.set(port_list[0])

    def toggle_connection(self):
        """Подключение/отключение от порта"""
        if self.ser and self.ser.is_open:
            self.disconnect_serial()
        else:
            self.connect_serial()

    def connect_serial(self):
        """Подключение к последовательному порту"""
        if not self.port_var.get():
            messagebox.showerror("Error", "Please select a port")
            return

        try:
            self.PORT = self.port_var.get()
            self.BAUDRATE = int(self.baudrate_var.get())
            self.CHANNEL = self.channel_var.get()

            self.ser = serial.Serial(self.PORT, self.BAUDRATE, timeout=1)
            time.sleep(2)
            self.ser.reset_input_buffer()

            self.status_var.set("✅ Connected to " + self.PORT)
            self.connect_btn.config(text="🔌 Disconnect")

            # Активируем кнопки записи
            self.start_record_btn.config(state="normal")
            self.record_info_var.set("Ready to record! Click 'START Recording'")

            # Обновляем заголовок графика
            self.ax.set_title(f'Sensor Data - Channel {self.CHANNEL} (Scroll to navigate)', fontsize=14, pad=20)
            self.canvas.draw()

        except Exception as e:
            messagebox.showerror("Connection Error", f"Failed to connect: {e}")
            self.status_var.set("❌ Connection failed")

    def disconnect_serial(self):
        """Отключение от порта"""
        if self.recording:
            self.stop_recording()

        if self.ser and self.ser.is_open:
            self.ser.close()

        self.status_var.set("🔌 Disconnected")
        self.connect_btn.config(text="🔌 Connect")
        self.start_record_btn.config(state="disabled")
        self.stop_record_btn.config(state="disabled")
        self.record_info_var.set("Connect to device to enable recording")

    def start_serial_reading(self):
        """Запуск потока для чтения данных"""

        def read_from_serial():
            while self.running:
                if self.ser and self.ser.is_open and self.ser.in_waiting >= 3:
                    try:
                        byte1 = self.ser.read(1)
                        byte2 = self.ser.read(1)

                        # Проверяем выбранный канал
                        expected_bytes = self.CHANNEL.encode('utf-8')
                        if byte1 == expected_bytes[0:1] and byte2 == expected_bytes[1:2]:
                            value_byte = self.ser.read(1)
                            sensor_value = ord(value_byte)
                            timestamp = time.time()

                            # Добавляем данные
                            self.x_data.append(self.counter)
                            self.y_data.append(sensor_value)
                            self.counter += 1

                            # Автопрокрутка к новым данным, если мы в конце
                            if self.scroll_position >= len(self.x_data) - self.visible_points - 10:
                                self.scroll_to_latest()

                            # Записываем в файл если включена запись
                            if self.recording:
                                elapsed = time.time() - self.record_start_time
                                self.recorded_data.append({
                                    'timestamp': timestamp,
                                    'value': sensor_value,
                                    'counter': self.counter
                                })
                                if self.csv_writer:
                                    self.csv_writer.writerow([
                                        timestamp,
                                        sensor_value,
                                        self.counter,
                                        self.CHANNEL
                                    ])
                                    # Обновляем информацию о записи
                                    self.record_info_var.set(
                                        f"Recording... {len(self.recorded_data)} points | "
                                        f"Elapsed: {elapsed:.1f}s"
                                    )

                            # Обновляем UI в основном потоке
                            self.root.after(0, self.update_display, sensor_value)

                    except Exception as e:
                        self.root.after(0, lambda: self.status_var.set(f"Read error: {e}"))

                time.sleep(0.001)

        self.serial_thread = threading.Thread(target=read_from_serial, daemon=True)
        self.serial_thread.start()

    def update_display(self, value):
        """Обновление графика и информации"""
        if self.x_data and self.y_data:
            # Обновляем график
            self.update_plot_view()

            # Обновляем информацию
            self.counter_var.set(f"📊 Data points: {self.counter}")
            self.value_var.set(f"🎯 Current value: {value}")

    def browse_save_path(self):
        """Выбор пути для сохранения файла"""
        filename = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
            title="Save recording as...",
            initialfile=f"sensor_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        )
        if filename:
            self.path_var.set(filename)
            if self.ser and self.ser.is_open:
                self.record_info_var.set(f"Will save to: {os.path.basename(filename)}")

    def start_recording(self):
        """Начало записи данных в файл"""
        if not self.ser or not self.ser.is_open:
            messagebox.showerror("Error", "Not connected to any device")
            return

        if not self.path_var.get():
            messagebox.showerror("Error", "Please select a save path first")
            return

        try:
            self.csv_file = open(self.path_var.get(), 'w', newline='', encoding='utf-8')
            self.csv_writer = csv.writer(self.csv_file)
            # Записываем заголовок
            self.csv_writer.writerow(['timestamp', 'value', 'counter', 'channel'])

            self.recording = True
            self.record_start_time = time.time()
            self.recorded_data = []

            self.record_status_var.set("🟢 Recording: ON")
            self.start_record_btn.config(state="disabled")
            self.stop_record_btn.config(state="normal")

            self.record_info_var.set(f"Recording started! Saving to: {os.path.basename(self.path_var.get())}")

            messagebox.showinfo("Recording Started",
                                f"Data recording started!\n"
                                f"File: {self.path_var.get()}\n"
                                f"Data will be saved in real-time.")

        except Exception as e:
            messagebox.showerror("Error", f"Failed to start recording: {e}")

    def stop_recording(self):
        """Остановка записи данных"""
        if self.recording:
            self.recording = False

            if self.csv_file:
                self.csv_file.close()
                self.csv_file = None
                self.csv_writer = None

            duration = time.time() - self.record_start_time
            data_points = len(self.recorded_data)

            self.record_status_var.set("🔴 Recording: OFF")
            self.start_record_btn.config(state="normal")
            self.stop_record_btn.config(state="disabled")

            self.record_info_var.set(
                f"Recording saved! {data_points} points | "
                f"Duration: {duration:.1f}s | "
                f"File: {os.path.basename(self.path_var.get())}"
            )

            messagebox.showinfo("Recording Stopped",
                                f"Recording completed!\n\n"
                                f"📊 Data points: {data_points}\n"
                                f"⏱️ Duration: {duration:.1f} seconds\n"
                                f"📁 File: {self.path_var.get()}\n"
                                f"📈 Average rate: {data_points / duration:.1f} points/second")

    def clear_plot(self):
        """Очистка графика"""
        self.x_data.clear()
        self.y_data.clear()
        self.counter = 0
        self.scroll_position = 0
        self.scroll_var.set(0)
        self.line.set_data([], [])
        self.ax.set_xlim(0, self.visible_points)
        self.canvas.draw()
        self.counter_var.set("📊 Data points: 0")
        self.value_var.set("🎯 Current value: --")
        self.scroll_info_var.set("Viewing: latest data")

    def stop(self):
        """Корректное завершение работы"""
        if self.recording:
            self.stop_recording()

        self.running = False
        if self.ser and self.ser.is_open:
            self.ser.close()
        self.root.quit()
        self.root.destroy()


def main():
    # Создаем главное окно
    root = tk.Tk()

    # Настройка стиля
    style = ttk.Style()
    style.configure('TButton', font=('Arial', 10))
    style.configure('TLabel', font=('Arial', 10))
    style.configure('TLabelframe', font=('Arial', 11, 'bold'))
    style.configure('TLabelframe.Label', font=('Arial', 11, 'bold'))

    # Создаем приложение
    app = GSRMonitor(root)

    # Обработчик закрытия окна
    root.protocol("WM_DELETE_WINDOW", app.stop)

    # Запускаем главный цикл
    root.mainloop()


if __name__ == "__main__":
    main()