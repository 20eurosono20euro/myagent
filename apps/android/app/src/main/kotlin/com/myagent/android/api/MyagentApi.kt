package com.myagent.android.api

/**
 * Client del backend mYagent usato dall'onboarding.
 *
 * Scelta: **funzioni `suspend`** (non `Flow`). Le operazioni di pairing e
 * health sono richieste singole con una risposta; il chiamante (ViewModel)
 * decide quando partire, mostra lo stato "in corso" e applica il risultato.
 * `Flow` sarebbe utile per stream (SSE `/events`, polling continuo) che qui non
 * esistono; per claim/cancel manuali non serve un canale caldo. Le funzioni
 * non lanciano eccezioni di rete/HTTP: restituiscono sempre [ApiResult] salvo
 * cancellazione della coroutine.
 *
 * Endpoint reali (contratto `docs/api/contract.md` §2-3 e
 * `services/myagentd/myagentd/api/routers/auth.py`, prefisso `/api/v1`):
 * - `GET  /health` (pubblico)
 * - `POST /auth/pairing/complete` (pubblico + codice, `Idempotency-Key` obbligatoria)
 * - `POST /auth/pairings/{pairing_id}/claim` (pubblico + codice/nonce, `Idempotency-Key` obbligatoria)
 * - `POST /auth/pairings/{pairing_id}/cancel` (admin o dispositivo con code+nonce, `Idempotency-Key` opzionale)
 * - `POST /auth/refresh` (refresh token, `Idempotency-Key` opzionale)
 *
 * `pairingId` è il `pair_…` contenuto nel QR di `POST /auth/pairing/start`:
 * senza di esso il backend non può risolvere `complete`/`claim`. Il nome del
 * dispositivo viaggia in `complete` (`device.name`), non in `claim`.
 *
 * Nessun metodo logga corpo o header; i DTO redigono token, codice e nonce in
 * `toString`. L'`Authorization: Bearer` non viene inviato su questi endpoint
 * pubblici; il layer non gestisce ancora sessioni autenticate.
 */
interface MyagentApi {
    /** `GET /api/v1/health` senza autenticazione. */
    suspend fun health(): ApiResult<HealthResponse>

    /**
     * `POST /api/v1/auth/pairing/complete` con `Idempotency-Key`.
     *
     * Restituisce `status = pending_confirmation` (nessun token, serve la
     * conferma admin e poi `claim`) oppure `status = paired` con i token solo
     * se l'admin ha avviato il pairing con `require_confirmation=false`.
     *
     * @param idempotencyKey stabile per lo stesso body/attempt: un retry dopo
     *   errore di rete deve riusare la stessa chiave.
     */
    suspend fun pairingComplete(
        pairingId: String,
        code: String,
        deviceName: String,
        platform: String,
        appVersion: String,
        clientNonce: String,
        idempotencyKey: String,
    ): ApiResult<PairingCompleteResultDto>

    /**
     * `POST /api/v1/auth/pairings/{pairing_id}/claim` con `Idempotency-Key`.
     *
     * Va chiamato con lo stesso `code` e `clientNonce` di `complete`, dopo la
     * conferma admin (`POST /auth/pairings/{pairing_id}/confirm`). Senza
     * conferma il server risponde `409 pairing_not_confirmed`.
     */
    suspend fun pairingClaim(
        pairingId: String,
        code: String,
        clientNonce: String,
        idempotencyKey: String,
    ): ApiResult<AuthTokensDto>

    /**
     * `POST /api/v1/auth/pairings/{pairing_id}/cancel` (204, nessun body).
     * Il dispositivo richiedente si annulla con `code` e `clientNonce`.
     */
    suspend fun pairingCancel(
        pairingId: String,
        code: String?,
        clientNonce: String?,
        idempotencyKey: String? = null,
    ): ApiResult<Unit>

    /** `POST /api/v1/auth/refresh` (rotazione monouso). */
    suspend fun refresh(
        refreshToken: String,
        idempotencyKey: String? = null,
    ): ApiResult<AuthTokensDto>

    /** Rilascia le risorse del client (engine HTTP). Implementazione no-op per i fake. */
    fun close() {}
}
