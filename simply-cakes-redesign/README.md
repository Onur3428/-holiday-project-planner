# Simply Cakes & Cupcakes: ana sayfa yeniden tasarımı

simplythecupcake.com için yeni bir ana sayfa önerisi. Canlı mağazanın gerçek ürünlerini, fiyatlarını, görsellerini ve bağlantılarını kullanır. Her ürün kartı ve buton, mağazanın gerçek Shopify sayfasına gider. Yani bu sayfa, sepet ve ödeme mevcut mağazada kalacak şekilde, olduğu gibi yayına alınabilir.

Açmak için `index.html` dosyasını tarayıcıda açmanız yeterli. Derleme adımı yok.

| Dosya | İçerik |
|---|---|
| `index.html` | Sayfa yapısı, SEO etiketleri, Google için işletme bilgisi (JSON-LD) |
| `styles.css` | Tasarım: renkler, yazı tipleri, mobil düzen |
| `app.js` | Ürün sekmeleri, "şu an açık mı" göstergesi, mobil menü |
| `products.js` | Mağazanın herkese açık `products.json` verisinden alınan 64 ürün (13 Aralık 2026) |

---

## Mevcut sitede bulduğum sorunlar

Ana sayfa 13 Aralık 2026'da incelendi.

### Hız
- Ana sayfanın HTML'i tek başına **~930 KB** ve **86 ayrı script** yüklüyor. Telefonda ve yavaş bağlantıda sayfa geç açılıyor.
- Ürünler 10'dan fazla kayan (carousel) bölümde tekrar ediyor; bazı ürünler (ör. Celebration, Sprinkles Cake) 3–4 kez görünüyor.

### Satış ve kullanılabilirlik
- **Ana eylem belirsiz.** Hero alanı yok; ziyaretçiyi karşılayan ilk şey "Looking For A Custom Order Quote ? Click Here!" bağlantısı.
- "Fan-Favorite Flavors" ile "Top Seller Cupcakes Flavors" neredeyse aynı içeriği iki kez gösteriyor.
- Ana menüde müşteriye yönelik olmayan sayfalar var: **Manager Request Form** ve **Job Application** (personel formları).
- "Click Here!", "Click to Order NOW!" gibi bağlantı metinleri hem erişilebilirlik hem SEO açısından zayıf.
- Teslimat/ödül/okul gibi güçlü avantajlar sayfanın içine dağılmış; bir bakışta görülmüyor.

### SEO (Google'da bulunma)
- `meta description` bir anahtar kelime listesi ("Cupcakes around me, Cakes around me, …"). Google bunu genelde yok sayar ve arama sonucunda kötü görünür.
- Sayfa başlığı yalnızca "Simply Cakes and Cupcakes"; ne şehir ne ürün geçiyor.
- Tek `<h1>` logonun kendisi, yani sayfanın konusu başlıkta yazmıyor.
- **İşletme yapılandırılmış verisi (Bakery / LocalBusiness schema) yok.** Adres, saatler ve telefon Google'a makine tarafından okunabilir biçimde verilmiyor.
- "Custom Cakes", "Wedding Cakes", "48HRS NOTICE" gibi önemli bilgiler **görselin içine yazılmış**. Google ve ekran okuyucular bunları okuyamaz.

### Erişilebilirlik
- Ana sayfadaki 104 görselin **92'sinde alt metni boş**.
- Haritalar için iki farklı link var; biri `google.ca` ve adresin içine telefon numarası karışmış.

### Katalog düzeni
- Bazı ürünlerin başlığı sadece numara: "1020", "1021" … "1030".
- Yazım hataları: "Mini **Fruitty** Pebbles", "Jar**'s** by Simply Cakes", "**Pooop**".
- Ürün fotoğrafları farklı stillerde (bazıları renkli lekeli arka planlı, bazıları ahşap zemin üzerinde), sipariş süresi rozetleri de görselin içinde.

---

## Yeni tasarımda neler değişti

