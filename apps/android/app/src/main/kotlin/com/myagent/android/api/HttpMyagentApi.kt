package com.myagent.android.api

import io.ktor.client.HttpClient
import io.ktor.client.HttpClientConfig
import io.ktor.client.engine.HttpClientEngine
import io.ktor.client.engine.okhttp.OkHttp
import io.ktor.client.network.sockets.ConnectTimeoutException
import io.ktor.client.network.sockets.SocketTimeoutException
import io.ktor.client.plugins.HttpRequestTimeoutException
import io.ktor.client.plugins.HttpTimeout
import io.ktor.client.request.accept
import io.ktor.client.request.header
import io.ktor.client.request.request
import io.ktor.client.request.setBody
import io.ktor.client.statement.bodyAsText
import io.ktor.http.ContentType
import io.ktor.http.HttpHeaders
import io.ktor.http.HttpMethod
import io.ktor.http.contentType
import kotlinx.coroutines.CancellationException
import kotlinx.serialization.json.Json
import java.io.Closeable
import java.io.IOException
import java.net.URLEncoder
import java.net.SocketTimeoutException as JvmSocketTimeoutException
import java.security.cert.CertificateException
import javax.net.ssl.SSLException

/**
 * Implementazione Ktor di [MyagentApi] con engine OkHttp e JSON
 * kotlinx.serialization.
 *
 * - Base URL: [ApiConfig.apiBaseUrl] (stessa validazione del ViewModel, con
 *   prefisso `/api/v1`).
 * - Timeout: 5 s di connessione, 15 s di richiesta/socket. Nessun retry
 *   automatico: i retry sono espliciti nel ViewModel e riusano la stessa
 *   `Idempotency-Key` (necessaria perché `complete` e `claim` consumano il
 *   codice).
 * - `expectSuccess = false`: ogni risposta non 2xx viene letta come Problem
 *   Details e mappata in [ApiError.Problem]; niente eccezioni per 4xx/5xx.
 * - Nessun logging installato, nessun header `Authorization` su questi
 *   endpoint pubblici, nessun token in URL.
 * - `networkSecurityConfig` lato app consente cleartext solo a loopback;
 *   per il resto serve HTTPS (vedi `res/xml/network_security_config.xml`).
 */
