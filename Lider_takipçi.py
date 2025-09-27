from dronekit import connect, VehicleMode, LocationGlobalRelative
from digi.xbee.devices import XBeeDevice
import time,threading
import math
from dronekit import LocationGlobalRelative

# 🚀 Sabitler
PIXHAWK_PORT = "/dev/ttyACM0"
XBEE_PORT = "/dev/ttyUSB0"

# PIXHAWK'a bağlantı
vehicle = connect(PIXHAWK_PORT, baud=115200, wait_ready=True)
print("Pixhawk bağlantısı hazır")
# Xbee bağlantı
xbee = XBeeDevice(XBEE_PORT, 57600)
xbee.open()
print("XBee bağlantısı hazır.")

# 🌍 Global Değişkenler
my_id = str(xbee.get_64bit_addr())[-4:]
role = None
waypoint_list = []
leader_pos = None
last_sender = None
leader_id = None
leader_device = None
landed = False
follower_ready = False
msg_code=0

# 📩 Gelen Mesajları Dinleme
def xbee_callback(msg):
    global role, last_sender, leader_pos, landed, leader_device, leader_id, follower_ready
    data = msg.data.decode().strip()
    last_sender = msg.remote_device
    print(f"[📥] Alındı: {data}")

    # 🟢 READY mesajı → takipçi hazır
    if data.startswith("READY") and role == "leader":
        print("[📩] Takipçiden READY mesajı geldi.")
        follower_ready = True

    # 🔹 Rol Belirleme
    if role is None:
        if data.startswith("WP|L|"):
            role = "leader"            
            leader_id=my_id
            print(f"[🟢] Lider oldum → {my_id}")
            parts = data.split("|")
            try:
                wp_data = parts[2].split(",")
                wp = {
                    "lat": float(wp_data[0]),
                    "lon": float(wp_data[1]),
                    "alt": float(wp_data[2]),
                    "speed": float(wp_data[3]),
                    "delay": float(wp_data[4])
                }
                waypoint_list.append(wp)
                xbee.send_data(last_sender, "ACK")                
            except Exception as e:
                print(f"[❌] Görev verisi hatalı: {e}")
        elif data.startswith("MODE|GUIDED_FOLLOW"):
            role = "follower"  
            print(f"[📥] Takipçiyim → {my_id}") 

    elif data.startswith("WP|L|") and role == "leader":
        parts = data.split("|")
        try:
            wp_data = parts[2].split(",")
            wp = {
                "lat": float(wp_data[0]),
                "lon": float(wp_data[1]),
                "alt": float(wp_data[2]),
                "speed": float(wp_data[3]),
                "delay": float(wp_data[4])                 
            }
            waypoint_list.append(wp)
            xbee.send_data(last_sender, "ACK")            
        except Exception as e:
            print(f"[❌] Görev verisi hatalı: {e}")

    # 🔹 Görev Başlatma
    elif data.startswith("START"):
        print("[🚀] START komutu alındı → Görev başlıyor")
        time.sleep(10)
        if role == "leader":
            threading.Thread(target=broadcast_pos, daemon=True).start()
            if waypoint_list:
              arm_and_takeoff(vehicle, waypoint_list[0]["alt"],waypoint_list[0]["speed"])
            
            print("🎯 Lider hedef yüksekliğe ulaştı → Takipçi bekleniyor...")
            waited = 0           

            while not follower_ready and waited < 30:
                print(f"[⏳] Takipçi henüz hazır değil... ({waited+1})")
                time.sleep(1)
                waited += 1

            if follower_ready:
                print("[✅] Takipçi hazır → Görev başlıyor.")
            else:
                print("[⚠️] Takipçiden sinyal gelmedi → Yine de başlıyoruz.")

            arm_and_start_mission()

        elif role == "follower":
            print("[⏳] Lider kalkış sinyali bekleniyor (msg_code == 1)...")
            waited = 0
            while waited < 300:
                if leader_pos and leader_pos.get("msg_code", 0) == 1:
                    print("[✅] Lider kalktı → takip başlatılıyor")
                    arm_and_follow_leader()
                    break
                time.sleep(1)
                waited += 1
                print(f"[⏳] Bekleniyor... ({waited})")
            else:
                print("[❌] 30 saniye içinde kalkış sinyali alınamadı.")

    # 🔹 Lider Pozisyonu
    elif data.startswith("POS|") and role == "follower":
        sender_id = str(msg.remote_device.get_64bit_addr())[-4:]
        if leader_id is None:
            leader_id = sender_id
            print(f"[🛰️] Lider belirlendi: {leader_id}")
        if sender_id == leader_id:
            try:
                vals = data.split("|")[2].split(",")
                leader_pos = {
                    "lat": float(vals[0]),
                    "lon": float(vals[1]),
                    "alt": float(vals[2]),
                    "yaw": float(vals[3]),
                    "speed": float(vals[4]),
                    "msg_code": int(vals[5]) 
                }
                print(f"[🛰️] Lider pozisyonu güncellendi → {sender_id} → {leader_pos}")
            except Exception as e:
                print(f"[❌] POS mesajı işlenemedi: {e}")

