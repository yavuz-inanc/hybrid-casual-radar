# Hybrid Casual Radar

Yeni mobil oyunları mekaniklerine, yayıncılarına ve mağaza sayaçlarındaki değişimlere göre inceleyen Türkçe bir HTML uygulaması.

**[Hazır HTML dosyasını indir](https://github.com/yavuz-inanc/hybrid-casual-radar/raw/refs/heads/main/HybridCasualRadar.html)**

Dosyayı bilgisayarına kaydet ve Chrome veya Edge ile aç. GitHub dosyayı metin olarak gösterirse **Download raw file** düğmesini kullan. Hazır arşivi görüntülemek için Python, kurulum veya API anahtarı gerekmez.

## Arşivde ne var?

20 Aralık 2026 tarihli örnek arşivde 341 mağaza kaydı var. Keşfet ilk açılışta arşivin son 7 gününde yayımlanan ve 50 puan eşiğini geçen adayları listeler. Tüm oyunları görmek için **Son 30 gün** ve **Tüm kayıtlar** seçeneklerini kullan.

- **Keşfet** ile bir oyunun ekran görüntülerini aç, benzer oyunları bul ve mağazaya git.
- **Yükselenler** ile günlük ve haftalık değişimi izle. Android için tahmini indirmeler, iOS için değerlendirme sayıları gösterilir.
- **Hit adayları** ve **Pazar doygunluğu** üzerinden büyüme sinyallerini ve mekaniklerin paylarını karşılaştır.
- **Soft launch** ile altı ülkedeki mağaza görünürlüğünü incele.
- **Koleksiyonlar** üzerinden oyunları klasörlere ayır ve not ekle. Favoriler, notlar ve tema tarayıcı profilinde saklanır. Dosyayı taşımak veya tarayıcı verilerini silmek kayıtlara erişimi etkileyebilir.

**Veri kapsamı** — İndirilen HTML belirli bir tarihteki sonuçları gösterir. Günler bu tarihe göre hesaplanır. Sayfayı yenilemek mağazaları taramaz. Görseller mağazalardan yüklendiği için internet bağlantısı gerekir. Hazır sürümde tam mağaza açıklamaları ve kişisel tarama geçmişi yer almaz. Benzerlik karşılaştırmasında açıklama metni ancak yerel tam arşivde kullanılır.

## Kendi arşivini güncelle

Python 3.13 ile test edildi. Depoyu indirip açtıktan sonra ana klasörde, Windows PowerShell üzerinden çalıştır.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
.\.venv\Scripts\python.exe src\daily.py --open
```

İlk tarama birkaç dakika sürebilir. **outputs/HybridCasualRadar.html** güncellenir ve tarayıcıda açılır. Veritabanı ile günlükler varsayılan olarak `src/data/` içinde tutulur. Ayrı bir konum için `RADAR_HOME` ortam değişkenini kullanabilirsin.

| Komut seçeneği | İşlev |
| --- | --- |
| Seçenek yok | Mağazaları tara ve yeni HTML oluştur |
| `--open` | İşlem bittiğinde yerel HTML dosyasını aç |
| `--publish` | Mağazalara bağlanmadan mevcut veritabanından HTML üret |
| `--share` | Açıklamaları, tarama geçmişini ve ölçümlerin saat bilgisini çıkar |

Örneğin son yerel taramadan paylaşılabilir bir dosya üretmek için `.\.venv\Scripts\python.exe src\daily.py --publish --share` çalıştır. Seçenekler aynı çıktı dosyasını günceller. Bu işlem GitHub'a dosya göndermez.

### Günlük tarama

Windows Görev Zamanlayıcı'da günlük 09.00 tetikleyicisiyle bir görev oluştur. Program alanına sanal ortamındaki `.venv\Scripts\pythonw.exe` dosyasının tam yolunu, bağımsız değişken alanına çift tırnak içinde `src\daily.py` dosyasının tam yolunu gir. Başlangıç klasörünü deponun ana klasörüne ayarla. HTML dosyası kendi başına bir Windows görevi oluşturmaz.

## Verileri yorumlarken

Apple'ın herkese açık RSS, Search ve Lookup yanıtları ile Google Play'in seçili kategori, yayıncı ve oyun sayfaları kullanılır. Liste tüm mağazayı kapsamaz. Sayaçlar gecikebilir. İndirme eşiği tek başına büyüme hesabında kullanılmaz. Bir günlük fark için ardışık iki gün, haftalık fark için yedi gün arayla ölçüm gerekir. Puanlar tahminidir. Ülke görünürlüğü, resmi lansmanı veya yüklenebilirliği doğrulamaz.

## Geliştirme

Ana şablon `src/page.html`, HTML üreticisi `src/render.py`, tarama giriş noktası `src/daily.py` dosyalarıdır. Hazır HTML, şablonun filtrelenmiş veriyle üretilen kopyasıdır. Şablonun betik içeriği değişirse HTML üreticisi içerik güvenlik politikasını yeniden hesaplar.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
node tests/browser.js
```

İlk komut çevrimdışı Python testlerini, ikincisi Node.js ile arayüz mantığının testlerini çalıştırır. Gizlilik ve paylaşım ayrıntıları için [güvenlik notlarına](SECURITY.md) bak.
