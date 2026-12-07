# ERPilot v4.6 — Birleşik Operasyon Merkezi

Bu sürüm canlı SQL tabanlı Demand Spike, Price Anomaly ve Supplier Delay
akışlarını senaryo sekmeleri yerine tek bir operasyon merkezinde toplar.

## Arayüz

- Menü yalnız `Ana Sayfa`, `Onay Merkezi`, `Gelen Mailler`, `Ajan Aksiyonları`
  ve `Depo & Stok` ekranlarından oluşur.
- Ana Sayfa sistem durumunu, bekleyen onayları, kritik stokları ve son ajan
  aksiyonlarını özetler.
- Onay Merkezi üç senaryonun bütün insan kararlarını aynı kuyrukta gösterir.
- Gelen Mailler mail gövdesini, göndereni, PO'yu, senaryoyu ve işleme durumunu
  gösterir.

## Price Anomaly

- `ekmenzeynep4@gmail.com` gibi PO tedarikçi adresiyle eşleşmeyen gönderenler
  otomatik reddedilmez; güvenlik uyarısıyla insan onayına gider.
- Mailin altında en fazla iki cümlelik AI Insight, birim fiyat artışının olası
  nedenini açıklar.
- Onay kartında canlı stok görünür.
- Yalnız `Yeni fiyatı kabul et` ve `Fiyat artışını reddet` seçenekleri vardır.
- Kabul mevcut PO'nun birim fiyatını ve toplamını SQL'de günceller; red eski
  fiyatı korur. Bu senaryo yeni PO veya e-posta oluşturmaz.

## Supplier Delay

- Gönderen uyuşmazlığı otomatik ret değildir; insan onayı zorunludur.
- Karar verilmeden kaynak PO değiştirilmez.
- Alternatif onayında yalnız aktif/onaylı ve ürüne bağlı tedarikçi seçilebilir;
  kaynak PO `Cancelled`, yeni PO `Ordered` olur.
- Alternatif tedarikçi e-posta adresi zorunlu değildir ve e-posta gönderilmez.

## Doğrulama

- 24 backend senaryo/entegrasyon testi geçti.
- Frontend lint ve production build başarıyla tamamlandı.
