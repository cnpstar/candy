# Candy Crush Saga Karar Destek ve Hamle Tavsiye Uygulaması — Kaynak İnceleme ve Mimari Tasarım

Bu doküman, **Aşama 1** kapsamında incelenen 4 açık kaynak GitHub deposunun teknik analizini, güncel Candy Crush Saga mekanik ve kural tablolarını, **Aşama 2** hedef uygulama mimarisini ve **Aşama 3** doğrulama/test planını içerir.

> [!NOTE]
> Bu aşamada **hiçbir uygulama kodu yazılmamış** ve `_ref_repos/` altına klonlanan 4 depodaki **hiçbir betik, kaynak kodu, `.jar` veya çalıştırılabilir dosya çalıştırılmamıştır**. Tüm incelemeler tamamen salt-okunur (read-only) yapılmıştır.

---

## 1. Çalışma Ortamı ve `wiki_export/` Durum Bildirimi

> [!WARNING]
> **Eksik `wiki_export/` Klasörü ve Fandom Cloudflare Engeli**
> 1. `/home/antigravity/cnpstar/candy` çalışma dizininde `wiki_export/` klasörü (Markdown belgeleri ve indirilen ikon görselleri) **mevcut değildir**.
> 2. İlk ortam kontrolünde bu uzak Linux sanal makinesinden `https://candycrush.fandom.com/wiki/Candies` adresine yapılan erişim denemesi Cloudflare anti-bot korumasına takılmıştır (`HTTP/2 403`, `cf-mitigated: challenge`, `https://challenges.cloudflare.com`).
> 3. Güvenlik ve erişim politikası gereği anti-bot doğrulaması aşılmaya çalışılmamış, Fandom'a tekrar istek atılmamış ve alternatif/önbellek URL denemesi yapılmamıştır.
> 4. Bu nedenle aşağıdaki mekanik ve kural tabloları, **`mulliganaceous/CandyCrush` (son güncelleme: Ağustos 2026)** deposundaki güncel veri şemaları/taksonomileri ile standart Candy Crush Saga kuralları kullanılarak oluşturulmuştur. `wiki_export/` (özellikle `images/` altındaki güncel ikon şablonları) paylaşıldığında şablon eşleme ve tüm kural satırları birebir doğrulanacaktır.

Ayrıca kullanıcının paylaştığı Python scraper betiği yerel makinede çalıştırılmak üzere tasarlandığından (ve mevcut ortamda `requests`/`beautifulsoup4` kurulu olmadığından, ağ erişimi de Cloudflare challenge döndürdüğünden), `wiki_export/` çıktısının kullanıcı tarafından yerel ortamda oluşturulup repoya push edilmesi veya sohbete yüklenmesi en temiz yoldur.

---

## 2. 4 Referans GitHub Reposunun Detaylı Analizi

Tüm depolar `.gitignore` ile hariç tutulan `_ref_repos/` klasörüne `git clone --depth 1` ile indirilmiştir.

### 2.1 Özet Karşılaştırma Tablosu

| Depo | Dil / Yığın | Son Güncelleme | Kapsam | İşe Yarayanlar | Eski / Hatalı Yönler | Projemizdeki Rolü |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `alexene/CCrush-Bot` | Python 2 (MIT) | Ağustos 2023 | Masaüstü ekran yakalama, SVM tanıma, basit çözücü, otomatik tıklama | Kare farkı ile animasyon bekleme (`board_is_moving`), renk ailesi eşleştirme (`match_list`), üst boşluklara `-1` atama | Python 2, eski sklearn API, `win32api` otomatik tıklama, sabit `9x9` kutu, çok kritik fizik/sınır hataları | Stabilite bekleme fikri ve halüsinasyonsuz boşluk yaklaşımı referansı |
| `applidium/CandyCrushSolver` | Java / Android + OpenCV 3 | Aralık 2019 | Mobil overlay, OpenCV/renk tabanlı grid tespiti, komşu-desen taraması | Yarı saydam overlay (`HeadLayer`), dinamik satır/sütun hizalama (`alignGrid`), dengeli 1–7 skor basamakları, ekran görüntüsü test seti | Android/OpenCV 3.1/eski `TYPE_PHONE`, özel şeker ve engel yok, `Core.normalize(0,1)` hatalı pozitif sorunu, simülasyonsuz arama | Dinamik ızgara/delik tespiti, dengeli skorlama ve `test/res/` ekran görüntüsü test referansı |
| `karan1149/candy-crush-rl` | Python 2 | Ekim 2017 | 5 renkli oyuncak Match-3 simülatörü ve Q-learning / NN denemesi | Alt satır önceliği, hareketlilik (`numValidMoves`), satır/sütun renk yoğunluğu (`maxCount`), durum uzayı analizi (`Q-summary.txt`) | Özel şeker/engel yok, `random.randint` halüsinasyonu, birden çok eşleşmeyi kaçıran ve `elif` ile dikey hamle düşüren hatalı simülatör | Sezgisel değerlendirme özellikleri ve sınırlı derinlikli arama gerekçesi |
| `mulliganaceous/CandyCrush` | Python 3 / Lua / Arşiv | Ağustos 2026 | Güncel Candy Crush Saga yapılandırma/veri şemaları ve wiki çıkarım araçları | 2026 güncel `ORDERNAMES` taksonomisi, özel kombo kodları, `tileMap` çok katmanlı hücre kodlaması, `gameModeName` bölüm türleri | Çözücü/görüntü işleyici/UI değildir; eski `.jar`/`.rar`/`.7z` çıkarıcıları içerir | Güncel oyun mekanikleri, engel kataloğu, çok katmanlı `Cell` şeması ve mod taksonomisi |

---

### 2.2 Repo Bazlı Teknik Bulgular

