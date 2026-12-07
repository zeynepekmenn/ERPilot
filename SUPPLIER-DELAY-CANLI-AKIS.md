# Supplier Delay — Canlı SQL Akışı

Bu sürüm Supplier Delay kararını örnek veriyle değil, SQL'deki gerçek
`PurchaseOrders`, `Products`, `Suppliers`, `ProductSuppliers`, `Inventory`,
`SalesOrders` ve `OrderItems` kayıtlarıyla yürütür.

## Bir defalık hazırlık

Önce mevcut `.env` dosyanı proje köküne koy. Ardından:

```powershell
python -m backend.database.prepare_supplier_delay --order-number "GERCEK_PO_NO"
```

Komut verilen gerçek PO'yu ve alternatif tedarikçi kayıtlarını kontrol eder.
PO yoksa sahte sipariş oluşturmaz. Alternatif tedarikçi e-postası bu akışta
zorunlu değildir.

Gecikme maili kişisel hesaptan gönderilebilir. Adres PO tedarikçi adresiyle
eşleşmiyorsa mail reddedilmez; uyarıyla insan onayına gider.

## İş akışı

1. Gmail gelen kutusundaki okunmamış tedarikçi maili SQL'e kaydedilir.
2. Gönderen adresi ve PO ilişkisi SQL'den doğrulanır.
3. Canlı stok, rezervasyon ve son 30 günlük satış talebi hesaplanır.
4. Bu aşamada mevcut PO'nun tarihi ve durumu değiştirilmez.
5. Onay Merkezi üç seçenek sunar: gecikmeyi kabul et, gecikmeyi reddet veya
   alternatif tedarikçi seç.
6. Kabulde önerilen tarih mevcut PO'ya işlenir; reddetmede PO değişmez.
7. Alternatif seçiminde eski PO `Cancelled`, yeni PO `Ordered` olur.
8. Alternatif tedarikçiye e-posta gönderilmez.
9. Bütün değişiklikler `AuditEvents` üzerinden arayüzde gösterilir.

## Çalıştırma

Backend:

```powershell
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Frontend (ayrı PowerShell):

```powershell
cd frontend
npm install
npm run dev -- --host 127.0.0.1
```

Arayüz: <http://127.0.0.1:5173/>
