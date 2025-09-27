# suru-drone-dronekit-projesi

Tek ve çoklu (lider–takipçi) İHA senaryoları için **DroneKit-Python** tabanlı örnekler ve **XBee** ile telemetri/mesajlaşma altyapısı. Basit bir **navigasyon arayüzü (GUI)** ve seri haberleşme bileşenleri içerir.

## Özellikler
- **Tek İHA Navigasyon** (`Tek_drone_navigasyon.py`): Kalkış, belirli irtifada yönelim ve nokta tabanlı gezinme (waypoint) akışları.
- **GUI ile Kontrol** (`Tek_drone-navigasyon_arayüz.py`): Basit arayüz üzerinden hedef/komut gönderimi ve durum görüntüleme.
- **Lider–Takipçi** (`Lider_takipçi.py`): Bir İHA’nın (takipçi) liderin konumuna göre formasyon/izleme mantığı.
- **XBee Haberleşme** (`Xbee_iletisim.py`): `digi-xbee` kütüphanesi ile seri port üzerinden mesajlaşma; DroneKit telemetrisini paylaşma.

## Gereksinimler
- Python 3.9+  
- **DroneKit** & **pymavlink**  
- **digi-xbee** (XBee 3 / DigiMesh için)  
- (Opsiyonel) **PySerial**, **tkinter** (GUI için, çoğu Python dağıtımında dahildir)

```bash
# Kurulum
python -m venv .venv
.venv\Scripts\activate    # Windows
# source .venv/bin/activate # Linux/macOS

pip install --upgrade pip
pip install dronekit pymavlink pyserial digi-xbee
```

## Kullanım

### Tek İHA Navigasyon
```bash
python Tek_drone_navigasyon.py --connect udp:127.0.0.1:14550
```

### GUI ile Navigasyon
```bash
python Tek_drone-navigasyon_arayüz.py --connect udp:127.0.0.1:14550
```

### Lider–Takipçi Uçuş
```bash
python Lider_takipçi.py --leader --connect udp:127.0.0.1:14550
python Lider_takipçi.py --follower --connect udp:127.0.0.1:14560
```

### XBee Haberleşme
```bash
python Xbee_iletisim.py --port COM6 --baud 57600
```

## Proje Yapısı
```
.
├─ Lider_takipçi.py
├─ Tek_drone-navigasyon_arayüz.py
├─ Tek_drone_navigasyon.py
└─ Xbee_iletisim.py
```

## Güvenlik
Gerçek uçuşta betikleri çalıştırmadan önce:
- Pervaneleri sökün, “kuru test” yapın.
- Fail-safe ve RTL ayarlarını doğrulayın.
- Uygun açık alanda, spotter ile deneme yapın.

## Lisans
MIT (isteğe göre güncelleyebilirsiniz).
