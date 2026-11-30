# JamDeck — Sürüm Yayınlama Rehberi

Uygulamanın içinde güncelleme sistemi var ve depo **uygulamaya gömülü**:
`backend/version.py` → `UPDATE_REPO = "fat1h-ozturk/JamDeck"`. Uygulama açılışta ve
"Güncellemeleri Denetle" butonuyla bu deponun son Release'ini kontrol eder,
zip'i indirir, tek tıkla kendini günceller (ayarlar/oylar/kodlar korunur).

> Depo **public** olmalı (uygulama token'sız denetler). Depo taşınırsa
> `UPDATE_REPO` güncellenip yeni sürüm çıkarılır.

## Her yeni sürümde

1. `backend\version.py` → `APP_VERSION = "2.1.0"` (tek kaynak; arayüz buradan okur).
2. ```powershell
   .\build_release.ps1
   ```
   → `release\JamDeck-v2.1.0-win64.zip` (güncelleyicinin indirdiği asset — ŞART)
   → `release\JamDeck-Setup-v2.1.0.exe` (Inno Setup kurulum exe'si — ilk kurulum için)
3. Sürüm notlarını bir dosyaya yazın (örn. `release\notlar.md`) ve:
   ```powershell
   & "C:\Program Files\GitHub CLI\gh.exe" release create v2.1.0 release\JamDeck-v2.1.0-win64.zip release\JamDeck-Setup-v2.1.0.exe --title "v2.1.0" --notes-file release\notlar.md
   ```
   Notlar uygulamadaki güncelleme kartında "Sürüm notları" olarak görünür.
   (PowerShell 5.1'de çok satırlı `--notes` parametresi tırnak içerince bozuluyor — `--notes-file` kullanın.)

Hepsi bu. Eski sürümü çalıştıran herkes açılışta "Yeni sürüm var" bildirimi
alır; Kurulum'dan **İndir & Kur → Kur ve Yeniden Başlat** der, uygulama kapanır,
yeni sürüm kurulur ve kendiliğinden açılır.

## Nasıl çalışıyor (özet)

- Denetim: `api.github.com/repos/{repo}/releases/latest` (anonim, saatte 60
  istek limiti — açılışta tek istek).
- İndirme: zip `%TEMP%\jamdeck_update.zip`'e iner (ilerleme çubuğu).
- Kurulum: zip Python'da açılır → kullanıcı durumu (`jam_settings.json,
  votes.json, access.json, game_overrides.json`) yedeklenir → `%TEMP%`'e
  yazılan bir .bat uygulama kapanınca `robocopy` ile yeni sürümü üstüne
  kopyalar, JSON'ları geri yükler, uygulamayı başlatır, kendini siler.
  Günlük: `%TEMP%\jamdeck_update.log`.
- Çevrimdışı: Kurulum → **Zip'ten Güncelle** ile elden verilen release zip'i
  aynı mekanizmayla kurulur.

## Notlar / bilinen durumlar

- **SmartScreen:** exe imzasız olduğu için ilk çalıştırmada Windows uyarı
  verebilir → "Daha fazla bilgi → Yine de çalıştır". Ücretsiz yapılabilenler
  (her yeni sürümde tekrarlanması önerilir):
  1. **Microsoft'a temiz dosya bildirimi:** https://www.microsoft.com/wdsi/filesubmission
     → "Software developer" olarak hem Setup exe'yi hem zip'i gönderin
     (Microsoft hesabıyla, ücretsiz; analiz birkaç gün sürebilir).
  2. SmartScreen uyarısı ekranındayken **"Report that this app is safe"**
     bağlantısını kullanın.
  3. Exe'de tam sürüm metadata'sı var (ProductName=JamDeck, build sırasında
     `version_info.txt` üretilir) — itibar sistemine tutarlı kimlik sinyali.
  - Kalıcı çözüm kod imzalama sertifikasıdır (örn. Certum bireysel, ~€70-90/yıl);
    alınırsa `build_release.ps1`'e signtool adımı eklenecek.
- **Güvenlik duvarı:** Setup, "Güvenlik duvarı izni ekle" görevi işaretliyken
  (varsayılan) kurulumda BİR KEZ UAC onayı ister ve JamDeck için gelen-bağlantı
  kuralı yazar → jam günü oylama/sayaç sunucusu açılırken Windows izin penceresi
  ÇIKMAZ. UAC iptal edilirse kurulum sorunsuz devam eder, izin penceresi eskisi
  gibi ilk sunucu başlatmada gelir. Kaldırmada kural silinir.
  Kontrol: `netsh advfirewall firewall show rule name="JamDeck"`.
- `robocopy /E` üstüne kopyalar, silmez: çok eski sürümden kalan artık dosyalar
  klasörde kalabilir (zararsız). Temiz kurulum isterseniz klasörü silip zip'i
  elle açın.
- Zip yapısı: kökte `JamDeck\` klasörü (build_release.ps1 böyle üretir).
  Güncelleyici, exe'yi kökte ya da tek alt klasörde de bulabilir (toleranslı).