xbee.add_data_received_callback(xbee_callback)

def arm_and_follow_leader():
    global landed
    global msg_code  
    prev_speed = None  # Daha önceki hız değerini tutar

    while not leader_pos:
        print("[⏳] Lider pozisyonu bekleniyor...")
        time.sleep(1)
      
    if leader_pos.get("msg_code", 0) == 1:
       print("Lider kalktı, takip başlatılıyor...") 
    target_alt = leader_pos["alt"]
    print(f"[🛫] Takipçi kalkıyor → hedef irtifa: {target_alt:.1f} m")

    vehicle.mode = VehicleMode("GUIDED")
    vehicle.armed = True

    if wait_for_arm(vehicle):
        print("[✅] ARM başarılı.")
    else:
        print("[❌] ARM süresi doldu.")
        return

    vehicle.groundspeed = leader_pos["speed"]
    time.sleep(2)

    vehicle.simple_takeoff(target_alt)
    time.sleep(1)

    vehicle.grıundspeed = leader_pos["speed"]

    while vehicle.location.global_relative_frame.alt < target_alt * 0.95:
        print(f"[📶] İrtifa yükseliyor → {vehicle.location.global_relative_frame.alt:.1f} m")
        time.sleep(1)

    print("[✅] Takipçi hedef irtifaya ulaştı → takip başlıyor")
    
    while not landed:
        if leader_pos:
            if leader_pos.get("msg_code", 0) == 2:
                print("[🛬] Lider inişe geçti → Takipçi de inişe geçiyor.")
                landed = True
                vehicle.mode = VehicleMode("LAND")
                break
            # Hız kontrolü: sadece değiştiğinde ayarlanır
            if leader_pos["speed"] != prev_speed:
                vehicle.groundspeed = leader_pos["speed"]
                time.sleep(0.5)
                print(f"[⚙️] Görev hızı güncellendi → {vehicle.airspeed:.1f} m/s")
                prev_speed = leader_pos["speed"]

            offset_distance = 10
            yaw_rad = math.radians(leader_pos["yaw"])
            offset_lat = leader_pos["lat"] - (offset_distance * math.cos(yaw_rad)) / 111319.5
            offset_lon = leader_pos["lon"] - (offset_distance * math.sin(yaw_rad)) / (111319.5 * math.cos(math.radians(leader_pos["lat"])))
            offset_alt = leader_pos["alt"]
            sanal_wp = LocationGlobalRelative(offset_lat, offset_lon, offset_alt)

            current_location = vehicle.location.global_relative_frame
            dlat = offset_lat - current_location.lat
            dlon = offset_lon - current_location.lon
            distance = math.sqrt(dlat*dlat + dlon*dlon) * 1.113195e5

            if distance > 1.0:
                vehicle.simple_goto(sanal_wp)
                print(f"[🛫] Lider takip ediliyor → Mesafe: {distance:.2f} m")
            else:
                print(f"[✅] Lider ile mesafe uygun → {distance:.2f} m")
                xbee.send_data(last_sender, "READY")

        time.sleep(0.5)
    
    landed=True
    vehicle.mode = VehicleMode("LAND")
    print(f"[🛬] İniş başladı..")

