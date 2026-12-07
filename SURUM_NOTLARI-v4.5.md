# ERPilot v4.5

Bu sürüm üç canlı operasyon senaryosunu tek uygulama içinde, ayrı çalışma
alanlarında sunar.

- Genel Bakış yalnızca sistem durumunu ve öncelikli sayıları özetler.
- Demand Spike, Price Anomaly ve Supplier Delay ayrı senaryo sekmelerindedir.
- Onay Merkezi, Gelen Mailler, Ajan Aksiyonları, Canlı Stok ve Satın Alma
  kayıtları ayrı sekmelerde tutulur.
- Price Anomaly AI Insight, karar veya aksiyon özeti yerine birim fiyat
  artışının olası nedenini en fazla iki cümlede açıklar.
- Neden analizi mail metni, ürün grubu ve ölçülen fiyat artış oranına dayanır.
- Demand Spike ve Supplier Delay canlı SQL, PO, e-posta ve audit davranışları
  korunmuştur.

Doğrulama: 24 backend testi, frontend lint ve production build başarılıdır.
