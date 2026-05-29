# Polymarket Trade Exporter

Polymarket cüzdan trade geçmişini filtreleyerek JSON log olarak indiren araç.

## Gereksinimler

- Python 3.10+ (ek paket kurulumu gerekmez)

## Başlatma

```bash
python server.py
```

Tarayıcı: **http://127.0.0.1:8080**

Windows: `start.bat` dosyasına çift tıklayın.

## Terminalden indirme

```bash
python fetch_trades.py 0xCÜZDAN_ADRESİ --hours=5.5 -o trades.json
```

## Özellikler

- Zaman filtreleri: 5dk, 15dk, 30dk, 1s, 3s, 6s, 12s, 24s veya özel saat aralığı
- Market slug filtresi
- BUY / SELL filtresi
- Slug bazında gruplama, hacim ve PnL
- Slug başına veya toplu JSON indirme
- Mobil uyumlu arayüz

## Proje yapısı

```
trading-analyze/
├── server.py          # Web sunucusu
├── fetch_trades.py    # CLI indirici
├── lib/polymarket.py  # API & PnL mantığı
├── static/            # Arayüz
└── start.bat          # Windows başlatıcı
```
