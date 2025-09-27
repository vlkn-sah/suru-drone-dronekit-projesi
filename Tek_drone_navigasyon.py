from dronekit import connect, VehicleMode, LocationGlobalRelative
from digi.xbee.devices import XBeeDevice
import time
import math
import threading

# Bağlantı bilgileri
DRONE_PORT = "/dev/ttyACM0"
DRONE_BAUD = 115200
XBEE_PORT = "/dev/ttyUSB0"
XBEE_BAUD = 57600

# Görev durumu
points = []  # (lat, lon, alt, wait, speed)
armed_ready = False
running = True

# XBee cihazı tanımı
device = XBeeDevice(XBEE_PORT, XBEE_BAUD)

def send_to_gui(message):
    if device.is_open():
        for remote in device.get_network().get_devices():
            device.send_data(remote, message.encode())

def get_distance_meters(loc1, loc2):
    dlat = loc2.lat - loc1.lat
    dlong = loc2.lon - loc1.lon
    return math.sqrt((dlat * 1.113195e5) ** 2 + (dlong * 1.113195e5) ** 2)

def arm_and_takeoff(vehicle, target_altitude):
    print("🔧 Motorlar arm ediliyor...")
    while not vehicle.is_armable:
        print("🚦 Araç hazır değil, bekleniyor...")
        time.sleep(1)
    vehicle.mode = VehicleMode("GUIDED")
    while vehicle.mode.name != "GUIDED":
        print("🧭 GUIDED moduna geçiliyor...")
        time.sleep(1)
    vehicle.armed = True
    while not vehicle.armed:
        print("🛡️ Motorlar armlanıyor...")
        time.sleep(1)
    print(f"🛫 Kalkış yapılıyor: {target_altitude} metre")
    vehicle.simple_takeoff(target_altitude)
    while True:
        alt = vehicle.location.global_relative_frame.alt
        print(f"🔼 Yükseklik: {alt:.1f} m")
        if alt >= target_altitude * 0.95:
            print("🎯 Hedef yüksekliğe ulaşıldı.")
            break
        time.sleep(1)

def smooth_altitude_transition(vehicle, target_alt):
    current_alt = vehicle.location.global_relative_frame.alt
    step = 0.5
    if target_alt > current_alt:
        while current_alt < target_alt - step:
            current_alt += step
            vehicle.simple_goto(LocationGlobalRelative(
                vehicle.location.global_frame.lat,
                vehicle.location.global_frame.lon,
                current_alt))
            time.sleep(1)
    else:
        while current_alt > target_alt + step:
            current_alt -= step
            vehicle.simple_goto(LocationGlobalRelative(
                vehicle.location.global_frame.lat,
                vehicle.location.global_frame.lon,
                current_alt))
            time.sleep(1)
    print(f"🎯 İrtifa geçişi tamamlandı: {target_alt} m")

def goto_location(vehicle, target, tolerance=1.5):
    print(f"📍 {target.lat}, {target.lon} konumuna yöneliniyor...")
    vehicle.simple_goto(target)
    while True:
        current = vehicle.location.global_frame
        distance = get_distance_meters(current, target)
        print(f"📏 Hedefe uzaklık: {distance:.1f} m")
        if distance <= tolerance:
            print("✅ Hedefe ulaşıldı.")
            break
        time.sleep(2)

def land_drone(vehicle):
    print("🛬 İniş başlatılıyor...")
    vehicle.mode = VehicleMode("LAND")
    while vehicle.mode.name != "LAND":
        print("🔄 LAND moduna geçiliyor...")
        time.sleep(1)
    while vehicle.armed:
        alt = vehicle.location.global_relative_frame.alt
        print(f"⬇️ Yükseklik: {alt:.1f} m, iniş sürüyor...")
        time.sleep(1)
    print("✅ Araç başarıyla iniş yaptı.")

def handle_incoming(msg):
    global points, armed_ready
    try:
        data = msg.data.decode().strip()
        print("📨 Gelen:", data)
        if data.startswith("N"):
            parts = data.split(",")
            if len(parts) == 6:
                idx = parts[0]
                lat = int(parts[1]) / 100000.0
                lon = int(parts[2]) / 100000.0
                alt = int(parts[3])
                wait = int(parts[4])
                speed = int(parts[5])
                points.append((lat, lon, alt, wait, speed))
                send_to_gui(f"{idx} alındı")
                print(f"🎯 Nokta işlendi → {idx}: lat={lat:.5f}, lon={lon:.5f}, alt={alt} m, bekle={wait} sn, hız={speed:.1f} m/s")
                if len(points) == 3:
                    send_to_gui("ARM EDILEBILIR")
        elif data == "ARM":
            armed_ready = True
    except Exception as e:
        print("⚠️ Veri çözümleme hatası:", e)

def telemetry_loop(vehicle):
    while running:
        try:
            now = time.strftime("%H%M%S")
            volt = int(vehicle.battery.voltage * 100)
            lat = int(vehicle.location.global_frame.lat * 100000)
            lon = int(vehicle.location.global_frame.lon * 100000)
            alt = int(vehicle.location.global_frame.alt * 10)
            groundspeed = int(vehicle.groundspeed * 10)
            packet = f"{now}|{volt}|{lat}|{lon}|{alt}|{groundspeed}"
            send_to_gui(packet)
        except Exception as e:
            print("Telemetri gönderim hatası:", e)
        time.sleep(1)

def mission_loop(vehicle):
    global running
    send_to_gui("GOREV BEKLENIYOR")
    print("Görev başlatılacak, nokta verileri bekleniyor...")
    device.add_data_received_callback(handle_incoming)

    while not armed_ready:
        time.sleep(0.5)

    print("✅ ARM komutu alındı, görev başlıyor...")
    takeoff_alt = points[0][2]
    arm_and_takeoff(vehicle, takeoff_alt)

    for idx, (lat, lon, alt, wait_sec, speed) in enumerate(points):
        vehicle.airspeed = speed
        print(f"🚀 Hedef hız ayarlandı: {speed:.1f} m/s")
        smooth_altitude_transition(vehicle, alt)
        target = LocationGlobalRelative(lat, lon, alt)
        goto_location(vehicle, target)
        print(f"⏱️ Bekleme süresi: {wait_sec} sn")
        time.sleep(wait_sec)

    land_drone(vehicle)
    running = False

def main():
    global device
    vehicle = connect(DRONE_PORT, baud=DRONE_BAUD, wait_ready=True)
    device.open()
    if not device.is_open():
        print("❌ XBee açma başarısız.")
        return
    threading.Thread(target=mission_loop, args=(vehicle,), daemon=True).start()
    threading.Thread(target=telemetry_loop, args=(vehicle,), daemon=True).start()
    while running:
        time.sleep(1)

if __name__ == "__main__":
    main()
