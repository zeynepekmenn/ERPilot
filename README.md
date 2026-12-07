# ERPilot Agent

> **v4.12:** Tek kullanıcılı, backend doğrulamalı giriş ekranı eklendi.
> Kullanıcı adı `admin@example.com`; parola kaynak koda yazılmaz.
> Kurulum ve Azure güncellemesi için `GIRIS-VE-AZURE-GUNCELLEME.md` dosyasını
> izleyin.

ERPilot; gerçek satış, stok, satın alma siparişi ve doğrulanmış tedarikçi
bildirimlerini SQL Server üzerinde işler. Kaynak olay, stok hareketi, kural
kararı, ERP aksiyonu, onay talebi ve frontend uyarısı ayrı SQL kayıtları
olarak izlenebilir.

## Üç gerçek aksiyon

| Senaryo | Gerçek kaynak | SQL aksiyonu | Frontend |
| --- | --- | --- | --- |
| Demand Spike | POS/ERP API'sinden gelen `Completed` satış | Stok düşer; eşik aşılırsa acil PO taslağı açılır, insanın seçtiği aktif/onaylı tedarikçi PO'ya işlenir | Teslim süresi/maliyet karşılaştırması, yıldızlı AI önerisi ve zorunlu insan onayı |
| Supplier Delay | Mevcut gerçek PO + gecikme e-postası | İnsan kararına kadar PO değişmez; kabulde tarih/durum güncellenir, reddetmede değişmez, alternatifte kaynak PO iptal edilip yeni `Ordered` PO açılır | Üç seçenekli zorunlu insan onayı; alternatif e-postası gerekmez |
| Price Anomaly | Mevcut gerçek PO + kişisel hesaptan gönderilebilen fiyat artışı e-postası | Teklif `PriceProposals` tablosuna yazılır; kabulde mevcut PO fiyatı güncellenir, redde eski fiyat korunur | Canlı stok, iki cümlelik neden analizi ve yalnız kabul/red seçenekleri |

`seed.py` satış, PO, stok veya senaryo üretmez. Eski
`SO-DEMAND-SPIKE-001` benzeri demo işlemleri varsayılan olarak kural
hesaplarına alınmaz.

## Veri izleme omurgası

- `InboundEvents`: API'ye gelen her gerçek olay ve işlenme sonucu
- `SupplierMessages`: kabul edilen, reddedilen ve hatalı tedarikçi e-postaları
- `SalesOrders` / `OrderItems`: gerçek satış ve kalemleri
- `Inventory` / `StockMovements`: güncel bakiye ve değiştirilemez hareket izi
- `PriceProposals`: onaylı PO maliyetinden ayrı tedarikçi fiyat teklifi
- `RuleRuns`: her tam kural motoru çalışması
- `DecisionLogs` / `AgentExecutions`: karar ve araç çalıştırma sonucu
- `ERPActions`: benzersiz aksiyon anahtarlı ERP mutasyon defteri
- `ApprovalRequests`: finansal/tedarik onay iş listesi
- `OutboundEmails`: Demand Spike gibi e-posta kullanan akışların gönderim izi
- `AgentAlerts`: frontend'de gösterilen kalıcı uyarılar
- `AuditEvents`: actor, kaynak, referans ve önce/sonra değerleri

## Kurulum

