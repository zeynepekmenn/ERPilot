# ERPilot v4.6 Test Raporu

Test tarihi: 13 Ağustos 2026

## Sonuç

| Kontrol | Sonuç |
| --- | --- |
| Backend birim + entegrasyon testleri | 24/24 başarılı |
| Demand Spike canlı SQL ve satın alma davranışı | Başarılı |
| Kişisel hesaptan Price Anomaly maili → insan onayı | Başarılı |
| Price Anomaly yalnız kabul/red kararları | Başarılı |
| Price kabul → mevcut PO fiyat/toplam SQL güncellemesi | Başarılı |
| Price red → eski fiyatı koruma | Başarılı |
| Price akışında yeni PO/e-posta oluşmaması | Başarılı |
| Price AI Insight en fazla iki cümlelik neden analizi | Başarılı |
| Supplier Delay onay öncesi kaynak PO'yu değiştirmeme | Başarılı |
| Supplier Delay kabul/red seçenekleri | Başarılı |
| E-postası olmayan aktif/onaylı alternatiften yeni `Ordered` PO | Başarılı |
| Supplier Delay kaynak PO iptali + yeni PO SQL transaction'ı | Başarılı |
| Supplier Delay akışında e-posta oluşmaması | Başarılı |
| Python kaynak derleme kontrolü | Başarılı |
| Frontend lint | Başarılı, hata yok |
| Frontend production build | Başarılı |

## Güvenlik ve veri ilkeleri

- Gönderen/PO e-posta uyuşmazlığı otomatik iş reddi değildir; uyarı görünür
  ve insan onayı zorunlu tutulur.
- Demand Spike yalnız canlı satış ve stok bakiyesinden hesaplanır; aynı açık
  ajan siparişi varken çift PO oluşturulmaz.
- Supplier Delay alternatifi yalnız aktif, onaylı `ProductSuppliers` kaydından
  seçilir; e-posta alanı karar için zorunlu değildir.
- Yeni Supplier Delay PO'su ile kaynak PO iptali aynı SQL transaction'ında
  uygulanır.
- Price Anomaly karar endpoint'i üçüncü/alternatif seçeneği reddeder.
- Aynı onay ikinci kez farklı kararla uygulanamaz.
- Teslim ZIP'i `.env`, parola, API anahtarı, sanal ortam, build çıktısı ve
  `node_modules` içermez.
