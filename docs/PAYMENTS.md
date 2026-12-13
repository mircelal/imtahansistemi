# Online ödəniş (Payriff · ePoint · Kapital Bank)

Şagird ödənişləri **saytda** (HTTPS redirect) aparılır — mobil IAP yoxdur, Apple/Google komissiyası ödənilmir.

| Provayder | Driver | Docs / API |
|-----------|--------|------------|
| Payriff | `payriff` | [docs.payriff.com](https://docs.payriff.com/) · V3 `/orders` — ətraflı: [PAYRIFF.md](./PAYRIFF.md) |
| ePoint | `epoint` | `https://epoint.az/api/1/request` · imza: `sha1(private+data+private)` |
| Kapital Bank | `kapital` | HPP `Order_SMS` · test `txpgtst` / prod `e-commerce.kapitalbank.az` |
| Mock | `mock` | Daxili test səhifəsi |
| Offline | `offline` | Yalnız kassa |

## .env

```env
# Mobil pay-link və PSP return URL üçün mütləq (PUBLIC_URL eyni məqsədlə aliasdır)
PUBLIC_APP_URL=https://bilik.sayt.cam
# PUBLIC_URL=https://bilik.sayt.cam

# Payriff
PAYRIFF_MERCHANT_ID=
PAYRIFF_SECRET_KEY=

# ePoint
EPOINT_PUBLIC_KEY=
EPOINT_PRIVATE_KEY=

# Kapital Bank
KAPITAL_USERNAME=
KAPITAL_PASSWORD=
KAPITAL_TEST_MODE=true
```

`PUBLIC_APP_URL` / `PUBLIC_URL` boş olanda backend CORS-dan **localhost olmayan** ilk origin seçir; yalnız localhost qalıbsa production-da xəta verir. Əks halda app `http://localhost:3000/biletle/...` aça bilər.

## Axın

1. Admin aktiv driver seçir (bir və ya bir neçə provayderi enable edir).
2. Şagird / qonaq `https://bilik.sayt.cam/biletle/{ticketId}` açır.
3. Backend aktiv driver ilə PSP-də sifariş yaradır → `checkout_url`.
4. İstifadəçi bank/PSP səhifəsində ödəyir.
5. Webhook və ya `/api/payments/intents/{id}/sync` statusu təsdiqləyir → bilet `confirmed`.

## Mobil tətbiq

`GET /api/student/tickets/{id}/pay-link` → `{PUBLIC_APP_URL}/biletle/{id}`.  
Tətbiq brauzeri açır; ödəniş tamamilə vebdədir. Admin → Ödəniş ayarlarında `web_checkout_base` bu ünvanı göstərməlidir.

## Webhook URL-ləri (merchant paneldə)

- Payriff: `https://bilik.sayt.cam/api/payments/webhook/payriff`
- ePoint: `https://bilik.sayt.cam/api/payments/webhook/epoint`
- Kapital: return/callback + `…/webhook/kapital` (status API ilə təsdiq)
