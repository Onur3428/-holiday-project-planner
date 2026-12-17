# Öneri algoritması inceleme notları

**İncelenen commit:** `4806ed1` — "Add destination planner algorithm and database loader" (7 Aralık 2026)
**Dosyalar:** `backend/planner.py`, `backend/data.py`, `backend/travel_planner.db`

Dosyalarda hiçbir değişiklik yapılmadı. Aşağıdaki sonuçlar, algoritma veritabanındaki verilerle çalıştırılarak elde edildi.

---

## Genel durum

Kod düzenli ve okunaklı: maliyet hesabı (uçak + otel × gece + günlük harcama × gün), bütçe eleme ve puanlama (iklim 3, tarz 2 puan) ayrı fonksiyonlara bölünmüş. Fonksiyon isimleri ve açıklamalar anlaşılır.

Ama veriden ve birkaç küçük kod detayından kaynaklanan, sonuçları doğrudan etkileyen sorunlar var.

---

## Önemli sorunlar

### 1. Otel fiyatlarında para birimi karışık

`hotels` tablosunda bazı şehirlerin fiyatları dolar, bazıları yerel para birimi gibi görünüyor:

| Şehir | Otel sayısı | En düşük | Medyan | En yüksek |
|---|---|---|---|---|
| Amsterdam | 200 | 70 | 226 | 11.581 |
| Barcelona | 200 | 18 | 239 | 924 |
| Istanbul | 200 | 443 | **3.721** | 43.233 |
| Rome | 200 | 42 | 175 | 2.283 |
| Tokyo | 200 | 3.750 | **18.909** | 152.704 |

İstanbul büyük ihtimalle Türk lirası, Tokyo Japon yeni. Algoritma hepsini aynı birimde topladığı için:

- İstanbul'un 7 günlük maliyeti **23.149** çıkıyor, normal bütçelerde hep eleniyor.
- Tokyo **100.000** bütçede bile çıkmıyor (7 gün ≈ 114.965).
- Örnek: `{"budget": 2000, "style": "Adventure", "climate": "Temperate", "days": 7}` için tek uygun şehir Tokyo olmalıyken, sonuç hiçbir kritere uymayan **Rome** (`is_match: False`).

**Öneri:** Fiyatları veritabanına aktarırken (seed aşamasında) tek bir para birimine çevirmek ya da tabloya bir `currency` sütunu ekleyip hesaplarken çevirmek.

### 2. Büyük/küçük harf duyarlılığı

Veritabanında değerler `"Cultural"`, `"Temperate"` gibi büyük harfle başlıyor. Karşılaştırma birebir yapıldığı için `"cultural"` / `"temperate"` gönderilirse hiçbir şehir eşleşmiyor.

- Örnek: `{"budget": 3000, "style": "cultural", "climate": "temperate", "days": 5}` → tüm sonuçlar `is_match: False`.
- Sitedeki form değerleri küçük harf (`cultural`, `relaxing`, ...), yani siteye bağlanınca bu sorun doğrudan ortaya çıkar.

**Öneri:** `climate_points` ve `style_points` içinde iki tarafı da `.lower()` ile karşılaştırmak.

### 3. 1 günlük gezide otel ücretsiz oluyor

`hotel_cost` gece sayısını `days - 1` alıyor. 1 günlük gezide 0 gece olduğu için otel 0'a düşüyor ve normalde hiç çıkmayan Tokyo birden 1.010 maliyetle listeye giriyor.

Ayrıca `flight_cost` içindeki TODO hâlâ açık: `avg_flight_cost` tek yön mü, gidiş-dönüş mü belli değil.

**Öneri:** Minimum 1 gece saymak (ya da en az 2 gün istemek), uçak fiyatının ne olduğunu netleştirmek.

---

## Küçük notlar

- **Günlük harcama her zaman 60:** `destinations` tablosunda `avg_daily_spend` sütunu yok, bu yüzden `data.py` hiçbir şehir için bu değeri eklemiyor ve `DEFAULT_DAILY_SPEND = 60` kullanılıyor.
- **Eşit puanlarda sıra rastgele:** Sıralama sadece puana göre yapılıyor. Puanlar eşitse sonuç veritabanındaki sıraya göre geliyor. Örneğin ucuz olanı öne almak için sıralama anahtarına maliyet eklenebilir:
  `scored.sort(key=lambda pair: (-pair[0], calculate_cost(answers, pair[1])))`
- **Aktiviteler kullanılmıyor:** `activities` tablosunda 616 kayıt var ama algoritmada hiç geçmiyor.
- **Güncel olmayan açıklama:** `create_plan`'in docstring'i eski alan adlarından bahsediyor (`"name"`, `"style"`, `"cost_per_day"`). Şu anki alanlar `city`, `primary_vibe`, `climate`, `avg_flight_cost`, `hotel_per_night`.
- **Veri kapsamı:** Veritabanında 5 şehir, 2 iklim (`Temperate`, `Mediterranean`) ve 2 tarz (`Cultural`, `Adventure`) var.

---

## Siteyle uyum

Algoritma şu an siteye (`COMP303/` Django uygulaması) bağlı değil. Site hâlâ `COMP303/data/destinations.json` dosyasındaki 12 şehri kullanıyor. İkisi farklı sorular soruyor:

| | Algoritma (`backend/`) | Site (`COMP303/`) |
|---|---|---|
| Şehir sayısı | 5 | 12 |
| Tarz / vibe | Cultural, Adventure | cultural, relaxing, nature, food |
| Bütçe | Dolar tutarı | Seviye: $ / $$ / $$$ |
| Mevsim / iklim | İklim soruluyor, mevsim yok | Mevsim soruluyor, iklim yok |
| Gün sayısı | Var | Var (yeni eklendi) |

Bağlamadan önce ekibin şunlara karar vermesi gerekiyor:

1. Hangi veri kaynağı kullanılacak (veritabanı mı, JSON mı, ikisi birleştirilecek mi)?
2. Formda hangi sorular sorulacak (iklim mi mevsim mi, dolar bütçe mi seviye mi)?
3. Tarz/vibe isimleri ortak bir listeye nasıl indirilecek?

---

## Kendin denemek için

`backend/` klasöründe:

```python
import planner, data

dests = data.load_destinations("travel_planner.db")
print(planner.create_plan({"budget": 2000, "style": "Adventure", "climate": "Temperate", "days": 7}, dests))
print(planner.create_plan({"budget": 3000, "style": "cultural", "climate": "temperate", "days": 5}, dests))
print(planner.create_plan({"budget": 1500, "style": "Cultural", "climate": "Temperate", "days": 1}, dests))
```