#### A) `alexene/CCrush-Bot` (Python 2, MIT, 2015–2023)
- **İşe yarayanlar:**
  - [main.py](file:///home/antigravity/cnpstar/candy/_ref_repos/CCrush-Bot/main.py): `board_is_moving` ve `compare_images` fonksiyonları görüntüyü 4x küçülterek kare farkı üzerinden tahtanın hareketli/animasyonda olup olmadığını kontrol etme fikrini basit ve düşük CPU maliyetli biçimde uygular.
  - [simple_solver.py](file:///home/antigravity/cnpstar/candy/_ref_repos/CCrush-Bot/simple_solver.py): `match_list` yapısı, normal + yatay çizgili + dikey çizgili + paketli şekerleri aynı renk ailesi olarak eşleştirmeyi temiz biçimde ifade eder.
  - Patlayan taşlardan yukarıda boşalan yerlere rastgele taş uydurmak yerine `-1` (boş/bilinmeyen) atayarak halüsinasyonsuz yerçekimi yaklaşımına doğru ilk adımı atar.
- **Eski / Hatalı / Kullanılmayacak yönler:**
  - Python 2 sözdizimi ve kaldırılmış `sklearn.cross_validation` / `sklearn.externals.joblib` API'leri kullanır ([sklearn_decoder.py](file:///home/antigravity/cnpstar/candy/_ref_repos/CCrush-Bot/sklearn_decoder.py)).
  - `do_move` içinde `win32api` ile doğrudan fare tıklaması/sürüklemesi yapar — **projemizde kesinlikle yasaktır**.
  - `board_box = (366, 166, 1008, 738)` sabit piksel koordinatlarına ve sabit `9x9` ızgaraya bağlıdır.
  - `ImgRecognizer`, `32x32` ham piksel vektörleriyle Linear SVM eğitir; özel şeker sınıfı başına sadece 1–10 adet `.bmp` örneği vardır, jöle/engel/bomba/malzeme sınıfı yoktur ve Renk Bombası yanlışlıkla `"chocolate"` (`id=12`) olarak etiketlenmiştir ([debug_utils.py](file:///home/antigravity/cnpstar/candy/_ref_repos/CCrush-Bot/debug_utils.py)).
  - `simple_solver.py` kritik fizik hataları barındırır:
    - `solve_board` döngüsü `range(0, 8)` kullandığı için **9. satır ve 9. sütunu tamamen atlar**.
    - `check_direction` sınır kontrolü `> self.board_size` şeklinde off-by-one hatalıdır (`>=` olmalıdır).
    - Özel + Özel kombosunu simüle etmeden sabit `500000` puan verir ve sadece `[start, end]` olmak üzere 2 taşı siler.
    - Paketli (Wrapped) şekerin `3x3` çift patlamasını, L/T eşleşmesini ve düz 5'li Renk Bombası oluşumunu hiç simüle etmez.
    - 4'lü eşleşmede takas yönüne bakmaksızın kör `+= 1` ile yatay çizgili üretir ve yalnızca 1-ply açgözlü arama yapar.

#### B) `applidium/CandyCrushSolver` (Java / Android + OpenCV 3, 2016–2019)
- **İşe yarayanlar:**
  - [HeadLayer.java](file:///home/antigravity/cnpstar/candy/_ref_repos/CandyCrushSolver/app/src/main/java/com/applidium/candycrushsolver/android/HeadLayer.java): Odağı ve dokunuş/tıklamaları alttaki oyuna geçiren yarı saydam overlay yaklaşımı (`FLAG_NOT_FOCUSABLE | FLAG_WATCH_OUTSIDE_TOUCH`).
  - [FeaturesExtractor.java](file:///home/antigravity/cnpstar/candy/_ref_repos/CandyCrushSolver/app/src/main/java/com/applidium/candycrushsolver/engine/FeaturesExtractor.java): Sabit ekran kutusu yerine tespit edilen şeker koordinatlarından `sortSweets`, `alignGrid`, `readjustGridWithSymmetry` ve `fillGridForUnrecognizedCandies` adımlarıyla dinamik satır/sütun ızgarası çıkarır; `colStep * 1.5` boşluk eşiğiyle delik/boşluk (`null`) yerleştirir.
  - [Move.java](file:///home/antigravity/cnpstar/candy/_ref_repos/CandyCrushSolver/app/src/main/java/com/applidium/candycrushsolver/engine/Move.java): 10000/500000 gibi şişirilmiş sabitler yerine 1–7 arası dengeli, yorumlanabilir skor kademeleri kullanır.
  - Test yaklaşımı ([FeaturesExtractorTest.java](file:///home/antigravity/cnpstar/candy/_ref_repos/CandyCrushSolver/app/src/test/java/com/applidium/candycrushsolver/FeaturesExtractorTest.java), [MovesFinderTest.java](file:///home/antigravity/cnpstar/candy/_ref_repos/CandyCrushSolver/app/src/test/java/com/applidium/candycrushsolver/MovesFinderTest.java)): `testWithHoles`, `testWithMoreHoles`, `testWithoutYellow`, `testFindSpecial5Moves`, `testFindSpecialBombMoves` gibi gerçekçi senaryolar ve `app/src/test/res/` altında **14 adet gerçek ekran görüntüsü** (`screenshot.png`, `screenshot2.png`–`screenshot12.png`, `screenshot_5special.png`, `screenshot_bomb.png`) içerir. Bu görüntüler Aşama 3'te `vision/` modülümüz için ek doğrulama referansı olarak değerlidir.
- **Eski / Hatalı / Kullanılmayacak yönler:**
  - Android projesidir; eski OpenCV 3.1 ve kullanımdan kalkmış `WindowManager.LayoutParams.TYPE_PHONE` API'sini kullanır.
  - [Sweet.java](file:///home/antigravity/cnpstar/candy/_ref_repos/CandyCrushSolver/app/src/main/java/com/applidium/candycrushsolver/engine/Sweet.java) yalnızca 6 temel renk (`GREEN, RED, ORANGE, YELLOW, PURPLE, BLUE`) içerir; özel şeker, jöle, engel, bomba veya malzeme desteği yoktur. Ayrıca `YELLOW("00CCCCFF")`, `PURPLE("CC0080FF")` ve `BLUE("FF0000FF")` sabitlerinde `#` öneki eksik olduğu için `parseRGBA` içindeki `color.substring(1)` ilk hex karakterini yutar (kanal parse hatası).
  - `matchFeature` fonksiyonu `Imgproc.matchTemplate(..., TM_CCOEFF_NORMED)` sonrasında `Core.normalize(result, result, 0, 1, Core.NORM_MINMAX)` uyguladığı için tahtada hiç bulunmayan bir rengi bile `1.0` tepe değerine çekip sahte pozitif üretir (sonradan `isFeatureAbsent` piksel kontrolüyle yamalanmıştır). **Projemizde `matchTemplate` sonucu asla min-max normalize edilmeyecektir.**
  - [MoveFinder.java](file:///home/antigravity/cnpstar/candy/_ref_repos/CandyCrushSolver/app/src/main/java/com/applidium/candycrushsolver/engine/MoveFinder.java) yerçekimi, şelale (cascade), özel kombo veya ileri bakış içermeyen salt komşu-desen taraması yapar; ayrıca `checkMatchHorizontalUp` içinde `bombTwoHorizontal` yerine `bombTwoVertical` kontrol eden bayrak hatası bulunur.

#### C) `karan1149/candy-crush-rl` (Python 2, 2016–2017)
- **İşe yarayanlar:**
  - [candy-Q-func.py](file:///home/antigravity/cnpstar/candy/_ref_repos/candy-crush-rl/candy-Q-func.py) ve [candy-Q-neural-train.py](file:///home/antigravity/cnpstar/candy/_ref_repos/candy-crush-rl/candy-Q-neural-train.py) (`getFeatureVec`, `maxCount`): Stratejik değerlendirme özellikleri oldukça öğreticidir — alt satır konumu (`minRow`/`maxRow` ile şelale potansiyeli), geçerli hamle sayısı (`numValidMoves` ile hareketlilik/kilitlenmeyi önleme) ve satır/sütun bazlı renk yoğunluğu (`maxCount` ile kurulum sinyali).
  - [Q-summary.txt](file:///home/antigravity/cnpstar/candy/_ref_repos/candy-crush-rl/Q-summary.txt): Sadece 5 renkli tahtada bile `5^81` durum uzayı oluştuğunu ve tablosal Q-learning / değer iterasyonunun gerçek zamanlı problem için pratik olmadığını net biçimde gösterir; bu da projemizde deterministik fizik simülatörü + sınırlı derinlikli **Beam Search** tercihini doğrular.
- **Eski / Hatalı / Kullanılmayacak yönler:**
  - Gerçek Candy Crush değil, 5 renkli sabit `9x9` oyuncak Match-3 simülatörüdür (özel şeker, engel, delik, bölüm hedefi, görüntü işleme veya arayüz yoktur).
  - `dropCols` üstten düşen yeni taşları `random.randint(1, NCOLORS)` ile halüsine eder — **projemizde yasaktır**.
  - Kritik simülatör hataları:
    - `cascadeCoords` aynı anda oluşan birden çok eşleşmeden sadece en büyüğünü temizler.
    - `dropCols` bir sütundaki eşleşmeleri `[minRow, maxRow]` bitişik aralığı sanarak aradaki eşleşmemiş taşları da siler.
    - `actions()` yatay ve dikey hamle kontrollerinde `if` / `elif` kullandığı için aynı hücreden çıkan geçerli dikey hamleyi düşürür.
    - `maxCount` `xrange(1, NCOLORS)` kullandığı için 5. rengi atlar.
  - Python 2 sözdizimiyle yazılmıştır.

#### D) `mulliganaceous/CandyCrush` (Python 3 / Lua / Arşiv, 2017–Ağustos 2026)
- **İşe yarayanlar (En güncel referans):**
  - [extractor.py](file:///home/antigravity/cnpstar/candy/_ref_repos/CandyCrush/CCS_Scripts/db_extract/extractor.py) içindeki `ORDERNAMES` dizisi, oyunun güncel 2026 öğe taksonomisini eksiksiz belgeler:
    - 6 temel şeker: `Red`, `Blue`, `Yellow`, `Orange`, `Purple`, `Green`
    - Özel şekerler: `Wrapped`, `Striped`, `Color Bomb`, `Jelly Fish`
    - Özel + Özel kombolar: `S+S`, `S+W`, `S+C`, `C+C`, `W+C`, `W+W`
    - Güncel engeller/mekanikler: `Chocolate`, `Frosting`, `Liquorice Shell`, `Liquorice Swirl`, `Candy Bomb`, `Cake Bomb`, `Mystery Candy`, `Magic Mixer`, `Toffee Swirl`, `Dark Chocolate`, `Candy Cane Curl`, `Rainbow Twist`, `Candy Frog`, `Sugar Coat`, `Bubblegum Pop`, `Licorice Curl`, `Sour Skull`, `Bonbon Blitz`, `Jelly Jar`, `Candy Cobra`, `Wonderful Wrapper`, `Gumball`, `Mall-O-Matic`, `Citrus Chew`, `Colour Cluster`.
  - Aynı betikte `boardRows`/`boardCols` değişken boyut desteği (daha yeni `levels_batched.db` şeması için) ile bomba (`pepperCandyExplosionTurns`, `pepperCandyMax`, `pepperCandySpawn`) ve büyücü/karıştırıcı (`evilSpawner*`) parametreleri yer alır.
  - Salt-okunur incelenen örnek JSON dosyaları (`CCS_Scripts/json_extract/sample/`):
    - `configs_v1.208.json` (10.299 bölüm) — `boardRows`/`boardCols` anahtarları içermez, tüm `tileMap` dizileri `(9, 9)` boyutludur. Benzersiz `gameModeName` değerleri (12 adet): `ArenasScore`, `Classic moves`, `Drop down`, `Jelly Drop down`, `Jelly Order`, `Light up`, `Order`, `Order Drop Down`, `Rainbow Rapids`, `Rainbow Rapids Drop Down`, `Rainbow Rapids Jelly`, `Rainbow Rapids Order`.
    - `semi_group_levels_220909.162306Fri.json` (12.803 bölüm) — tüm `tileMap` dizileri `(9, 9)` boyutludur. Benzersiz `gameModeName` değerleri (10 adet): `Drop down`, `Jelly Drop down`, `Jelly Order`, `Light up`, `Order`, `Order Drop Down`, `Rainbow Rapids`, `Rainbow Rapids Drop Down`, `Rainbow Rapids Jelly`, `Rainbow Rapids Order`.
    - Her iki dosyada da çok katmanlı hücre kodlaması (`tileMap`) doğrudan doğrulanmıştır; örn. Episode 1 Level 1 (`Order`) ilk satırı:
      `['000', '000', '002005026057', '002060005026', '002059005026', '002060005026', '002005026057', '000', '000']` — her hücre 3 haneli katman kodlarının birleşimidir (bu gerçek yapı, `engine/` katmanındaki çok katmanlı `Cell` modelimizi doğrudan doğrulamaktadır).
- **Kullanılmayacak yönler:**
  - Bir çözücü, görüntü işleyici veya overlay aracı değildir; Fandom/Discord veri analiz ve arşiv deposudur.
  - Depodaki `.jar`, `.rar`, `.7z` çıkarıcıları ve ağ üzerinden King config indiren betikler **kesinlikle kullanılmayacak ve çalıştırılmayacaktır**. Uygulamamız hiçbir oyun dosyasına veya belleğe erişmez; tamamen ekran görüntüsüyle çalışır.

---

## 3. Candy Crush Saga Güncel Mekanik ve Kural Tablosu

> [!IMPORTANT]
> Aşağıdaki kurallar `mulliganaceous/CandyCrush` (Ağustos 2026) taksonomisi ve standart Candy Crush Saga oyun mekaniklerine dayanır. `wiki_export/` (Markdown + `images/`) sağlandığında her satır ve görsel ikon sınıfı birebir doğrulanacaktır.

### 3.1 6 Temel Şeker (Renk + Şekil Ayırt Edici İpuçları)

| Kod | Renk (TR / EN) | Karakteristik Şekil | Görsel Sınıflandırma Notu (`Lab`/`HSV` + Şekil) |
| :--- | :--- | :--- | :--- |
| `BLUE` | Mavi (`Blue`) | Küresel / Lollipop başı | Yüksek negatif `b*`, düşük `a*`, dairesel kontur |
| `GREEN` | Yeşil (`Green`) | Yuvarlatılmış kare / dikdörtgen | Güçlü negatif `a*`, köşeli-dikdörtgen siluet |
| `ORANGE` | Turuncu (`Orange`) | Oval / eşkenar baklava (`Lozenge`) | Pozitif `a*` + pozitif `b*`, yatay oval oran |
| `PURPLE` | Mor (`Purple`) | Küp / küme (`Cluster`) | Pozitif `a*` + negatif `b*`, kompakt kare-yuvarlak küme |
| `RED` | Kırmızı (`Red`) | Fasulye (`Jelly Bean`) | En yüksek pozitif `a*`, kavisli asimetrik siluet |
| `YELLOW` | Sarı (`Yellow`) | Damla (`Lemon Drop`) | En yüksek `L*` ve pozitif `b*`, sivri damla ucu |

*(Ek: Renksiz / Bilinmeyen durumlar için `NONE` ve simülasyonda tahta dışından gelen taşlar için `UNKNOWN`.)*

### 3.2 Özel Şekerler ve Oluşum Kuralları

| Özel Şeker | Oluşum Koşulu | Etki Alanı | Öncelik Sırası |
| :--- | :--- | :--- | :--- |
| **Renk Bombası (`COLOR_BOMB`)** | Yatay veya dikey **düz 5+** aynı renk | Takas edildiği rengin tahtadaki tüm şekerlerini temizler | 1 (En yüksek) |
| **Paketli (`WRAPPED`)** | **T veya L şekli** (kesişen yatay ≥3 ve dikey ≥3, toplam ≥5 taş) | İlk patlamada **3×3**, düşüp yerleştikten sonra ikinci patlamada tekrar **3×3** alan vurur | 2 |
| **Yatay Çizgili (`STRIPED_H`)** | **4'lü eşleşme** — yatay takas sonucu (veya şelalede varsayılan/yön kuralı) | Bulunduğu **tam satırı** (engellerin ışın durdurma kuralına kadar) temizler | 3 |
| **Dikey Çizgili (`STRIPED_V`)** | **4'lü eşleşme** — dikey takas sonucu | Bulunduğu **tam sütunu** (engellerin ışın durdurma kuralına kadar) temizler | 3 |
| **Jöle Balığı (`JELLY_FISH`)** | Modern sürümlerde **2×2 kare** eşleşme veya hazır bölüm öğesi *(wiki_export doğrulaması bekliyor)* | Kendine komşu 4 hücreyi vurup rastgele 1 hedefe/jöleye yönelerek tek hücre patlatır | 4 *(opsiyonel)* |

*Not — Takas sonrası oluşum konumu:* Kullanıcı takas ettiyse özel şeker takas edilen iki hücreden eşleşmeye katılan konumda oluşur. Şelale (cascade) sonucu düşen taşlarda eşleşmenin kesişim veya merkez hücresine yerleştirilir.

### 3.3 Özel + Özel Kombo Matrisi

İki özel şekerin yan yana takas edilmesi eşleşme (3'lü renk) gerektirmez; her zaman yasal hamledir (ikisi de kilitli değilse):

| Kombo | `mulliganaceous` Kodu | Simüle Edilen Etki Alanı | Katman Hasarı / Özel Not |
| :--- | :--- | :--- | :--- |
| **Çizgili + Çizgili** | `S+S` | Takas noktasından **1 tam satır + 1 tam sütun** (+) | 1 hasar/hücre (meyankökü girdabı ışını durdurur) |
| **Çizgili + Paketli** | `S+W` | Takas noktasından **3 tam satır + 3 tam sütun** dev artı | Hücre başına 1 ışın hasarı (tahta kenarı sınırlandırır) |
| **Paketli + Paketli** | `W+W` | Takas merkezli **5×5** alan | **Çift patlama** — her hücreye 2 kez katman hasarı |
| **Renk Bombası + Normal** | — | Tahtadaki o renkten **tüm** şekerleri temizler | O şekerlerin altındaki jöle ve yanındaki engeller hasar alır |
| **Renk Bombası + Çizgili** | `S+C` | O renkten tüm şekerleri rastgele H/V çizgiliye çevirip sırayla patlatır | Simülatörde yön rastgeleliğini halüsine etmeden **beklenen satır/sütun kapsama skoru** hesaplanır |
| **Renk Bombası + Paketli** | `W+C` | O renkten tüm şekerleri paketliye çevirip **çift patlatır** | Çok yüksek jöle ve engel kırma değeri (2× alan etkisi) |
| **Renk Bombası + Renk Bombası** | `C+C` | **Tüm tahtayı** (tüm aktif hücreleri) temizler | Her hücreye 1 katman hasar, bomba imhası dahil maksimum temizleme |
| **Balık + Normal / Özel** | — | `Balık+Çizgili` / `Balık+Paketli`: hedefte ilgili özeli patlatır; `Balık+Renk Bombası`: renkten balıklara dönüşür; `Balık+Balık`: 3 balık | Hedef seçimi olasılıksal olduğundan `solver/` içinde beklenen hedef değeri olarak modellenir *(wiki_export doğrulaması bekliyor)* |

### 3.4 Çok Katmanlı Hücre ve Engel (Blocker) Kural Tablosu

| Öğe / Engel | Katman | Katman Sayısı | Takas Edilir mi? | Düşer mi? | Bitişik Eşleşmeden Hasar Alır mı? | Çizgili Işını Durdurur mu? | Özel Davranış |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Delik / Boşluk (`HOLE`)** | Izgara Dışı | — | Hayır | — | — | Hayır (içinden geçer) | Düzensiz tahta şekillerini tanımlar; taş geçemez/duramaz |
| **Jöle (`JELLY`)** | Arka Plan | 1–2 (tek/çift) | Alt katmandır | Hayır | Hayır (üstünde eşleşme/patlama gerekir) | Hayır | Üstündeki şeker temizlenince veya özel/ışın vurunca 1 katman düşer |
| **Krema / Buzlanma (`FROSTING`)** | İçerik | 1–5 | Hayır | Hayır | Evet (1 katman) | Evet (1 katman kırılıp ışın durur) | Tüm katmanlar kırılana kadar hücre taş tutmaz |
| **Çikolata (`CHOCOLATE`)** | İçerik | 1 | Hayır | Hayır | Evet | Evet | O tur çikolata kırılmazsa komşu 1 şekere yayılır (öncelikli tehdit) |
| **Koyu Çikolata (`DARK_CHOCOLATE`)** | İçerik | 1–2 | Hayır | Hayır | Evet | Evet | Çikolatadan farklı olarak çok katmanlı olabilir; kırılmazsa yayılır |
| **Meyankökü Girdabı (`LICORICE_SWIRL`)** | İçerik | 1 | Evet | Evet | Evet | **Evet (soğurur)** | Çizgili ışınını yutar ve sadece kendisi kırılır; arkasını korur |
| **Meyankökü Kilidi (`LICORICE_LOCK`)** | Üst Kilit | 1 | **Hayır** | **Hayır** | Sadece kendi eşleşmesi/özel vurmasıyla | Hayır (kilit kırılır, şeker kalır) | Şekeri olduğu yere kilitler; kırıldığında şeker serbest kalır |
| **Şeker Bombası (`CANDY_BOMB`)** | İçerik + Sayaç | 1 (sayaç `N`) | Evet | Evet | Renk eşleşmesi / özel ile | Hayır | Her hamlede sayaç `1` azalır; **`0` olursa oyun kaybedilir** |
| **Malzeme (`INGREDIENT`)** | İçerik | — | Evet | Evet | Eşleşmez/yok olmaz | Hayır | En alttaki yeşil ok çıkış satırına ulaştığında toplanır |
| **Şeker Kaplaması (`SUGAR_COAT`)** | Üst Kilit | 1–3 | Hayır | Hayır | Hayır (özel/kendi rengiyle aşamalı) | Kısmi (katman düşer) | Modern sürümlerde şekeri saran katmanlı kabuk *(genişletme)* |
| **Kek Bombası (`CAKE_BOMB`)** | Çoklu (2×2) | 8 dilim | Hayır | Hayır | Evet | Evet | 8 dilim bitince tüm tahtaya 1 katman hasar verir *(genişletme)* |
| **Sihirli Karıştırıcı (`MAGIC_MIXER`)** | İçerik | 5 (vuruş) | Hayır | Hayır | Evet | Evet | Belirli aralıklarla tahtaya engel/bomba üretir *(genişletme)* |
| **Toffee Swirl / Rainbow Twist / Bubblegum Pop** | İçerik / Çoklu | Değişken | Hayır | Toffee: Evet | Modele göre | Evet | `wiki_export/` sonrası faz 2 desteği eklenecek |

*(Çekirdek MVP'de `vision/` + `engine/` ilk fazda: 6 temel şeker, tüm çekirdek özel şekerler, Delik, Jöle 1–2, Krema 1–5, Çikolata, Meyankökü Girdap & Kilit, Bomba, Malzeme ve Balık temel desteği; ileri/nadir engeller `Cell.blocker` enum genişletmesiyle kolayca eklenebilir.)*

### 3.5 Bölüm Türleri (Level Types) ve Strateji Eşlemesi

`mulliganaceous/CandyCrush` JSON örneklerinden doğrulanan güncel `gameModeName` değerlerinin strateji profillerimize eşlemesi:

| Bölüm Modu (`gameModeName`) | Kontrol Paneli Profili | Stratejik Öncelik |
| :--- | :--- | :--- |
| `Light up` | **Jöle Temizleme** | Köşe ve alt satırdaki zor/çift katmanlı jöleler + özel kombo |
| `Drop down` | **Malzeme İndirme** | Malzemenin altındaki sütunu açan dikey çizgili ve engel kırma hamleleri |
| `Order` | **Şeker Siparişi** | İstenen renk veya özel şeker / kombo (`S+S`, `S+W`, `W+C` vb.) üretimi |
| `Jelly Drop down` / `Jelly Order` / `Order Drop Down` | **Karma / Hedef Odaklı** | Kullanıcı seçimi birincil hedef + diğer alt hedeflere dengeli katkı |
| `Rainbow Rapids` ve varyantları | **Engel / Hat Açma** | Yol üzerindeki engelleri (krema, çikolata, girdap) en hızlı temizleme |
| `Classic moves` / `ArenasScore` | **Skor / Genel Mod** | Özel şeker üretimi, kombo birleştirme ve alt satır şelale potansiyeli |

---

## 4. Hedef Uygulama Mimarisi (Aşama 2 Tasarımı)

Uygulama; **hile, bellek okuma, DLL enjeksiyonu veya otomatik tıklama içermeyen**, tamamen yerel, düşük CPU/RAM tüketimli ve modüler bir Python masaüstü karar destek aracı olarak tasarlanmıştır.

### 4.1 Proje Dizin Yapısı

```text
candy/
├── .gitignore
├── ARCHITECTURE_AND_ANALYSIS.md
├── requirements.txt
├── app.py                        # Ana döngü, durum makinesi, performans kilidi
├── vision/
│   ├── __init__.py
│   ├── capture.py                # mss ile ROI / pencere yakalama
│   ├── stability.py              # Histerezisli kare-fark (animasyon) kapısı
│   ├── grid.py                   # Esnek ızgara ve delik/boşluk tespiti
│   ├── classifier.py             # 3 katmanlı hibrit hücre sınıflandırıcı
│   └── calibration.py            # Tek tık canlı şablon (template) güncelleme
├── engine/
│   ├── __init__.py
│   ├── models.py                 # Cell, BoardState, Move, MatchResult, LevelGoal
│   ├── rules.py                  # Yasal hamleler, eşleşme & özel şeker oluşumu
│   ├── combos.py                 # Özel + Özel kombo etki matrisi
│   └── simulator.py              # Hasar, jöle, yerçekimi, UNKNOWN, şelale döngüsü
├── solver/
│   ├── __init__.py
│   ├── strategies.py             # Bölüm hedefine göre normalize ağırlık profilleri
│   ├── evaluator.py              # Alt skor bileşenleri, acil bomba, kombo koruma
│   ├── search.py                 # 2-3 ply Beam Search (<150 ms bütçe)
│   └── explainer.py              # Kısa Türkçe taktik açıklama üreticisi
├── ui/
│   ├── __init__.py
│   ├── overlay.py                # Windows click-through şeffaf vektör katmanı
│   ├── control_panel.py          # Kompakt kontrol paneli (hedef, ROI, kısayol)
│   ├── board_preview.py          # Tıklanabilir canlı "Algılanan Tahta" önizlemesi
│   └── hotkeys.py                # Global kısayollar (F8 / F9 / F10)
├── assets/
│   ├── templates/                # wiki_export/images/ normalize edilmiş ikonlar
│   └── user_templates/           # Canlı kalibrasyonla kaydedilen kullanıcı şablonları
└── tests/
    ├── test_engine_matches.py
    ├── test_engine_combos.py
    ├── test_engine_blockers.py
    ├── test_solver_search.py
    └── test_vision_pipeline.py
```

### 4.2 Sistem Akış Diyagramı

```mermaid
flowchart LR
    A["Oyun Penceresi / ROI (mss)"] --> B["Stabilite Kapısı (Frame-Diff Histerezis)"]
    B -->|"Animasyon var"| A
    B -->|"Tahta sabit"| C["Esnek Izgara & Delik Tespiti"]
    C --> D["3 Katmanlı Hibrit Sınıflandırıcı"]
    D --> E{"Tahta Hash Değişti mi?"}
    E -->|"Hayır (Idle %0 CPU)"| A
    E -->|"Evet"| F["Fizik Motoru + 2-3 Ply Beam Search"]
    F --> G["Taktik Açıklayıcı (TR) & MoveRecommendation"]
    G --> H["Click-Through Şeffaf Overlay"]
    G --> I["Kontrol Paneli & Mini Tahta Önizleme"]
    I -->|"Tek Tık Kalibrasyon"| D
```

### 4.3 Teknoloji Yığını ve Düşük Kaynak Gerekçeleri

| Bileşen | Seçim | Neden? |
| :--- | :--- | :--- |
| Çalışma Zamanı | Python 3.10+ | Modüler, hızlı geliştirme, Windows uyumlu |
| Ekran Yakalama | `mss` | Win32 GDI/DX yakalama; `PIL.ImageGrab`'dan çok daha hızlı ve düşük CPU |
| Görüntü İşleme | `numpy` + `opencv-python` + `Pillow` | GPU/DL gerektirmez; Lab/HSV histogram, maskeli `TM_CCOEFF_NORMED` ve Sobel yön enerjisi milisaniyeler içinde çalışır |
| Overlay & Panel | `PySide6` | Windows'ta gerçek click-through (`WS_EX_LAYERED \| WS_EX_TRANSPARENT` + `Qt.WindowTransparentForInput`), titremesiz double-buffered vektör çizim ve tek kütüphanede modern panel |
| Kısayollar | `pynput` (veya Win32 `RegisterHotKey`) | Oyun penceresi odaktayken bile `F8` / `F9` / `F10` kısayollarını yakalar |
| Test | `pytest` | Hızlı, parametrik motor/çözücü/görüntü birim testleri |

**İlerideki otomatik hamle uyumluluğu (sözleşme ayrımı):**  
Şu an uygulama `execution_mode = "advisory_only"` modundadır ve hiçbir fare/klavye girdisi üretmez. Ancak `solver/` çıktısı temiz bir `MoveRecommendation` veri sözleşmesi (başlangıç/bitiş `(row, col)`, ekran piksel merkezleri, skor kırılımı, Türkçe açıklama, algılama güven skoru) döndürecek şekilde izole edilmiştir.

---

### 4.4 Alt Modül Teknik Tasarımı

#### 1) `vision/` — Görüntü Yakalama ve Dinamik Tahta Okuma
- **`capture.py`:** `mss` ile kullanıcının tek seferde sürükleyerek seçtiği tahta alanını (ROI) veya seçili pencereyi yakalar. Pencere taşınması durumunda ofset güncellemesini destekler.
- **`stability.py`:** `CCrush-Bot`'tan geliştirilmiş **histerezisli stabilite kapısı**: ROI `120×120` boyutuna küçültülüp Lab/gri uzaya çevrilir. Ardışık kareler arası ortalama mutlak fark `< threshold` şartı **arka arkaya 3 kare** sağlanırsa tahta `"STABLE"` kabul edilir; tek bir patlama/parlama karesi bile analizi engeller. Bu sayede overlay titremesi (flicker) önlenir.
- **`grid.py`:** Sabit `9×9` varsayımı yapmaz (`N×M` destekler). Hücre sınırlarını satır/sütun kenar projeksiyonu + otokorelasyon periyodu (veya kullanıcının seçtiği `satır × sütun` kalibrasyon desteği) ile çıkarır; düşük doygunluk/düz arka plan veya tahta çerçevesi dışındaki hücreleri `is_hole = True` (delik) olarak işaretler (`CandyCrushSolver`'ın delik hizalama fikrinden daha deterministik bir projeksiyon yaklaşımı).
- **`classifier.py`:** 3 katmanlı hibrit sınıflandırıcı (*asla min-max normalize edilmemiş* `TM_CCOEFF_NORMED` + renk + yön enerjisi):
  1. **Arka Plan Katmanı:** `is_hole` ve `jelly_layers` (0 / 1 / 2 — jöle parlaklık/doku/renk kontrast farkı).
  2. **İçerik Katmanı:**
     - Önce kullanıcı şablonları (`assets/user_templates/`), sonra `assets/templates/` ile maskeli şablon eşleme.
     - Temel renk sınıflandırmasında CIE `Lab` mesafesi + `HSV` ton histogramı (tema/parlaklık farkına dayanıklı).
     - **Çizgili H/V ayrımı:** Şeker içi maskede yatay/dikey Sobel gradyan enerjisi oranı (`|Gy|` baskınsa yatay çizgili, `|Gx|` baskınsa dikey çizgili).
     - **Paketli ayrımı:** Dış sargı/kare çerçeve yüksek frekans kenar enerjisi ve renk içi beyaz/parlak oran.
     - **Renk Bombası, Malzeme, Krema, Çikolata, Meyankökü Girdabı:** Düşük doygunluk/karakteristik koyu-açık doku ve şablon skoru.
  3. **Üst Kilit / Sayaç Katmanı:** Meyankökü kafes kilidi (hücre etrafında yüksek kontrast çapraz koyu şeritler), Bomba geri sayım sayısı (isteğe bağlı hafif rakam şablon eşleme).
- **`calibration.py`:** Güven skoru eşiğin altında kalan hücreler `board_preview.py` üzerinde sarı çerçeveyle işaretlenir. Kullanıcı o hücreye tıklayıp gerçek türünü seçtiğinde kırpılan hücre görüntüsü `assets/user_templates/` altına kaydedilir ve sınıflandırıcı yeniden başlatmaya gerek kalmadan güncellenir.

#### 2) `engine/` — Birebir Candy Crush Fizik ve Kombo Motoru
- **`models.py`:**
  - `Cell`: `is_hole`, `jelly_layers`, `candy_color` (`RED/BLUE/GREEN/YELLOW/ORANGE/PURPLE/NONE/UNKNOWN`), `special` (`NONE/STRIPED_H/STRIPED_V/WRAPPED/COLOR_BOMB/JELLY_FISH`), `blocker` (`NONE/FROSTING/CHOCOLATE/DARK_CHOCOLATE/LICORICE_SWIRL`), `blocker_layers`, `locked`, `bomb_timer`, `is_ingredient`.
  - `BoardState`: 2B `Cell` ızgarası, satır/sütun sayısı, `board_hash()` (değişiklik kilidi ve Beam Search tekilleştirme için hızlı deterministik imza).
- **`rules.py`:**
  - Sadece yasal komşu takasları üretir: delik, `FROSTING`/`CHOCOLATE` veya `locked` hücrelerle takas yasaktır.
  - Özel + Özel veya Renk Bombası + (kilitli olmayan herhangi bir normal/özel şeker) takasları eşleşme şartı aranmadan yasal sayılır.
  - Eşleşme gruplarını bağlantılı bileşenlerle bulur (aynı turda oluşan tüm yatay ve dikey ≥3'lü gruplar aynı anda işlenir — `candy-crush-rl`'deki tek-eşleşme hatası önlenir).
  - Deterministik özel şeker oluşum önceliği: `COLOR_BOMB (düz 5+) > WRAPPED (T/L kesişimi) > STRIPED (düz 4, takas eksenine göre)`.
- **`combos.py`:** Bölüm 3.3'teki tüm Özel + Özel etki alanlarını ve zincirleme özel tetiklemelerini (örn. çizgili ışınının başka bir paketliyi veya çizgiliyi tetiklemesini, döngü korumasıyla `visited` kümesi üzerinden) uygular.
- **`simulator.py`:**
  - Patlama hasarı: jöle katmanı düşer; patlayan hücreye 4-yönlü bitişik `FROSTING`/`CHOCOLATE`/`DARK_CHOCOLATE`/`LICORICE_SWIRL` engelleri 1 katman hasar alır.
  - Meyankökü girdabı çizgili ışınını soğurup arkasındaki hücreleri korur.
  - Paketli şekerin **çift patlama** fazını ve bomba sayacının hamle sonunda `1` azalmasını simüle eder.
  - **Halüsinasyonsuz Yerçekimi:** Mevcut taşlar aşağı düşer; sütun üstünde boşalan yeni hücrelere asla rastgele renk atanmaz, `UNKNOWN` yazılır. Şelale döngüsü sadece bilinen gerçek taşlar üzerinde devam eder.

#### 3) `solver/` — Stratejik Arama ve Açıklanabilir Skorlama
- **`search.py`:** 2–3 hamle ileriye bakan **Beam Search** (`beam_width = 14`, `depth = 2..3`, maksimum `<150 ms` zaman bütçesi).
  - Aynı `board_hash()` durumları tekilleştirilir.
  - `UNKNOWN` hücreler yeni eşleşme üretemez, dolayısıyla hayali şelale zincirleriyle skor şişirilmez.
  - Birinci hamlede 0 puan/patlama olsa bile 2. turda Renk Bombası veya Çizgili+Paketli kombosu kuran **kurulum (setup)** hamlelerini yakalar (yalnızca anlık puanı değil, sonraki turun yasal özel/kombo hamle sayısını değerlendirir).
- **`evaluator.py`:** Şişirilmiş sabit ağırlıklar (1000, 500000 gibi) yerine **`[0.0, 1.0]` normalize edilmiş** 5 şeffaf alt skor bileşeni:
  1. `goal_progress` — Jöle temizleme (köşe/çift katman bonuslu), malzeme altı sütun açma veya hedef şeker/sipariş katkısı.
  2. `special_combo` — Oluşturulan/tetiklenen özel şeker ve Özel+Özel kombo değeri.
  3. `cascade_potential` — Alt satır etkisi (`karan1149`'daki satır derinliği fikri) ve gerçekleşen bilinen şelale adımı.
  4. `blocker_damage` — Krema/çikolata/meyankökü kırılması ve çikolata yayılmasını durdurma.
  5. `setup_potential` — Bir sonraki turda oluşabilecek 4'lü/L/T/5'li potansiyeli, özel kombo yakınlığı ve hareketlilik (`numValidMoves`).
- **Acil Bomba Önceliği:** Tahtada `bomb_timer <= 3` (kritik) bomba varsa, o bombayı imha eden veya doğrudan tehdit eden hamleler ayrı bir acil durum katmanında öne alınır.
- **Kombo Koruma Kuralı:** Yan yana duran iki özel şeker varken onları birleştirmek yerine tekini boşa harcayan hamlelere açık ceza (`combo_waste_penalty`) uygulanır.
- **`strategies.py`:** Bölüm hedefine göre (Jöle / Malzeme / Sipariş / Engel-Çikolata / Genel) bu 5 normalize bileşenin dengeli toplam `1.0` ağırlık profillerini tanımlar.
- **`explainer.py`:** Skor bileşenlerinden doğrudan kısa Türkçe taktik açıklama üretir; örn.:  
  `"Öneri: (C5 ↔ C6) — Paketli şeker oluşturur + alttaki 2 jöleye vurur + şelale potansiyeli yüksek"`

#### 4) `ui/` — Titremesiz Şeffaf Overlay ve Kontrol Paneli
- **`overlay.py`:** Oyun penceresi/ROI üzerinde duran, fare tıklamalarını tamamen oyuna geçiren şeffaf `PySide6` penceresi (`Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput`, Windows'ta Win32 `WS_EX_LAYERED | WS_EX_TRANSPARENT` desteği).
  - `#1` en iyi hamle: parlak ok + iki hücre çerçeve vurgusu + alt/üst bantta tek satır Türkçe taktik açıklama.
  - `#2` ve `#3` alternatif hamleler: açılıp kapatılabilen daha ince, yarı saydam oklar.
  - Sadece öneri değiştiğinde yeniden çizilir (0 flicker).
- **`control_panel.py`:** Kompakt kontrol paneli — ROI/Alan Seç ve Izgara Kalibre Et butonları, Bölüm Hedefi seçici, alternatif ok anahtarı, durum/güven göstergesi.
- **`board_preview.py`:** Algılanan matrisin canlı mini görselleştirmesi; düşük güvenli hücreleri vurgular ve tıklanarak tek tık şablon kalibrasyonu başlatır.
- **`hotkeys.py`:** Global kısayollar — `F8` (Analizi Duraklat/Devam Et), `F9` (Manuel Tek Seferlik Analiz), `F10` (Overlay Göster/Gizle).
- **Performans Kilidi:** Tahta sabit olsa bile `board_hash()` değişmediği sürece `solver/` tekrar çağrılmaz (boşta CPU kullanımı neredeyse `%0`).

---

## 5. Aşama 3 Doğrulama ve Test Planı

Kodlamaya geçildiğinde her modül sırayla ve izole biçimde doğrulanacaktır:

1. **Motor ve Çözücü Birim Testleri (`pytest`):**
   - `test_engine_matches.py`: 3'lü, 4'lü (yatay/dikey takas yönüne göre H/V çizgili), L/T (Paketli), düz 5'li (Renk Bombası), eşzamanlı çoklu eşleşme testleri.
   - `test_engine_combos.py`: `S+S`, `S+W`, `W+W` (çift hasar), `C+Normal`, `C+S`, `C+W`, `C+C` ve zincirleme özel tetikleme testleri.
   - `test_engine_blockers.py`: Jöle 1–2 katman, krema bitişik hasarı, çikolata yayılma kuralı, meyankökü girdabının ışın soğurması, kilitli hücre yasağı, bomba sayacı ve `UNKNOWN` halüsinasyonsuz yerçekimi testi.
   - `test_solver_search.py`: 2 hamlelik kurulum (setup) tespiti, acil bomba imhası, kombo koruma kuralı, bölüm hedefine göre farklı hamle seçimi ve `<150 ms` performans sınırı testi.
2. **Görüntü İşleme Doğrulaması (`vision/`):**
   - `wiki_export/images/` ikonları ve gerçek Candy Crush ekran görüntüleri (gerekirse `_ref_repos/CandyCrushSolver/app/src/test/res/` içindeki örnekler + kullanıcının Windows masaüstü ekran görüntüsü) üzerinde ızgara hizalama, delik tespiti ve sınıflandırma doğruluk matrisi çıktısı.
   - Stabilite kapısı (art arda hareketli ve sabit kare simülasyonu) ve canlı kalibrasyon round-trip testi.
3. **Uçtan Uca Entegrasyon ve Windows Paketleme:**
   - Linux ortamda headless testler (`QT_QPA_PLATFORM=offscreen` ile bileşen başlatma ve sinyal akışı).
   - Windows hedef masaüstü doğrulama kontrol listesi (`mss`, Win32 click-through, `F8`/`F9`/`F10`, düşük CPU ölçümü).

---

## 6. Aşama 2'ye Geçmeden Önce Onay ve Girdiler

1. **`wiki_export/` Verileri:** Fandom Cloudflare engeli nedeniyle bu ortamdan çekilemeyen `wiki_export/` klasörünü (özellikle `images/` ikonları ve `.md` dosyalarını) yerel ortamda çalıştırıp `cnpstar/candy` reposuna push etmeniz veya buraya yüklemeniz `vision/` şablonlarını ve kural tablosunu %100 doğrulamamızı sağlayacaktır. *(İsterseniz önce `engine/` + `solver/` çekirdeğiyle başlayıp şablonlar gelince `vision/` kalibrasyonunu bağlayabiliriz.)*
2. **Mimari Onayı:** Yukarıdaki modül yapısı, teknoloji yığını (`PySide6`, `OpenCV`, `mss`, `numpy`, `pytest`) ve 2–3 ply Beam Search + normalize skorlama tasarımı için onayınız beklenmektedir.
