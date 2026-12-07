# ERPilot v4.12 — Giriş ve Azure Güncelleme Rehberi

Bu sürüm mevcut SQL tablolarını, kayıtları ve senaryo akışlarını değiştirmez.
Arayüz ile kullanıcı karar API'lerinin önüne tek kullanıcılı, imzalı oturum
katmanı ekler. Mevcut `X-ERPilot-Key` entegrasyonları çalışmaya devam eder.

## Giriş hesabını hazırlama

Proje ana klasöründe ve `.venv` aktifken:

```powershell
python .\scripts\setup_login.py
```

Komut iki kez parola ister. Yazılan karakterler ekranda görünmez. Parola en az
12 karakter olmalıdır. Kullanıcı adı sabittir:

```text
admin@example.com
```

Komut `.env` dosyasına yalnız parola özeti (hash) ve rastgele oturum anahtarı
yazar; açık parola kaynak kodda veya `.env` içinde saklanmaz.

## İlk yerel çalıştırma

Terminal 1 — backend:

```powershell
cd "PROJE_KLASORU"
.\.venv\Scripts\Activate.ps1
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --workers 1
```

Terminal 2 — frontend geliştirme ekranı:

```powershell
cd "PROJE_KLASORU\frontend"
Copy-Item .env.example .env -ErrorAction SilentlyContinue
npm.cmd ci
npm.cmd run dev
```

Tarayıcıda Vite'ın gösterdiği `http://127.0.0.1:5173` adresini açın.

## Azure VM'de tek adresle çalıştırma

Frontend üretim dosyasını oluşturun:

```powershell
cd "C:\ERPilot-Azure\ERPilot-v4.12-Giris-Korumali\frontend"
Remove-Item Env:VITE_API_BASE_URL -ErrorAction SilentlyContinue
Remove-Item .\.env -ErrorAction SilentlyContinue
npm.cmd ci
npm.cmd run build
```

Ardından proje ana klasörüne dönüp backend'i başlatın:

```powershell
cd "C:\ERPilot-Azure\ERPilot-v4.12-Giris-Korumali"
.\.venv\Scripts\Activate.ps1
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --workers 1
```

Şu adres giriş ekranını göstermelidir:

```text
http://127.0.0.1:8000/
```

Sağlık kontrolü giriş gerektirmez:

```text
http://127.0.0.1:8000/health
```

## Eski Azure klasörünü güvenli güncelleme

1. Eski backend terminalinde `Ctrl+C` ile uygulamayı durdurun.
2. Eski klasörü silmeyin; adının sonuna `-YEDEK` ekleyin.
3. Bu paketi `C:\ERPilot-Azure\ERPilot-v4.12-Giris-Korumali` konumuna açın.
4. Eski çalışan klasördeki `.env` dosyasını yeni klasöre kopyalayın.
5. Yeni klasörde `python .\scripts\setup_login.py` çalıştırın.
6. Mevcut `.venv` yerine yeni klasörde sanal ortam oluşturup paketleri kurun.
7. Frontend'i yukarıdaki Azure komutlarıyla derleyin.
8. Backend'i tek worker ile başlatın ve giriş/SQL ekranını test edin.

`.env`, `.venv`, `node_modules` ve SQL veritabanı ZIP'in içinde değildir.
Mevcut SQL Server verileri silinmez veya yeniden oluşturulmaz.

## Güvenlik notları

- HTTP/Bastion testinde `ERPILOT_AUTH_COOKIE_SECURE=false` kalır.
- Uygulama şirket onaylı HTTPS adresine geçtiğinde bu değer `true` yapılır.
- SQL portu ve `8000` portu doğrudan herkese açılmaz.
- `.env` dosyası ZIP'e, Git'e veya ekran görüntüsüne eklenmez.
- Mail ve kural tarayıcılarını canlıya alırken aynı anda yalnız bir backend
  süreci çalıştırılır; aksi hâlde aynı mail/olay iki kere işlenebilir.

## Kabul kontrolü

- Giriş yapmadan `/inventory` çağrısı `401` dönmeli.
- Yanlış parola giriş vermemeli.
- Doğru girişten sonra stok ve onay ekranı canlı SQL verisini göstermeli.
- Çıkıştan sonra arayüz tekrar giriş ekranına dönmeli.
- `X-ERPilot-Key` kullanan satış ve tedarikçi entegrasyonları çalışmalı.
- Demand Spike, Supplier Delay ve Price Anomaly kararları önceki akışlarını
  korumalı.
