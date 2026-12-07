# ERPilot Canlı Operasyon Arayüzü

Bu frontend örnek veya demo veri üretmez. Bütün ekranlar FastAPI içindeki
`GET /operations/overview` endpoint'inden beslenir; bu endpoint SQL
tablolarındaki e-posta, karar, aksiyon, alert, sipariş, stok ve audit
kayıtlarını birleştirir.

## Çalıştırma

Backend ayrı bir terminalde `127.0.0.1:8000` adresinde açık olmalıdır.

```powershell
npm install
npm run dev
```

Tarayıcıda `http://localhost:5173` adresini açın.

Backend farklı bir adreste çalışıyorsa `.env.example` dosyasını `.env`
adıyla kopyalayıp `VITE_API_BASE_URL` değerini değiştirin.

## Canlı veri kuralı

- Bağlantı kesilirse KPI veya örnek kayıt gösterilmez.
- Yeni `AgentAlerts` kaydı oluştuğunda ekranda bildirim görünür.
- Aksiyon kartları gerçek `before/after` audit değerlerini gösterir.
- Bilinen eski demo siparişleri API seviyesinde listeden çıkarılır.
- Rapor/JSON indirme işlevi yoktur.
