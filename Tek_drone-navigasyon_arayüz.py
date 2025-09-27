import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
from digi.xbee.devices import XBeeDevice
import time
import serial.tools.list_ports

BAUD_RATE = 57600
DISCOVERY_TIMEOUT = 10

class NoktaPanel:
    def __init__(self, master, node_id, send_func, max_points=3):
        self.master = master
        self.node_id = node_id
        self.send_func = send_func
        self.current_index = 1
        self.entries = {}
        self.frame = ttk.LabelFrame(master, text=f"{node_id} Görevleri")
        self.frame.pack(fill="x", padx=5, pady=5)
        self.build_next_point()
        self.activate_point_inputs("N1")
        self.max_points = max_points

    def build_next_point(self):
        idx = self.current_index
        label = f"N{idx}"
        row = len(self.entries)
        lat_var = tk.StringVar()
        lon_var = tk.StringVar()
        alt_var = tk.StringVar()
        wait_var = tk.StringVar()
        speed_var = tk.StringVar()

        status_label = ttk.Label(self.frame, text="⏳ Bekliyor")
        status_label.grid(row=row, column=0, padx=5, pady=2)

        ttk.Label(self.frame, text=f"{label} - lat:").grid(row=row, column=1)
        lat_entry = ttk.Entry(self.frame, width=10, textvariable=lat_var, state="disabled")
        lat_entry.grid(row=row, column=2)
        ttk.Label(self.frame, text="lon:").grid(row=row, column=3)
        lon_entry = ttk.Entry(self.frame, width=10, textvariable=lon_var, state="disabled")
        lon_entry.grid(row=row, column=4)

        ttk.Label(self.frame, text="alt:").grid(row=row, column=5)
        alt_entry = ttk.Entry(self.frame, width=5, textvariable=alt_var, state="disabled")
        alt_entry.grid(row=row, column=6)

        ttk.Label(self.frame, text="süre:").grid(row=row, column=7)
        wait_entry = ttk.Entry(self.frame, width=5, textvariable=wait_var, state="disabled")
        wait_entry.grid(row=row, column=8)

        ttk.Label(self.frame, text="hız:").grid(row=row, column=9)
        speed_entry = ttk.Entry(self.frame, width=5, textvariable=speed_var, state="disabled")
        speed_entry.grid(row=row, column=10)

        send_btn = ttk.Button(
            self.frame,
            text="Gönder",
            command=lambda: self.send_point(idx, lat_var, lon_var, alt_var, wait_var, speed_var, status_label),
            state="disabled"
        )
        send_btn.grid(row=row, column=11)

        self.entries[label] = {
            "status": status_label,
            "sent": False,
            "lat_entry": lat_entry,
            "lon_entry": lon_entry,
            "alt_entry": alt_entry,
            "wait_entry": wait_entry,
            "speed_entry": speed_entry,
            "send_btn": send_btn
        }

    def activate_point_inputs(self, label):
        if label in self.entries:
            self.entries[label]["lat_entry"].config(state="normal")
            self.entries[label]["lon_entry"].config(state="normal")
            self.entries[label]["alt_entry"].config(state="normal")
            self.entries[label]["wait_entry"].config(state="normal")
            self.entries[label]["speed_entry"].config(state="normal")
            self.entries[label]["send_btn"].config(state="normal")
    def send_point(self, idx, lat_var, lon_var, alt_var, wait_var, speed_var, status_label):
        try:
            lat = int(float(lat_var.get()) * 100000)
            lon = int(float(lon_var.get()) * 100000)
            alt = int(float(alt_var.get()))
            wait = int(float(wait_var.get()))
            speed = int(float(speed_var.get()))
            msg = f"N{idx},{lat},{lon},{alt},{wait},{speed}"
            self.send_func(self.node_id, msg)
            status_label.config(text="📤 Gönderildi")
            self.entries[f"N{idx}"]["sent"] = True
        except Exception as e:
            messagebox.showerror("Hata", f"Gönderim hatası: {e}")
            status_label.config(text="⚠️ Hatalı")

    def handle_ack(self, ack_label):
        if ack_label in self.entries:
            self.entries[ack_label]["status"].config(text="✅ Alındı")
            current_num = int(ack_label[1:])
            next_label = f"N{current_num + 1}"
            self.current_index += 1
            self.build_next_point()
            self.activate_point_inputs(next_label)

