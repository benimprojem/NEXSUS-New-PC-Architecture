# NEXSUS CPU — CodeFlow ve Çalışma Alanları Adlandırma Standardı

Durum: **yalnızca kanonik adlar**. Eski kimlikler aktif mimari belgelerde alias olarak tutulmaz.

## Adlandırma kuralı
Tek örnek varsa sonuna sayı eklenmez. Sayısal ek yalnızca bağımsız adreslenebilir birden fazla örnek olduğunda kullanılır.

## Kod yolu

| Tam ad | Simge | Görev |
|---|---|---|
| CodeFlow Manager (Kod Akış Yöneticisi) | CFM | OS görev/sayfa koordinasyonu ve güvenli sayfa yaşam döngüsü |
| Code Cache (Kod Önbelleği) | C0 | 64 KiB görev bazlı App RAM hazırlama/önbellekleme |
| Code Slots (Kod Yuvaları) | CS0–CS7 | Eşit, dinamik tahsisli sekiz adet 2 KiB yürütülebilir sayfa yuvası |
| Code Stream Transfer (Kod Akışı Aktarımı) | CST | Pasif yürütme bankasına aktarım |
| Execution Buffer (Yürütme Tamponu) | EB | CPU kod çalışma alanı; iki adet 2 KiB banka |
| Code-Flow Continue | CF_NEXT | Yalnızca yönetici metaverisi |
| Code-Flow End | CF_END | Yalnızca yönetici metaverisi |

## Çalışma alanları

| Tam ad | Simge | Kapasite | Amaç |
|---|---|---:|---|
| OS Workspace (OS Çalışma Alanı) | OW | 8 KiB | OS/kernel çalışma verisi ve kontrolü |
| Task Workspace (Görev Çalışma Alanı) | TW | 8 KiB | Aktif kullanıcı/görev yerel verisi |
| Context Pool (Bağlam Havuzu) | CP0–CP3 | 4 × 8 KiB | Korunan görev context görüntüleri; görev kimliği değil havuz girdileri |
| Exception Workspace (İstisna Çalışma Alanı) | XW | 8 KiB | Exception/interrupt giriş scratch alanı ve handler çalışma alanı |

Bunlar sahiplik, yetki, yaşam süresi ve save/restore kuralları farklı olan ayrı mantıksal kaynaklardır.

## Kanonik kod yolu

```text
App RAM → Code Cache (C0) → Code Slots (CS0–CS7)
        → Code Stream Transfer (CST) → Execution Buffer (EB)
        → Instruction Fetch / Decode / Execute
```

App RAM→C0, C0→CS ve CS→EB bağımsız kuyruklardır; geçerlilik, sahiplik ve backpressure koşullarıyla örtüşebilir. C0 hazırlama/önbellek alanıdır, doğrudan yürütülmez. EB CPU kod tamponudur; register/context görüntüsü tutmaz.

## Kaynak kuralları
- Tek Code Cache C0 olarak adlandırılır; singleton için sayı eklenmez.
- Sekiz Code Slot eşit ve dinamik tahsisli havuz kaynaklarıdır; CS0 varsayılan aktif yuva değildir.
- CP0–CP3 bağlam havuzu konumlarıdır; görev kimliği slot yerleşiminden bağımsızdır.
- Aktif mimari belgelerde yalnızca bu standarttaki adlar kullanılır. Eski tarihsel kayıtlar güncel terminolojiyi tanımlamaz.
