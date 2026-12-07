# Supplier Delay Sürümü — Adım Adım Çalıştırma

## 1. Backend ortamı

PowerShell'i `ERPilot-Agent` klasöründe aç:

```powershell
py -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Mevcut güncel `.env` dosyanı koru. Şu değerler bulunmalı:

```text
EMAIL_ADDRESS=admin@example.com
EMAIL_PASSWORD=<Google uygulama parolası>
MAIL_POLL_ENABLED=true
```

`ERPILOT_API_KEY` yalnız dış sistemlerin `/supplier-events` gibi korumalı
entegrasyon endpoint'lerini çağıracağı durumda gereklidir; Gmail + yerel
Onay Merkezi akışında zorunlu değildir.

Supplier Delay alternatif kararında e-posta gönderilmez. `EMAIL_ADDRESS` ve
`EMAIL_PASSWORD` yalnız gelen gecikme/fiyat maillerini okumak için kullanılır.

## 2. SQL ve Öztekno

```powershell
python -m backend.database.create_tables
python -m backend.database.seed
python -m backend.database.prepare_supplier_delay
```

Başarılı çıktı `SUPPLIER DELAY CANLI SQL AKIŞI HAZIR` olmalıdır. Komut sahte
PO veya stok üretmez; `PO-2026-99201` kaydını ve canlı ürün/tedarikçi bağını
doğrular.

## 3. Backend

```powershell
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Bu terminal açık kalır. Kontrol: <http://127.0.0.1:8000/docs>

## 4. Frontend

Yeni terminal:

```powershell
cd frontend
npm install
npm run dev
```

Tarayıcıda terminalin verdiği adresi aç. Supplier Delay kararında ayrıca
ERPilot anahtarı sorulmaz.

## 5. Test maili

Mail kişisel `ekmenzeynep4@gmail.com` hesabından gönderilebilir. Gönderen
uyuşmazlığı otomatik ret olmaz; insan onayında güvenlik uyarısı gösterilir.
Alıcı ERPilot'un dinlediği `EMAIL_ADDRESS` olmalıdır. Mailde gerçek PO
numarası, ERP'deki mevcut tarih ve daha ileri kesin yeni tarih bulunmalıdır.

## 6. Beklenen ekran

Mail işlendiğinde kayıt otomatik tamamlanmaz. Kartta:

- `Onay Bekliyor`,
- stok riski/açık miktarı,
- “Mevcut gecikmeli siparişi bekle”,
- “Alternatif tedarikçiden yeni sipariş oluştur”,
- aktif/onaylı ürün tedarikçileri ve “Önerilen” etiketi

görünür.

“Bekle” seçimi yeni PO üretmez. Alternatif seçiminde yeni PO oluşturulur,
eski PO iptal edilir ve yeni PO canlı SQL'de `Ordered` olur. Alternatif
tedarikçiye e-posta gönderilmez; sonuç `AuditEvents` tablosunda görünür.
