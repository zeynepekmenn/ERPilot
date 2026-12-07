# ERPilot — Üç Senaryoyu Gerçek Veriyle Çalıştırma

Bu rehber senaryo verisi üretmez. Kullanılan tedarikçi, müşteri, ürün,
stok, satış ve PO kayıtları gerçek operasyon sisteminden veya yetkili
kullanıcıdan gelmelidir.

## 0. Bir defalık hazırlık

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -m backend.database.create_tables
python -m backend.database.seed
uvicorn backend.main:app --reload
```

İstek örneklerini VS Code REST Client ile açmak için:

```text
examples/real_operations.http
```

## 1. Gerçek ana veriyi kaydet

Önce gerçek:

1. tedarikçi,
2. müşteri,
3. depo,
4. ürün,
5. ürün-tedarikçi teklifi,
6. başlangıç stok sayımı

kaydedilir.

Demand Spike'ın otomatik PO açabilmesi için ürünün en az bir aktif
tedarikçiye bağlı, onaylı `ProductSuppliers` teklifi olmalıdır. Sistem ürün
satış fiyatını satın alma maliyeti gibi kullanmaz ve maliyet tahmin etmez.

Her istek `InboundEvents` ve `AuditEvents` tablolarında görünür. Stok girişi
ayrıca `StockMovements` kaydı oluşturur.

Gerçek ERP kataloğu veya açık PO listesi büyükse:

```http
POST /master-data/products/bulk
POST /purchase-orders/bulk
```

endpoint'leri tek transaction içinde 2.000 satıra kadar aktarım kabul eder.

## 2. Demand Spike — gerçek satış

Gerçek tamamlanmış satış:

```http
POST /sales-orders/completed
X-ERPilot-Key: <ERPILOT_API_KEY>
```

Tek transaction içinde:

1. `SalesOrders` kaydı oluşur.
2. `OrderItems` satırları oluşur.
3. Stok bakiyesi düşer.
4. Her ürün için `StockMovements` satırı yazılır.
5. Arka plan görevi her 10 dakikada bir son 48 saatin yalnızca `Completed`,
   `Delivered` ve `Shipped` satışlarını
   yeniden hesaplanır.
6. Satış eşiği ve düşük stok eşiği birlikte aşılırsa acil PO oluşturulur.
7. Limit içindeyse tedarikçi e-postası gönderilir; limit üstündeyse Onay
   Merkezi'nde onay/red beklenir ve onaydan sonra mail atılır.
8. `ERPActions`, `DecisionLogs`, `AgentExecutions`, `AgentAlerts`,
   `OutboundEmails` ve
   `AuditEvents` kayıtları oluşur.

`Approved` sipariş henüz gerçekleşmiş satış sayılmaz.

Beklenen agent PO kaynağı:

```text
ERPilot:DemandSpike:REAL:<ProductID>
```

## 3. Supplier Delay — gerçek PO ve doğrulanmış bildirim

Önce gerçek PO:

```http
POST /purchase-orders
X-ERPilot-Key: <ERPILOT_API_KEY>
```

Sonra PO'nun tedarikçi e-postasıyla eşleşen gönderen üzerinden:

```http
POST /supplier-events/delivery-delays
X-ERPilot-Key: <ERPILOT_API_KEY>
```

veya gerçek tedarikçi e-postasını mail listener ile işle.

Sistem:

1. PO ve göndereni doğrular; gönderen adresi uyuşmazsa otomatik iş reddi
   üretmez, uyarıyla insan incelemesine alır.
2. Eski tarihin ERP'deki mevcut tarihle aynı olduğunu kontrol eder.
3. İnsan kararı verilene kadar PO durumunu ve teslimat tarihini değiştirmez.
4. Güncel stok ve son 30 günlük gerçek satıştan günlük tüketimi hesaplar.
5. Stok açığı olsa da olmasa da `PendingApproval` kaydı açar.
6. Aktif, onaylı ve ürünü sağlayan alternatifleri hız/maliyete göre sıralar.
7. Kullanıcıya “gecikmeyi kabul et”, “bildirimi reddet” ve “alternatiften
   sipariş oluştur” seçeneklerini gösterir.
8. Kabulde yeni tarihi mevcut PO'ya işler; redde PO'yu değiştirmez.
9. Kullanıcı alternatif seçerse seçimi canlı SQL verisiyle tekrar doğrular,
   tam miktarlı yeni PO oluşturur ve eski PO'yu `Cancelled` yapar.
10. Alternatif tedarikçi e-postası aranmaz ve e-posta gönderilmez; PO ve karar
    etkileri `AuditEvents` ile frontend'e yazılır.

Uygun alternatif yoksa “bekle” seçeneği kullanılabilir; alternatif sipariş
düğmesi kapalı kalır ve eksiklik açıkça gösterilir.

## 4. Price Anomaly — gerçek fiyat teklifi

Gerçek PO için tedarikçinin doğrulanmış fiyat teklifi:

```http
POST /supplier-events/price-proposals
X-ERPilot-Key: <ERPILOT_API_KEY>
```

Sistem:

1. Göndereni PO tedarikçisiyle eşleştirir.
2. Bildirilen eski maliyeti PO'nun SQL maliyetiyle karşılaştırır.
3. Teklifi ayrı `PriceProposals` satırı olarak saklar.
4. Artış yapılandırılan eşiği aşıyorsa PO'yu `OnHold` yapar.
5. Gerçek PO birim maliyetini otomatik değiştirmez.
6. AI insight, mail metni, ürün grubu ve artış oranından olası nedeni en fazla
   iki cümleyle açıklar.
7. `ApprovalRequests` kaydı ve `PendingApproval` frontend uyarısı oluşturur.
8. Kullanıcı yeni fiyatı kabul ederse fiyat ve toplam SQL'e işlenir.
9. Kullanıcı reddederse mevcut fiyat korunur.

Bu senaryoda alternatif tedarikçi, yeni PO veya e-posta seçeneği yoktur.

## 5. Frontend doğrulaması

```powershell
cd frontend
npm ci
npm run dev
```

Tarayıcıda:

- `Ana Sayfa`: sistem, bekleyen onay, kritik stok ve son aksiyon özeti,
- `Onay Merkezi`: Demand Spike, Price Anomaly ve Supplier Delay kararları,
- `Ajan Aksiyonları`: mail/karar/PO/SQL audit zinciri,
- `Gelen Mailler`: gerçek gövde, durum ve eski reddi yeniden işleme,
- `Depo & Stok`: depo bazında eldeki, rezerve, kullanılabilir ve kritik bakiye

görünür.

Yeni aksiyon sonrası sayfayı yenilemek gerekmez; ekran en geç sekiz saniye
içinde toast bildirimi gösterir.

## 6. Tekrar güvenliği

Aynı `idempotency_key` ile gelen API olayı ikinci kez işlenmez. Aynı iş
olayına ait agent aksiyonu da `ERPActions.ActionKey` ile tekrar engellenir.

Kontrol:

```http
GET /audit/inbound-events
GET /erp-actions
GET /alerts
```

## 7. SQL kanıtı

SSMS:

```text
sql/verification_queries.sql
```

Bu dosya veri değiştirmez; yalnızca son hareketleri okur.
