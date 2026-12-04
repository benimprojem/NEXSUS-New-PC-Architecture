# NEXSUS CPU — Mimari Akış ve İlerleme 001

**Amaç:** Komut akışı, veri erişimi, CPU yürütmesi, görev devri ve System Fabric ilişkisini tek görünümde toplamak; iş sırasını ve sorumlulukları kaydetmek. Ayrıntılı sözleşmelerdeki sayısal kurallar ilgili teknik belgelerde geçerlidir.

## 1. Sistem görünümü

```mermaid
flowchart LR
  subgraph CPU["CPU — doğrudan/native yollar"]
    APP["App RAM kontrolcüsü"] --> C0["Code Cache C0"] --> CS["Code Slots CS0–CS7"] --> CST["Code Stream Transfer"] --> EB["Execution Buffer EB"] --> FE["Fetch / Decode / Dispatch"] --> IQ["İş sınıfı kuyrukları"] --> EX["Yürütme birimleri"]
    EX <--> RF["Register bankaları + RAC"]
    EX <--> CACHE["L1 / L2 / L3 / L4"] <--> DR["Data RAM kontrolcüsü"]
  end
  subgraph FAB["System Fabric — düğüm trafiği"]
    NODES["GPU / NPU / FAPU / I/O düğümleri"] <--> FQ["Fabric yönlendirme + hedef kuyrukları"]
  end
  FQ <--> APP
  FQ <--> DR
  CPUCTRL["CPU görev koordinatörü"] -->|"adres/uzunluk/yetki içeren descriptor"| NODES
  NODES -->|"tamamlanma/durum bildirimi"| CPUCTRL
```

CPU komut ve veri istekleri RAM kontrolcülerine doğrudan/native CPU yollarından gider; System Fabric üzerinden geçmez. GPU ve diğer CPU dışı düğümler RAM'e Fabric üzerinden erişir. CPU görev metaverisini gönderir; kod/veri/sonuç yükünü CPU üzerinden taşımaz.

## 2. Komut ilerlemesi (App RAM → yürütme)
1. OS/CodeFlow Manager görev ve mantıksal kod sayfasını seçer.
2. App RAM kontrolcüsü CPU-native komut yolunu besler (64 B/cycle/core; sekiz çekirdekte 512 B/cycle).
3. Code Cache C0 görev odaklı kodu hazırlar; refill modeli 16 B/cycle/core.
4. Code Slots CS0–CS7 dinamik seçilen 2 KiB yürütülebilir sayfaları tutar.
5. Code Stream Transfer pasif EB bankasını doldurur.
6. Execution Buffer EB bir bankadan komut sağlarken diğer bankanın doldurulmasına izin verir.
7. Fetch/decode/dispatch backend'i besler; issue kuyrukları uygun işlemleri seçer.
8. Yürütme birimleri operandları register/RAC yollarından alır ve sonuçları register writeback üzerinden yayımlar.

Ön uç aşamaları örtüşebilir. Her aşamanın hızı ayrı sözleşmedir; upstream hız downstream darboğazını ortadan kaldırmaz.

## 3. Veri ilerlemesi (Data RAM ↔ yürütme)
1. CPU load/store adres üretimi ve yetki kontrolleri Data RAM/cache isteğini oluşturur.
2. CPU-native Data RAM yolu 64 B/cycle/core sağlar; sekiz çekirdek toplam 512 B/cycle.
3. L1/L2/L3/L4 paylaşımı sekiz çekirdek başına sabit 8/4/2/1 örnek organizasyonunu izler.
4. LOAD/STORE kabulü, cache fill, banka arbitrajı ve geniş erişim birleştirme kendi kuyrukları ve rezervasyonlarıyla ilerler.
5. LOAD sonuçları DA/register/RAC yollarına gelir; STORE ve transfer işlemleri Data RAM kontrolcüsüne yazar.
6. App RAM ve Data RAM ayrı sistemlerdir ve paralel ilerleyebilir.

## 4. System Fabric ve düğüm görev akışı

```mermaid
sequenceDiagram
  participant CPU as CPU görev koordinatörü
  participant RAM as App/Data RAM kontrolcüleri
  participant FAB as System Fabric
  participant NODE as GPU / diğer düğüm
  CPU->>NODE: görev descriptor (adresler, uzunluklar, yetkiler, çıktı)
  NODE->>FAB: kod/girdi okuma isteği
  FAB->>RAM: doğru RAM kontrolcüsüne yönlendir
  RAM-->>FAB: kod/girdi yükü
  FAB-->>NODE: yükü hedefe teslim et
  NODE->>FAB: çıktı yazma isteği
  FAB->>RAM: Data RAM'e yönlendir
  RAM-->>FAB: yazma tamamlandı
  FAB-->>NODE: yazma tamamlanma bilgisi
  NODE-->>CPU: görev durum/tamamlanma bildirimi
```

