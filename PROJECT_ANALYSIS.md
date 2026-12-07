# ERPilot Teknik Sonuç

## Önceki risk

Eski akışta son 48 saatteki `55` satış seed tarafından yazılıyor ve
senaryolar örnek PO kayıtlarına dayanıyordu. SQL satırları gerçek olsa da
kaynak ticari olay gerçek değildi.

## Güncel mimari

- `seed.py` operasyon veya senaryo kaydı üretmez.
- Satış yalnızca yetkili API'den gelir; satış ve stok düşümü tek transaction
  içindedir.
- Demand Spike yalnızca gerçekleşmiş satış durumlarını kullanır.
- Otomatik PO için gerçek, onaylı `ProductSuppliers` maliyeti zorunludur.
- Tedarikçi gecikmesi gerçek PO ve doğrulanmış gönderen üzerinden işlenir.
- Fiyat değişikliği ayrı teklif kaydıdır; PO maliyeti otomatik değiştirilmez.
- Bütün kaynak olaylar, stok hareketleri, kararlar, aksiyonlar, onaylar ve
  önce/sonra değerleri SQL'de saklanır.
- Her agent çalışması kalıcı `AgentAlerts` satırı oluşturur; frontend bu
  tabloyu otomatik yeniler.

## Ürün ve PO ölçeği

Ürün veya satın alma siparişinde 10/6 gibi bir uygulama sınırı yoktur.
API'ler ve frontend SQL'deki bütün kayıtlarla dinamik çalışır. Üretim
modunda sayı artırmak için yapay PO üretilmez; gerçek ERP katalog ve PO
akışı aynı idempotent endpoint'lere bağlanır.

## Güvenlik

- Yazma endpoint'leri `X-ERPilot-Key` ister.
- Tedarikçi bildirimi, PO'daki e-posta adresiyle eşleşmelidir.
- Stale teslim tarihi ve uyuşmayan eski maliyet reddedilir.
- Finansal limit üstü PO `PendingApproval` olur.
- Fiyat anomalisi PO'yu `OnHold` yapar ve onay kaydı açar.
- Aynı olay ve aksiyon ikinci kez mutasyon yapmaz.

## Doğrulama komutları

```powershell
python -m unittest discover -s tests -v
python -m compileall -q backend tests
cd frontend
npm run lint
npm run build
```
