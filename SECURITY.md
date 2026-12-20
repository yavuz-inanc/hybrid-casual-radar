# Güvenlik ve gizlilik

## Paylaşılan dosyalar

- Depodaki HTML, herkese açık mağaza kayıtları ve günlük ölçümlerle hazırlanır. Veritabanı, cihaz yolları, kullanıcı notları, favoriler ve yerel günlükler paylaşılmaz.
- Not ve favoriler tarayıcının yerel depolama alanında tutulur. Tarayıcı verileri şifreli bir kasa işlevi görmez. Notlara hassas bilgi yazma.
- CSV dışa aktarımı seçili oyunları ve koleksiyon adlarını içerir. Kişisel notlar eklenmez. Paylaşmadan önce dosyayı incele.
- Oyun görselleri Apple ve Google'ın sunucularından yüklenir. Harici araştırma bağlantılarını açtığında ilgili site arama terimlerini alabilir.

## Yerel tarayıcı

Python betiği yalnızca tanımlı HTTPS mağaza ve görsel adreslerini kullanır. Yönlendirmeler de denetlenir. İndirilen yanıtlar ve görüntü boyutları sınırlıdır. Üretilen HTML'de veriler JSON olarak kodlanır. İçerik güvenlik politikası çalıştırılacak betiği özet değeriyle sınırlar.

Uygulamayı normal bir kullanıcı hesabında çalıştır. Python ve bağımlılıkları güncel tut. Kendi çıktılarını yayımlarken `--share` kullan ve dosyayı incele. Yerel veri klasörleri, günlükler, CSV dosyaları, ortam dosyaları ve çalıştırılabilir paketler Git takibinin dışındadır.

## Bildirim

Güvenlik sorunu bildirirken erişim anahtarı, kişisel veri, veritabanı veya tam günlük paylaşma. GitHub'da özel güvenlik bildirimi seçeneği açıksa onu kullan. Hassas ayrıntıları herkese açık bir issue içinde yayımlama.
