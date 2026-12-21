package com.myagent.android.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/**
 * Esito tipizzato di una chiamata API: nessuna eccezione di rete arriva al
 * chiamante, ogni fallimento viene tradotto in [ApiError].
 */
sealed interface ApiResult<out T> {
    data class Success<T>(val value: T) : ApiResult<T>
    data class Failure(val error: ApiError) : ApiResult<Nothing>
}

/**
 * Errori che il layer API può restituire.
 *
 * - [Problem]: risposta HTTP non 2xx in formato Problem Details (RFC 9457,
 *   `docs/api/contract.md` §1.2) con `code`, `detail`, `title`, `action`,
 *   `trace_id` e `Retry-After`. `code` è il codice applicativo stabile; un
 *   codice sconosciuto va mostrato come errore generico.
 * - [Network]: richiesta mai arrivata a una risposta HTTP (offline, timeout,
 *   TLS, cleartext bloccato dal network security config).
 * - [InvalidResponse]: risposta HTTP arrivata ma non interpretabile come il
 *   JSON atteso, oppure errore imprevisto del client.
 * - [InvalidConfiguration]: base URL rifiutata o client non costruibile.
 *   In pratica non dovrebbe accadere perché il ViewModel valida prima.
 */
sealed interface ApiError {
    data class Problem(
        val status: Int,
        val code: String? = null,
        val title: String? = null,
        val detail: String? = null,
        val action: String? = null,
        val traceId: String? = null,
        val retryAfterSeconds: Long? = null,
    ) : ApiError

    data class Network(val failure: NetworkFailure) : ApiError

    data class InvalidResponse(
        val status: Int? = null,
        val message: String? = null,
    ) : ApiError

    data class InvalidConfiguration(val message: String? = null) : ApiError
}

enum class NetworkFailure {
    /** Server non raggiungibile: DNS, connessione rifiutata, rete assente. */
    OFFLINE,
    TIMEOUT,
    TLS,
    /** Il traffico in chiaro è stato bloccato dal network security config. */
    CLEARTEXT_BLOCKED,
    UNKNOWN,
}

/** `GET /api/v1/health` (contratto §2, OpenAPI `HealthResponse`). */
@Serializable
data class HealthResponse(
    val status: String,
    val version: String,
    @SerialName("api_version") val apiVersion: String,
    @SerialName("uptime_s") val uptimeSeconds: Long = 0,
)

/** Dati del dispositivo presentati in `complete` (OpenAPI `DeviceRegistration`). */
@Serializable
data class DeviceRegistrationDto(
    val name: String,
    val platform: String,
    @SerialName("app_version") val appVersion: String,
)

/**
 * Body di `POST /api/v1/auth/pairing/complete`.
 * `toString` redige codice e `client_nonce`: non devono finire in log.
 */
@Serializable
data class PairingCompleteRequestDto(
    @SerialName("pairing_id") val pairingId: String,
    val code: String,
    val device: DeviceRegistrationDto,
    @SerialName("client_nonce") val clientNonce: String,
) {
    override fun toString(): String =
        "PairingCompleteRequestDto(pairingId=$pairingId, device=$device, code=<redacted>, clientNonce=<redacted>)"
}

/**
 * Risposta di `POST /api/v1/auth/pairing/complete` (OpenAPI
 * `PairingCompleteResult`). Con `status = pending_confirmation` i campi token
 * sono assenti/null: nessuna credenziale è stata emessa. `toString` redige i
 * token.
 */
@Serializable
data class PairingCompleteResultDto(
    val status: String,
    @SerialName("pairing_id") val pairingId: String,
    @SerialName("expires_at") val expiresAt: String,
    @SerialName("device_id") val deviceId: String? = null,
    @SerialName("access_token") val accessToken: String? = null,
    @SerialName("refresh_token") val refreshToken: String? = null,
    @SerialName("token_type") val tokenType: String? = null,
    @SerialName("expires_in") val expiresIn: Long? = null,
) {
    /** True solo quando il server ha davvero emesso una coppia di token completa. */
    val hasCompleteTokens: Boolean
        get() = status == "paired" &&
            !deviceId.isNullOrBlank() &&
            !accessToken.isNullOrBlank() &&
            !refreshToken.isNullOrBlank() &&
            !tokenType.isNullOrBlank() &&
            expiresIn != null

    override fun toString(): String =
        "PairingCompleteResultDto(status=$status, pairingId=$pairingId, expiresAt=$expiresAt, " +
            "deviceId=$deviceId, accessToken=<redacted>, refreshToken=<redacted>, " +
            "tokenType=$tokenType, expiresIn=$expiresIn)"
}

/** Body di `POST /api/v1/auth/pairings/{pairing_id}/claim`. `toString` redige i segreti. */
@Serializable
data class PairingClaimRequestDto(
    val code: String,
    @SerialName("client_nonce") val clientNonce: String,
) {
    override fun toString(): String =
        "PairingClaimRequestDto(code=<redacted>, clientNonce=<redacted>)"
}

/** Body opzionale di `POST /api/v1/auth/pairings/{pairing_id}/cancel`. */
@Serializable
data class PairingCancelRequestDto(
    val code: String? = null,
    @SerialName("client_nonce") val clientNonce: String? = null,
) {
    override fun toString(): String =
        "PairingCancelRequestDto(code=<redacted>, clientNonce=<redacted>)"
}

/** Body di `POST /api/v1/auth/refresh`. `toString` redige il refresh token. */
@Serializable
data class RefreshRequestDto(
    @SerialName("refresh_token") val refreshToken: String,
) {
    override fun toString(): String = "RefreshRequestDto(refreshToken=<redacted>)"
}

/**
 * Coppia di token di sessione (OpenAPI `AuthTokens`): access token opaco a
 * breve scadenza, refresh token monouso e rotante. `toString` redige i token
 * per evitare che finiscano in log o in messaggi di errore.
 */
@Serializable
data class AuthTokensDto(
    @SerialName("device_id") val deviceId: String,
    @SerialName("access_token") val accessToken: String,
    @SerialName("refresh_token") val refreshToken: String,
    @SerialName("token_type") val tokenType: String,
    @SerialName("expires_in") val expiresIn: Long,
    @SerialName("server_version") val serverVersion: String? = null,
    val scopes: List<String> = emptyList(),
) {
    override fun toString(): String =
        "AuthTokensDto(deviceId=$deviceId, accessToken=<redacted>, refreshToken=<redacted>, " +
            "tokenType=$tokenType, expiresIn=$expiresIn, serverVersion=$serverVersion, scopes=$scopes)"
}

/** Problem Details RFC 9457 come esteso dal contratto (§1.2, OpenAPI `Problem`). */
@Serializable
data class ProblemDetails(
    val type: String? = null,
    val title: String? = null,
    val status: Int? = null,
    val detail: String? = null,
    val code: String? = null,
    val action: String? = null,
    val instance: String? = null,
    @SerialName("trace_id") val traceId: String? = null,
    @SerialName("technical_detail") val technicalDetail: String? = null,
    val errors: List<ProblemFieldError> = emptyList(),
)

@Serializable
data class ProblemFieldError(
    val field: String? = null,
    val code: String? = null,
    val message: String,
)
