# api/phone

The phone door's two device routes, for a plain phone browser, inside the `api` package.

- `phoneDevice.ts`: `pairDevice(key)` (`POST /api/remote/pair`: redeems a `#pair=` key for the device token, shown once) and `requestLoginKey(deviceToken)` (`POST /api/remote/login-key`: a 60 s login key; a dead token throws `UnauthorizedError` without clearing a live login). The device token travels only in the `X-Console-Device` header, never in a URL.

Public API: `index.ts`; `api/index.ts` re-exports it.