Windows PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python .\scripts\setup_login.py
```

`.env` içinde SQL Server bağlantısını ve uzun, rastgele bir
`ERPILOT_API_KEY` değerini tanımla. Gerçek parola/API anahtarlarını ZIP'e
veya Git'e ekleme.

Eksik tabloları mevcut verilere dokunmadan oluştur:

```powershell
python -m backend.database.create_tables
python -m backend.database.seed
```

`seed` yalnızca tablo durumunu ve mevcut gerçek kayıt sayılarını raporlar.

## Çalıştırma

Backend:

```powershell
uvicorn backend.main:app --reload
```

Frontend:

```powershell
cd frontend
npm ci
npm run dev
```

Supplier Delay kararları yalnız yerel operasyon arayüzünden doğrudan
uygulanır; kullanıcıdan ayrı bir ERPilot anahtarı istenmez. Entegrasyonların
kullandığı genel yazma endpoint'leri için `ERPILOT_API_KEY` koruması devam eder.

Frontend:

- yalnız `Ana Sayfa`, `Onay Merkezi`, `Gelen Mailler`, `Ajan Aksiyonları` ve
  `Depo & Stok` menülerini gösterir,
- ana sayfada sistem durumunu, bekleyen onayı, kritik stoku ve son aksiyonları
  özetler,
- stok bakiyelerini ve canlı SQL audit etkilerini gösterir,
- operasyon özetini yedi saniyede bir yeniler,
- yeni agent aksiyonunda sağ üstte anlık bildirim gösterir,
- alert geçmişini `AgentAlerts` tablosundan kalıcı olarak listeler,
- Supplier Delay sürecini mail, stok, onay ve PO zaman çizgisinde gösterir,
- Demand Spike onayında ürünü sağlayan tüm aktif/onaylı tedarikçileri teslim
  süresi, teslim tarihi, MOQ, birim maliyet ve toplam tutarla karşılaştırır,
- sonuçlanan onayları Onay Merkezi karar geçmişinde tutar.

## Gerçek veri girişleri

Yazma endpoint'leri `X-ERPilot-Key` başlığı ister.

| İşlem | Endpoint |
| --- | --- |
| Tedarikçi/müşteri/depo/ürün/teklif | `POST /master-data/...` |
| Toplu gerçek ürün aktarımı | `POST /master-data/products/bulk` |
| Fiziksel stok veya WMS farkı | `POST /inventory/adjustments` |
| Tamamlanmış satış | `POST /sales-orders/completed` |
| Gerçek satın alma siparişi | `POST /purchase-orders` |
| Toplu gerçek PO aktarımı | `POST /purchase-orders/bulk` |
| Doğrulanmış teslimat gecikmesi | `POST /supplier-events/delivery-delays` |
| Supplier delay insan kararı | `POST /supplier-delay-approvals/{id}/resolve` |
| Demand Spike tedarikçi seçimi/onayı | `POST /demand-spike-approvals/{id}/resolve` |
| Doğrulanmış fiyat teklifi | `POST /supplier-events/price-proposals` |
| Manuel tam kural taraması | `POST /run-rules` |

Her yazma isteğinde benzersiz `idempotency_key`, gerçek `actor` ve kaynak
sistem adı (`POS`, `ERP`, `WMS`, `SupplierPortal` gibi) gönderilmelidir.
Tekrarlanan olay ikinci satış veya PO üretmez.

## Demand Spike tedarikçi seçimi

Talep patlaması algılandığında ERPilot otomatik olarak siparişi
`Ordered` yapmaz. Ürünle `ProductSuppliers` tablosunda onaylı bağlantısı
bulunan ve `Suppliers.IsActive=1` olan bütün tedarikçiler Onay Merkezi'nde
gösterilir.

1. Her seçenek için teslim süresi/tarihi, MOQ, miktar, acil birim maliyet ve
   toplam tutar hesaplanır.
2. En kısa teslim süreli seçenek yıldızlı **AI Önerisi** olarak işaretlenir;
   eşit sürede toplam maliyet karşılaştırılır.
3. İnsan önerilen veya başka bir aktif tedarikçiyi seçebilir.
4. Onay anında bağlantı tekrar doğrulanır; seçilen tedarikçi, miktar, fiyat,
   toplam ve teslim tarihi aynı PO kaydına yazılarak durum `Ordered` yapılır.
5. Sipariş e-postası yalnız seçilen tedarikçiye gönderilir ve
   `OutboundEmails` ile `AuditEvents` tablolarında izlenir.
6. Redde PO `Rejected` olur ve e-posta gönderilmez.

Tam istek örnekleri:

```text
examples/real_operations.http
```

Ürün ve PO sayısını artırmak için yapay seed kullanılmaz. Gerçek katalog ve
satın alma kayıtları tekli veya 2.000 satıra kadar transaction'lı bulk
endpoint'lere ERP entegrasyonu tarafından gönderilebilir. Batch içindeki bir
satır geçersizse bütün batch geri alınır; API ve frontend kayıt sayısına göre
dinamik çalışır.

## E-posta ile tedarikçi gecikmesi

Mail göndereni PO kaydındaki `Supplier.email` ile eşleşmiyorsa kayıt otomatik
reddedilmez; uyarıyla insan onayına gider. Mailde:
Mailde:

- gerçek PO numarası,
- ERP'deki mevcut teslim tarihi,
- bu tarihten daha ileri kesin yeni tarih

bulunmalıdır.

Ardından:

```powershell
python -m backend.mail_listener.mail_listener
```

Doğrulanmış supplier delay sonrası sistem:

1. gecikme mailini kaydeder ve PO/tarih doğrulamasını yapar,
2. insan kararı verilene kadar mevcut PO'nun tarihini ve durumunu değiştirmez,
3. stok açığı olmasa bile `ApprovalRequests.Status=Pending` oluşturur,
4. yalnız aktif, onaylı ve ürüne bağlı tüm alternatifleri listeler,
5. “gecikmeyi kabul et” seçilirse mevcut PO `Delayed` olur ve önerilen tarih işlenir,
6. “reddet” seçilirse mevcut PO değişmez, yeni PO ve e-posta oluşmaz,
7. alternatif seçilirse aktif/onaylı ürün bağlantısı canlı SQL'de tekrar
   doğrulanır ve tam sipariş miktarıyla yeni PO oluşturulur,
8. çift siparişi önlemek için eski PO `Cancelled` yapılır,
9. alternatif tedarikçi e-postası aranmaz ve e-posta gönderilmez,
10. bütün karar ve SQL etkileri frontend ile `AuditEvents` içinde gösterilir.

Eski tarih ERP'deki tarihle uyuşmazsa stale bildirim reddedilir ve PO
değiştirilmez.

## E-posta ile Price Anomaly

Fiyat artışı maili `ekmenzeynep4@gmail.com` kişisel hesabından gönderilebilir.
Mail PO numarasını, eski birim fiyatı, yeni birim fiyatı ve mümkünse artış
gerekçesini içermelidir. Gönderen uyuşmazlığı güvenlik uyarısı olarak saklanır
ve karar insan onayına açılır.

Onay Merkezi'nde yalnız:

1. `Yeni fiyatı kabul et`: mevcut PO birim fiyatını ve toplam tutarı günceller,
2. `Fiyat artışını reddet`: mevcut fiyatı korur

seçenekleri vardır. Price Anomaly yeni PO ve e-posta oluşturmaz.

## SQL doğrulama

SSMS üzerinde aşağıdaki salt-okunur sorgu dosyasını çalıştır:

```text
sql/verification_queries.sql
```

Dosya; satış, stok hareketi, Demand Spike PO'su, gecikme mitigasyonu, fiyat
teklifi/onayı, alert, audit ve rule-run kayıtlarını ayrı ayrı gösterir.

API üzerinden:

- `GET /alerts`
- `GET /purchase-orders`
- `GET /inventory`
- `GET /inventory/movements`
- `GET /supplier-events`
- `GET /erp-actions`
- `GET /audit/events`
- `GET /audit/inbound-events`
- `GET /audit/rule-runs`

## Eski demo kayıtları

Önce yalnızca raporla:

```powershell
python -m backend.database.quarantine_legacy_demo_data
```

Kontrol ettikten sonra bilinen eski demo işlemlerini silmeden
`ExcludedDemo` durumuna almak istersen:

```powershell
python -m backend.database.quarantine_legacy_demo_data --apply
```

Bu işlem audit kaydı oluşturur ve geçmişi korur.

## Test

```powershell
python -m unittest discover -s tests -v
cd frontend
npm run lint
npm run build
```

Ayrıntılı gerçek veri sırası için `SCENARIO_GUIDE.md` dosyasını kullan.