class XBeeGUI:
    def __init__(self, master):
        self.master = master
        master.title("XBee Görev Arayüzü")
        self.device = None
        self.clock_label = ttk.Label(master, text="", foreground="gray", font=("Consolas", 12))
        self.clock_label.grid(row=0, column=3, padx=10, pady=5, sticky="e")
        self.remote_devices = {}
        self.device_vars = {}
        self.panels = {}
        self.device_data_frames = {}
        ttk.Label(master, text="Seri Port:").grid(row=0, column=0)
        self.port_combo = ttk.Combobox(master, width=25)
        self.port_combo.grid(row=0, column=1)
        self.update_ports()
        self.connect_btn = ttk.Button(master, text="Bağlan", command=self.connect_xbee)
        self.connect_btn.grid(row=0, column=2)

        self.status_label = ttk.Label(master, text="Durum: Bağlı değil", foreground="red")
        self.status_label.grid(row=1, column=0, columnspan=3)

        self.scan_btn = ttk.Button(master, text="Ağı Tara", command=self.discover_devices)
        self.scan_btn.grid(row=2, column=0)

        self.select_all_var = tk.BooleanVar()
        self.select_all_check = ttk.Checkbutton(
            master,
            text="Tümünü Seç",
            variable=self.select_all_var,
            command=self.toggle_all_devices
        )
        self.select_all_check.grid(row=2, column=1)

        self.arm_btn = ttk.Button(master, text="ARM Gönder", command=self.send_arm_message)
        self.arm_btn.grid(row=2, column=2)

        self.target_frame = ttk.LabelFrame(master, text="Hedef Cihazlar")
        self.target_frame.grid(row=3, column=0, columnspan=3, sticky="ew")

        self.panel_frame = ttk.LabelFrame(master, text="Görev Paneli")
        self.panel_frame.grid(row=4, column=0, columnspan=3, sticky="ew")

        self.message_frame = ttk.LabelFrame(master, text="Gelen Mesajlar")
        self.message_frame.grid(row=5, column=0, columnspan=3, sticky="ew")

        self.message_area = scrolledtext.ScrolledText(self.message_frame, height=10, width=60)
        self.message_area.pack(fill="both", expand=True)
    def update_ports(self):
        ports = [p.device for p in serial.tools.list_ports.comports()]
        self.port_combo['values'] = ports
        self.master.after(3000, self.update_ports)

    def update_clock(self):
        current_time = time.strftime("%H:%M:%S")
        self.clock_label.config(text=f"🕒 Sistem Saati: {current_time}")
        self.master.after(1000, self.update_clock)

    def send_arm_message(self):
        try:
            for node_id, dev in self.remote_devices.items():
                self.device.send_data(dev, "ARM".encode())
            messagebox.showinfo("ARM", "ARM komutu gönderildi.")
        except Exception as e:
            messagebox.showerror("ARM Hatası", str(e))

    def receive_message(self, msg):
        try:
            data = msg.data.decode().strip()
            sender = msg.remote_device.get_node_id()
            self.message_area.insert(tk.END, f"{sender}: {data}\n")
            self.message_area.see(tk.END)

            ack_label = data.split()[0]
            if sender in self.panels:
                self.panels[sender].handle_ack(ack_label)

            # Telemetri verisini çözümle
            if "|" in data and sender:
                parts = data.split("|")
                if len(parts) == 6:
                    zaman = f"{parts[0][:2]}:{parts[0][2:4]}:{parts[0][4:]}"
                    voltage = int(parts[1]) / 100.0
                    lat = int(parts[2]) / 100000.0
                    lon = int(parts[3]) / 100000.0
                    altitude = int(parts[4]) / 10.0
                    speed = int(parts[5]) / 10.0
                    if sender not in self.device_data_frames:
                        frame = ttk.LabelFrame(self.message_frame, text=f"{sender} Telemetri")
                        frame.pack(fill="x", padx=5, pady=5)

                        self.device_data_frames[sender] = {
                            "frame": frame,
                            "voltage": ttk.Label(frame, text="Batarya:"),
                            "konum": ttk.Label(frame, text="Konum:"),
                            "altitude": ttk.Label(frame, text="Yükseklik:"),
                            "speed": ttk.Label(frame, text="Hız:"),
                            "zaman": ttk.Label(frame, text="Veri Zamanı:")
                        }
                        for widget in self.device_data_frames[sender].values():
                            if widget != frame:
                                widget.pack(anchor="w")

                    self.device_data_frames[sender]["voltage"].config(text=f"🪫 Batarya: {voltage:.2f} V")
                    self.device_data_frames[sender]["konum"].config(text=f"📍 Konum: {lat:.5f}, {lon:.5f}")
                    self.device_data_frames[sender]["altitude"].config(text=f"🪂 Yükseklik: {altitude:.1f} m")
                    self.device_data_frames[sender]["speed"].config(text=f"💨 Hız: {speed:.1f} m/s")
                    self.device_data_frames[sender]["zaman"].config(text=f"🕑 Veri Zamanı: {zaman}")
                    self.update_clock()
        except Exception as e:
            print("Mesaj alma hatası:", e)

    def connect_xbee(self):
        port = self.port_combo.get()
        try:
            self.device = XBeeDevice(port, BAUD_RATE)
            self.device.open()
            self.device.add_data_received_callback(self.receive_message)
            self.status_label.config(text=f"Bağlı ({port})", foreground="green")
        except Exception as e:
            messagebox.showerror("Bağlantı Hatası", str(e))

    def discover_devices(self):
        try:
            network = self.device.get_network()
            network.set_discovery_timeout(DISCOVERY_TIMEOUT)
            network.clear()
            network.start_discovery_process()
            while network.is_discovery_running():
                time.sleep(0.5)

            self.remote_devices.clear()
            self.device_vars.clear()
            for widget in self.target_frame.winfo_children():
                widget.destroy()
            for dev in network.get_devices():
                node_id = dev.get_node_id()
                if node_id:
                    self.remote_devices[node_id] = dev
                    var = tk.BooleanVar()
                    chk = ttk.Checkbutton(self.target_frame, text=node_id, variable=var, command=self.update_panels)
                    chk.pack(anchor="w")
                    self.device_vars[node_id] = var
        except Exception as e:
            messagebox.showerror("Tarama Hatası", str(e))

    def toggle_all_devices(self):
        for var in self.device_vars.values():
            var.set(self.select_all_var.get())
        self.update_panels()

    def update_panels(self):
        for widget in self.panel_frame.winfo_children():
            widget.destroy()
        for node_id, var in self.device_vars.items():
            if var.get():
                panel = NoktaPanel(self.panel_frame, node_id, self.send_message)
                self.panels[node_id] = panel

    def send_message(self, node_id, message):
        if node_id in self.remote_devices:
            try:
                self.device.send_data(self.remote_devices[node_id], message.encode())
            except Exception as e:
                messagebox.showerror("Gönderim Hatası", str(e))

def main():
    root = tk.Tk()
    app = XBeeGUI(root)
    root.mainloop()

if __name__ == "__main__":
    main()
