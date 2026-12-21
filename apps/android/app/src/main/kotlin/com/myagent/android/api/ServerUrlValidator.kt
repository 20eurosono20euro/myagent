package com.myagent.android.api

import java.net.URI
import java.net.URISyntaxException
import java.util.Locale

enum class ServerUrlError {
    EMPTY,
    INVALID_FORMAT,
    INVALID_SCHEME,
    MISSING_HOST,
    USER_INFO_NOT_ALLOWED,
    QUERY_OR_FRAGMENT_NOT_ALLOWED,
    INSECURE_REMOTE,
    INVALID_PORT,
}

sealed interface ServerUrlValidation {
    data class Valid(val normalizedUrl: String) : ServerUrlValidation
    data class Invalid(val error: ServerUrlError) : ServerUrlValidation
}

/**
 * Validazione locale dell'URL del server, condivisa tra onboarding e layer API.
 *
 * Regole coerenti con il design: `https://` per qualsiasi host remoto;
 * `http://` accettato solo per loopback (127.0.0.1, localhost, ::1) perché lo
 * sviluppo locale parte da `http://127.0.0.1:8765`. Nessun controllo di rete,
 * nessun certificato e nessun `GET /health` vengono eseguiti qui: la stessa
 * funzione viene usata dal ViewModel prima di avanzare e da [ApiConfig] prima
 * di costruire la base URL delle richieste.
 */
object ServerUrlValidator {
    private val LOOPBACK_HOSTS = setOf("127.0.0.1", "localhost", "::1")

    fun validate(raw: String): ServerUrlValidation {
        val input = raw.trim()
        if (input.isEmpty()) return ServerUrlValidation.Invalid(ServerUrlError.EMPTY)

        val uri = try {
            URI(input)
        } catch (_: URISyntaxException) {
            return ServerUrlValidation.Invalid(ServerUrlError.INVALID_FORMAT)
        }

        val scheme = uri.scheme?.lowercase(Locale.ROOT)
            ?: return ServerUrlValidation.Invalid(ServerUrlError.INVALID_SCHEME)
        if (scheme != "http" && scheme != "https") {
            return ServerUrlValidation.Invalid(ServerUrlError.INVALID_SCHEME)
        }

        val host = uri.host?.lowercase(Locale.ROOT)
        if (host.isNullOrBlank()) {
            return ServerUrlValidation.Invalid(ServerUrlError.MISSING_HOST)
        }

        if (uri.userInfo != null) {
            return ServerUrlValidation.Invalid(ServerUrlError.USER_INFO_NOT_ALLOWED)
        }
        if (uri.query != null || uri.fragment != null) {
            return ServerUrlValidation.Invalid(ServerUrlError.QUERY_OR_FRAGMENT_NOT_ALLOWED)
        }

        val bareHost = host.removePrefix("[").removeSuffix("]")
        if (scheme == "http" && bareHost !in LOOPBACK_HOSTS) {
            return ServerUrlValidation.Invalid(ServerUrlError.INSECURE_REMOTE)
        }

        val port = uri.port
        if (port != -1 && port !in 1..65535) {
            return ServerUrlValidation.Invalid(ServerUrlError.INVALID_PORT)
        }

        val defaultPort = (scheme == "http" && port == 80) || (scheme == "https" && port == 443)
        val portPart = if (port == -1 || defaultPort) "" else ":$port"
        val hostPart = if (host.contains(':') && !host.startsWith("[")) "[$host]" else host
        val path = (uri.rawPath ?: "").trimEnd('/')

        return ServerUrlValidation.Valid("$scheme://$hostPart$portPart$path")
    }
}

/**
 * Configurazione della base URL del layer API.
 *
 * Riusa [ServerUrlValidator]: la stessa validazione applicata dal ViewModel
 * (http solo per loopback, https per il resto) viene riapplicata qui, così
 * nessuna richiesta può partire verso una base URL insicura anche se il
 * chiamante sbaglia. La base include il prefisso del contratto `/api/v1`
 * (es. `http://127.0.0.1:8765/api/v1`).
 */
object ApiConfig {
    const val API_PREFIX = "/api/v1"

    /** Restituisce la base URL normalizzata, oppure `null` se l'URL non è valida. */
    fun apiBaseUrl(serverUrl: String): String? =
        when (val result = ServerUrlValidator.validate(serverUrl)) {
            is ServerUrlValidation.Valid -> result.normalizedUrl.trimEnd('/') + API_PREFIX
            is ServerUrlValidation.Invalid -> null
        }
}