#ARM fonsiyonum
def wait_for_arm(vehicle, max_wait=10):
    start = time.time()
    while not vehicle.armed and time.time() - start < max_wait:
        print("[⏳] ARM bekleniyor...")
        time.sleep(1)
    return vehicle.armed

#Liderin hedef noktalarına gidiş fonksiyonum

def arm_and_takeoff(vehicle, target_altitude, target_speed):
    global msg_code
    print("🔧 Motorlar arm ediliyor...")
    while not vehicle.is_armable:
        print("🚦 Araç hazır değil, bekleniyor...")
        time.sleep(1)

    vehicle.mode = VehicleMode("GUIDED")
    while vehicle.mode.name != "GUIDED":
        print("🧭 GUIDED moduna geçiliyor...")
        time.sleep(1)

    # Hız parametrelerini ayarla
    print(f"⚙️ WPNAV_SPEED ayarlanıyor → {target_speed*100:.0f} cm/s")
    vehicle.parameters['WPNAV_SPEED'] = target_speed * 100  # cm/s cinsinden
    time.sleep(1)

    vehicle.groundspeed = target_speed
    
    print(f"⚙️ Hız ayarlandı → {target_speed} m/s")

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
            msg_code=1
            break
        time.sleep(1)

def arm_and_start_mission():
    
    if not waypoint_list:
        print("[!] Görev listesi boş.")
        return
        
    vehicle.groundspeed = waypoint_list[0]["speed"] 

    for idx, wp in enumerate(waypoint_list):
        # Hız parametrelerini ayarla
        print(f"⚙️ WPNAV_SPEED ayarlanıyor → {wp["speed"]*100:.0f} cm/s")
        vehicle.parameters['WPNAV_SPEED'] = wp["speed"] * 100  # cm/s cinsinden
        time.sleep(1)
        
        vehicle.groundspeed = wp["speed"]
        print(f"[⚙️] Görev hızı ayarlandı → {vehicle.airspeed:.1f} m/s")

        print(f"[⏳] WP{idx+1} için bekleme: {wp['delay']} sn")
        time.sleep(wp["delay"])

        target_location = LocationGlobalRelative(wp["lat"], wp["lon"], wp["alt"])
        print(f"[🛫] Lider WP{idx+1}'e gidiyor → {wp['lat']}, {wp['lon']}, {wp['alt']}")      

        vehicle.simple_goto(target_location)

        while True:
            current_location = vehicle.location.global_relative_frame
            dlat = wp["lat"] - current_location.lat
            dlon = wp["lon"] - current_location.lon
            distance = math.sqrt(dlat*dlat + dlon*dlon) * 1.113195e5

            print(f"[📍] WP{idx+1} kalan mesafe: {distance:.2f} m")
            if distance <= 1.5:
                print(f"[✅] {idx+1}. WP'ye ulaşıldı.")
                break
            time.sleep(1)        

    print("[🛬] Görev bitti İniş başladı..")
    vehicle.mode = VehicleMode("LAND")
    global msg_code
    msg_code = 2  # İniş sinyali takipçiye gönderiliyor
    global landed
    landed = True

from digi.xbee.models.address import XBee64BitAddress

def broadcast_pos():
    while not landed:
        pos = vehicle.location.global_relative_frame
        yaw = getattr(vehicle, "heading", 0.0)
        msg = f"POS|{my_id}|{pos.lat:.6f},{pos.lon:.6f},{pos.alt:.1f},{yaw:.1f},{vehicle.airspeed:.1f},{msg_code}"

        try:
            xbee.send_data_broadcast(msg)
            print(f"[📡] Pozisyon yayınlandı: {msg}")
        except Exception as e:
            print(f"[❌] Pozisyon yayınlanamadı: {e}")
        
        time.sleep(1.5)

# 🚁 Başlatıcı
print(f"[✅] Drone Agent Başladı → ID: {my_id}")
while True:
    time.sleep(1)