class HttpMyagentApi internal constructor(
    private val apiBaseUrl: String,
    private val client: HttpClient,
) : MyagentApi, Closeable {

    override suspend fun health(): ApiResult<HealthResponse> =
        executeJson(
            method = HttpMethod.Get,
            path = "/health",
            parse = { json.decodeFromString(HealthResponse.serializer(), it) },
        )

    override suspend fun pairingComplete(
        pairingId: String,
        code: String,
        deviceName: String,
        platform: String,
        appVersion: String,
        clientNonce: String,
        idempotencyKey: String,
    ): ApiResult<PairingCompleteResultDto> {
        val body = json.encodeToString(
            PairingCompleteRequestDto.serializer(),
            PairingCompleteRequestDto(
                pairingId = pairingId,
                code = code,
                device = DeviceRegistrationDto(name = deviceName, platform = platform, appVersion = appVersion),
                clientNonce = clientNonce,
            ),
        )
        return executeJson(
            method = HttpMethod.Post,
            path = "/auth/pairing/complete",
            idempotencyKey = idempotencyKey,
            requestBody = body,
            parse = { json.decodeFromString(PairingCompleteResultDto.serializer(), it) },
        )
    }

    override suspend fun pairingClaim(
        pairingId: String,
        code: String,
        clientNonce: String,
        idempotencyKey: String,
    ): ApiResult<AuthTokensDto> {
        val body = json.encodeToString(
            PairingClaimRequestDto.serializer(),
            PairingClaimRequestDto(code = code, clientNonce = clientNonce),
        )
        return executeJson(
            method = HttpMethod.Post,
            path = "/auth/pairings/${encodePathSegment(pairingId)}/claim",
            idempotencyKey = idempotencyKey,
            requestBody = body,
            parse = { json.decodeFromString(AuthTokensDto.serializer(), it) },
        )
    }

    override suspend fun pairingCancel(
        pairingId: String,
        code: String?,
        clientNonce: String?,
        idempotencyKey: String?,
    ): ApiResult<Unit> {
        val body = if (code != null || clientNonce != null) {
            json.encodeToString(
                PairingCancelRequestDto.serializer(),
                PairingCancelRequestDto(code = code, clientNonce = clientNonce),
            )
        } else {
            null
        }
        return executeNoContent(
            method = HttpMethod.Post,
            path = "/auth/pairings/${encodePathSegment(pairingId)}/cancel",
            idempotencyKey = idempotencyKey,
            requestBody = body,
        )
    }

    override suspend fun refresh(
        refreshToken: String,
        idempotencyKey: String?,
    ): ApiResult<AuthTokensDto> {
        val body = json.encodeToString(
            RefreshRequestDto.serializer(),
            RefreshRequestDto(refreshToken = refreshToken),
        )
        return executeJson(
            method = HttpMethod.Post,
            path = "/auth/refresh",
            idempotencyKey = idempotencyKey,
            requestBody = body,
            parse = { json.decodeFromString(AuthTokensDto.serializer(), it) },
        )
    }

    override fun close() {
        client.close()
    }

    private data class RawResponse(
        val status: Int,
        val body: String,
        val retryAfterSeconds: Long?,
    )

    private suspend fun send(
        method: HttpMethod,
        path: String,
        idempotencyKey: String?,
        requestBody: String?,
    ): ApiResult<RawResponse> =
        try {
            val response = client.request(apiBaseUrl + path) {
                this.method = method
                accept(ContentType.Application.Json)
                if (requestBody != null) {
                    contentType(ContentType.Application.Json)
                    setBody(requestBody)
                }
                if (idempotencyKey != null) {
                    header("Idempotency-Key", idempotencyKey)
                }
            }
            val status = response.status.value
            val text = if (method == HttpMethod.Head) "" else response.bodyAsText()
            val retryAfter = response.headers[HttpHeaders.RetryAfter]?.trim()?.toLongOrNull()
            ApiResult.Success(RawResponse(status = status, body = text, retryAfterSeconds = retryAfter))
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            ApiResult.Failure(mapThrowable(e))
        }

    private suspend fun <T> executeJson(
        method: HttpMethod,
        path: String,
        idempotencyKey: String? = null,
        requestBody: String? = null,
        parse: (String) -> T,
    ): ApiResult<T> = when (val raw = send(method, path, idempotencyKey, requestBody)) {
        is ApiResult.Failure -> raw
        is ApiResult.Success -> {
            val response = raw.value
            if (response.status in 200..299) {
                try {
                    ApiResult.Success(parse(response.body))
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    ApiResult.Failure(
                        ApiError.InvalidResponse(status = response.status, message = e::class.simpleName),
                    )
                }
            } else {
                ApiResult.Failure(parseError(response))
            }
        }
    }

    private suspend fun executeNoContent(
        method: HttpMethod,
        path: String,
        idempotencyKey: String? = null,
        requestBody: String? = null,
    ): ApiResult<Unit> = when (val raw = send(method, path, idempotencyKey, requestBody)) {
        is ApiResult.Failure -> raw
        is ApiResult.Success -> {
            val response = raw.value
            if (response.status in 200..299) {
                ApiResult.Success(Unit)
            } else {
                ApiResult.Failure(parseError(response))
            }
        }
    }

    private fun parseError(response: RawResponse): ApiError {
        val problem = try {
            json.decodeFromString(ProblemDetails.serializer(), response.body)
        } catch (_: Exception) {
            null
        }
        if (problem != null && problem.hasContent) {
            return ApiError.Problem(
                status = problem.status ?: response.status,
                code = problem.code,
                title = problem.title,
                detail = problem.detail,
                action = problem.action,
                traceId = problem.traceId,
                retryAfterSeconds = response.retryAfterSeconds,
            )
        }
        // Risposta non Problem Details (es. proxy 502 HTML): nessun dettaglio
        // affidabile, ma stato HTTP e Retry-After restano disponibili.
        return ApiError.Problem(status = response.status, retryAfterSeconds = response.retryAfterSeconds)
    }

    private fun mapThrowable(error: Throwable): ApiError {
        val chain = generateSequence(error) { it.cause }.take(16).toList()

        if (chain.any { it is SSLException || it is CertificateException }) {
            return ApiError.Network(NetworkFailure.TLS)
        }
        if (chain.any {
                it is HttpRequestTimeoutException ||
                    it is ConnectTimeoutException ||
                    it is SocketTimeoutException ||
                    it is JvmSocketTimeoutException
            }
        ) {
            return ApiError.Network(NetworkFailure.TIMEOUT)
        }
        val ioCauses = chain.filterIsInstance<IOException>()
        if (ioCauses.any { it.message?.contains("CLEARTEXT", ignoreCase = true) == true }) {
            return ApiError.Network(NetworkFailure.CLEARTEXT_BLOCKED)
        }
        if (ioCauses.isNotEmpty()) {
            return ApiError.Network(NetworkFailure.OFFLINE)
        }
        return ApiError.InvalidResponse(message = error::class.simpleName)
    }

    companion object {
        const val REQUEST_TIMEOUT_MS = 15_000L
        const val CONNECT_TIMEOUT_MS = 5_000L
        const val SOCKET_TIMEOUT_MS = 15_000L

        private val json = Json {
            ignoreUnknownKeys = true
            explicitNulls = false
            encodeDefaults = false
        }

        /**
         * Crea il client per [serverUrl]. Se [engine] è `null` usa l'engine
         * OkHttp (produzione); i test JVM passano un `MockEngine` Ktor per
         * esercitare path, header, body e parsing senza rete reale.
         */
        fun create(serverUrl: String, engine: HttpClientEngine? = null): HttpMyagentApi {
            val baseUrl = ApiConfig.apiBaseUrl(serverUrl)
                ?: throw IllegalArgumentException("URL del server non valida per il client API")
            val client = if (engine == null) {
                HttpClient(OkHttp) { configureClient() }
            } else {
                HttpClient(engine) { configureClient() }
            }
            return HttpMyagentApi(apiBaseUrl = baseUrl, client = client)
        }

        private fun HttpClientConfig<*>.configureClient() {
            // Non lanciare eccezioni su 4xx/5xx: il corpo Problem Details va
            // letto e mappato in ApiError.Problem.
            expectSuccess = false
            install(HttpTimeout) {
                requestTimeoutMillis = REQUEST_TIMEOUT_MS
                connectTimeoutMillis = CONNECT_TIMEOUT_MS
                socketTimeoutMillis = SOCKET_TIMEOUT_MS
            }
        }
    }
}

private val ProblemDetails.hasContent: Boolean
    get() = type != null || title != null || status != null || detail != null ||
        code != null || action != null || traceId != null || errors.isNotEmpty()

private fun encodePathSegment(value: String): String =
    URLEncoder.encode(value, "UTF-8").replace("+", "%20")