1. **Net bir hero alanı:** "ne satıyoruz, nerede, nasıl sipariş verilir" ilk ekranda. İki net buton var: *Order online* ve *Get a custom cake quote*.
2. **Canlı açık/kapalı durumu:** Pasifik saatine göre "Open now · until 5pm" veya "Closed · opens today at 10am" yazar; bugünün satırı saat tablosunda vurgulanır.
3. **Tek bir ürün alanı + sekmeler:** 10 ayrı carousel yerine Christmas / Cupcakes / Mini / Cakes / Jars / Macarons / Nut-free sekmeleri var. Kasım–Aralık'ta otomatik olarak Christmas sekmesi açılır, diğer aylarda Cupcakes. Ürünler tekrar etmez.
4. **Avantaj şeridi:** $8 teslimat, 7 gün açık, fındıksız seçenekler ve ödüller tek satırda.
5. **Özel sipariş akışı 3 adımda anlatılıyor:** fikir → onay → teslim. Teklif formu ve danışmanlık randevusuna doğrudan butonlar var.
6. **Mobil öncelikli:** telefonda altta sabit *Call* ve *Order now* çubuğu, büyük dokunma alanları, açılır menü.
7. **SEO:** açıklayıcı başlık ve açıklama, gerçek bir `<h1>`, Bakery JSON-LD (adres, saatler, telefon, hizmet bölgesi), sosyal medya paylaşım görseli (Open Graph).
8. **Erişilebilirlik:** her ürün görselinde alt metin, klavyeyle gezilebilen sekmeler (ok tuşları), "içeriğe atla" bağlantısı, görünür odak çerçevesi ve WCAG AA kontrastlı renkler.
9. **Hız:** görseller tembel yükleniyor (`loading="lazy"`), ekran boyutuna göre küçük sürüm (`srcset`) isteniyor, dış kütüphane yok. Uygulama kodu yaklaşık 8 KB, ürün verisi yaklaşık 20 KB.
10. Personel formları (iş başvurusu) menüden çıkarılıp altbilgiye "Careers" olarak taşındı. Yönetici formu müşteri sayfasından tamamen kaldırıldı.

---

## Shopify'a nasıl uygulanır

Bu tasarım düz HTML/CSS/JS. Canlı mağazaya geçirmek için iki yol var:

**A) Hızlı yol, mevcut temada (1–2 saat):** Shopify yönetiminde *Online Store → Themes → Customize* ekranından:
- Tekrar eden carousel'leri silin (Fan-Favorite **veya** Top Seller'dan birini bırakın).
- Menüden *Manager Request Form* ve *Job Application*'ı çıkarın (*Navigation*).
- *Preferences* altındaki başlık ve açıklamayı şunlarla değiştirin:
  - Başlık: `Simply Cakes & Cupcakes | Custom Cakes & Cupcakes in Mission Viejo, CA`
  - Açıklama: `Boutique bakery in Mission Viejo baking custom cakes, cupcakes, wedding cakes and holiday treats. Order online for pickup or $8 local delivery across Orange County.`
- `index.html` içindeki `<script type="application/ld+json">` bloğunu temanın `theme.liquid` dosyasında `</head>` öncesine yapıştırın.
- Her ürün görseline alt metin girin (*Products → ürün → görsel → Add alt text*).
- Numara başlıklı ürünleri ("1020"…"1030") yeniden adlandırın veya gizleyin; yazım hatalarını düzeltin.

**B) Tam yeniden tasarım:** Bu sayfa, bir geliştirici tarafından Shopify Liquid bölümlerine (section) dönüştürülebilir. O zaman `products.js` yerine ürünler doğrudan Shopify koleksiyonlarından gelir ve stok/fiyat değişiklikleri otomatik yansır.

> Not: `products.js` 13 Aralık 2026 tarihli bir kopyadır. Fiyat değişirse bu dosya güncellenmeli. B yolunda bu sorun ortadan kalkar.
