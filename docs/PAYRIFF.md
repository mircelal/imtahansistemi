# Payriff ödəniş inteqrasiyası

Rəsmi sənədlər: [https://docs.payriff.com/](https://docs.payriff.com/)

Bu layihədə Payriff **Gateway API V3** istifadə olunur (Acermotors/coo ilə eyni model).

## Nə edir?

1. Sistem `POST https://api.payriff.com/api/v3/orders` ilə sifariş yaradır.
2. Cavabdakı `paymentUrl`-ə istifadəçi yönləndirilir (hosted ödəniş səhifəsi).
3. Ödənişdən sonra istifadəçi `callbackUrl` (bizim sayt return URL) üzərinə qayıdır.
4. Server statusu `GET /api/v3/orders/{orderId}` ilə yoxlayır və bileti təsdiqləyir.

## Credential-lər (.env)

```env
PUBLIC_APP_URL=https://bilik.sayt.cam
PAYRIFF_MERCHANT_ID=ES1097656
PAYRIFF_SECRET_KEY=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
# İstəyə bağlı — default artıq V3-dür
# PAYRIFF_CHECKOUT_BASE=https://api.payriff.com/api/v3
```

Secret key Payriff Dashboard → Applications bölməsindən götürülür.  
`Authorization` header-ə birbaşa secret yazılır (Bearer yox).

## Create Order nümunəsi

```http
POST /api/v3/orders
Authorization: {SECRET_KEY}
Content-Type: application/json

{
  "amount": 10.50,
  "currency": "AZN",
  "language": "AZ",
  "description": "Ödəniş …",
  "callbackUrl": "https://bilik.sayt.cam/biletle/12?paid=1&intent=…",
  "cardSave": false,
  "operation": "PURCHASE",
  "metadata": { "intent_public_id": "…" }
}
```

Uğurlu cavab (`code: "00000"`):

- `payload.orderId` — sistemdə `PaymentIntent.external_id`
- `payload.paymentUrl` — yönləndirmə URL

## Webhook / sync

- Webhook: `POST /api/payments/webhook/payriff`
- Return səhifəsindən: `POST /api/payments/intents/{public_id}/sync`

Status xəritəsi: `PAID` / `APPROVED` → `paid`; `DECLINED` / `EXPIRED` → `failed`.

## Admin

Admin → Ayarlar → Ödəniş:

1. Payriff-i **enabled** edin (credential `.env`-də olmalıdır).
2. Aktiv driver olaraq **payriff** seçin.
3. Saxlayın.

Şagird ödənişi həmişə **sayt** üzərindən gedir (`/biletle/:id`) — mobil tətbiqdə IAP / Apple-Google faizi yoxdur.