Minimum Fabric hizmeti: **aynı anda 128 B/cycle okuma + 128 B/cycle yazma**; iki yön ayrı kapasitelerdir. Birden fazla düğüm aynı hizmet penceresinde veri almalıdır. 8×64-bit banka grubu yalnızca 64 B/cycle sağlar; RAM kontrolcüleri yeterli paralel kaynak sunmalıdır. CPU-native bant genişliği Fabric için azaltılmaz.

## 5. Temel değerler ve doğrulama

| Alt sistem | Temel değer | Durum |
|---|---|---|
| CPU | 8 çekirdek | Sabit karşılaştırma temeli |
| CPU-native App/Data RAM | Her biri 64 B/cycle/core | T002/T014 mevcut model kapsamıyla geçerli; fiziksel eşzamanlı hizmet uzlaştırması açık |
| Banka grubu | 8×64-bit = 64 B/cycle/grup | Aday; Fabric kapasitesinin tamamı değil |
| Fabric saati | CPU'nun 2 katı | Oran sabit; hat/protokol açık |
| Fabric hizmeti | Aynı anda 128 B/cycle okuma + yazma | T020/T021 doğrulaması planlı |
| CodeFlow | C0 64 KiB; CS 8×2 KiB; EB 2×2 KiB | T003/T013 geçerli |
| Cache | 8×L1 / 4×L2 / 2×L3 / 1×L4 | T005 geçerli; port/gecikme/coherence açık |
| Yürütme | ALU8, Logic8, Compare8, FP64×6, FMA×4, VEC×2, ME512×1 | T006 geçerli |
| Register | RA/FA/DA 32×64-bit; MA 32×256-bit; RAC 80R/64W | T007/T015–T019 geçerli; fiziksel alt-banka varsayılanı seçilmedi |

## 6. İş alanları ve görev sahipliği

| İş alanı | Sorumlu rol | Çıktı/geçiş koşulu |
|---|---|---|
| Mimari kararlar | Mimari koordinatör | Karar kaydı ve ayrıntılı sözleşmeler; aktif ad çelişkisi yok |
| Simülatör/model | Uygulama mühendisi | Deterministik hizmet modeli ve ölçüm; fiziksel doğrulama iddiası yok |
| Test | Test mühendisi | Kalıcı NEX-T numarası, invariantlar, CI bağlantısı ve tekrar üretilebilir çıktı |
| Bağımsız inceleme | Denetçi | Dosya/bölüm, önem derecesi ve tekrarlanabilir örnek içeren hata listesi |
| Entegrasyon | Entegrasyon sorumlusu | CPU-native/Fabric eşzamanlılığı, App/Data bağımsızlığı, adalet ve backpressure |
| Benchmark/rapor | Benchmark sorumlusu | Temel testler VALID olduktan sonra; tek commit üzerinden karşılaştırma |

Her görev: **spec → uygulama → bağımsız test → bağımsız denetim → düzeltme → tam CI → durum/rapor güncelleme**. Paralel görevler koordinatör izni olmadan aynı dosyayı değiştirmez.

## 7. Sıralı plan
1. CI ve mimari kayıtlar: önceki kontrol noktası CI #558 başarılı; bu güncelleme hizmet sözleşmesi ve genel görünümü düzenliyor.
2. RAM bağlantısı ve fiziksel kapasite: aktif; 64 B/cycle/core native yollarını fiziksel kontrolcü hizmetiyle uzlaştır.
3. Fiziksel register topolojisi: tamamlanan alt-banka sweep'inden adayları çıkar; kanıt olmadan varsayılan seçme.
4. Cache/workspace timing ve portlar: hizmet, gecikme, port ve workspace sözleşmelerini tamamla.
5. System Fabric entegrasyonu: aynı anda 128 B/cycle okuma + yazma, çoklu düğüm dağıtımı, descriptor, görünürlük, adalet ve yerel çakışmaları doğrula.
6. Tam mimari benchmark: yalnızca 1–5 tamamlandıktan sonra; raporu tek doğrulanmış revizyondan üret.

## 8. Durum kuralları
FIXED mimari karardır; silikon doğrulaması değildir. VALID ilgili testin kayıtlı commit'te geçtiğini gösterir. OPEN uygulama/ölçüm/protokolün tamamlanmadığını gösterir. T020/T021 CI geçmeden VALID yapılmaz.
