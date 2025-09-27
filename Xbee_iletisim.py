import threading
import time
from collections import deque
from digi.xbee.devices import XBeeDevice

PORT = "COM3"  # Kendi XBee portunu buraya yaz
BAUD_RATE = 57600
SEND_INTERVAL = 10 # Daha hızlı iletişim için 0.1 saniye
QUEUE_RETENTION = 10  # saniye, kuyrukta tutulma süresi

# Gönderilecek mesaj (kısa, virgül ile ayrılmış string)
def get_message():
    # name,velocity,position(x,y,z),orientation(x,y,z),timestamp
    return f"selam,0.5,0,0,0,000,0,0,{int(time.time())}"

REMOTE_NODE_ID = "REMOTE"  # Eğer broadcast istiyorsan None yapabilirsin

remote_device_cache = None  # Cihazı bir kez bulup cache'de tutmak için
signal_queue = deque()  # (timestamp, direction, data) tuple'ları tutar
queue_lock = threading.Lock()

def data_receive_callback(xbee_message):
    try:
        data = xbee_message.data.decode('utf-8')
        fields = data.split(',')
        print(f"📩 Gelen mesaj: {fields}")
    except Exception as e:
        print(f"📩 Gelen mesaj (ham): {xbee_message.data} (Hata: {e})")
        fields = xbee_message.data
    with queue_lock:
        signal_queue.append((time.time(), 'IN', fields))


def send_data_periodically(device):
    global remote_device_cache
    if REMOTE_NODE_ID:
        try:
            remote_device_cache = device.get_network().discover_device(REMOTE_NODE_ID)
            if remote_device_cache:
                print(f"🎯 Uzak cihaz bulundu: {remote_device_cache.get_64bit_addr()}")
            else:
                print("⚠️ Uzak cihaz bulunamadı, broadcast ile gönderilecek.")
        except Exception as e:
            print(f"Cihaz bulma hatası: {e}")
    while device.is_open():
        try:
            msg = get_message()
            if remote_device_cache:
                device.send_data(remote_device_cache, msg)
                print("✅ Mesaj gönderildi.")
            else:
                device.send_data_broadcast(msg)
                print("📡 Broadcast ile mesaj gönderildi.")
            with queue_lock:
                signal_queue.append((time.time(), 'OUT', msg))
        except Exception as e:
            print(f"Gönderim hatası: {e}")
        time.sleep(SEND_INTERVAL)


def queue_cleaner():
    while True:
        now = time.time()
        with queue_lock:
            while signal_queue and now - signal_queue[0][0] > QUEUE_RETENTION:
                signal_queue.popleft()
        time.sleep(1)

def main():
    device = XBeeDevice(PORT, BAUD_RATE)
    try:
        device.open()
        print("📡 Dinleniyor ve gönderiyor...")
        device.add_data_received_callback(data_receive_callback)


  

        cleaner_thread = threading.Thread(target=queue_cleaner, daemon=True)
        cleaner_thread.start()

        input("Çıkmak için Enter'a basın...\n")
    finally:
        if device.is_open():
            device.close()
            print("🔌 Bağlantı kapatıldı.")

if __name__ == "__main__":
    main()
