# ERPilot v4.7 — Demand Spike Tedarikçi Seçimi

## Yeni akış

- Demand Spike siparişleri tutardan bağımsız olarak insan onayına gider.
- Ürünü sağlayan bütün aktif ve onaylı tedarikçiler Onay Merkezi'nde listelenir.
- Teslim süresi, beklenen teslim tarihi, MOQ, miktar, birim maliyet ve toplam
  tutar tek ekranda karşılaştırılır.
- En hızlı seçenek yıldızlı **AI Önerisi** olarak gösterilir; karar kullanıcıya
  bırakılır.
- Seçilen tedarikçi onay sırasında canlı SQL verisiyle yeniden doğrulanır.
- PO'nun SupplierID, Quantity, UnitCost, TotalAmount, ExpectedDeliveryDate ve
  Status alanları seçime göre güncellenir.
- Sipariş e-postası yalnız seçilen tedarikçiye ve yalnız onaydan sonra gönderilir.
- Redde PO kapatılır, e-posta oluşturulmaz.

## Korunan düzeltmeler

- Çok parçalı gerçek PO numaraları (ör. `PO-2026-AI-DS-52D679B8`) algılanır.
- Daha önce `Skipped` olan e-postalar yeniden işleme endpoint'iyle gerçekten
  tekrar işlenir.
- Onay Merkezi yalnız gerçek onay nesnesi bulunan kayıtları gösterir.

## Doğrulama

- 24 backend entegrasyon/birim testi başarılı.
- Frontend lint kontrolü başarılı.
- Frontend production build başarılı.
