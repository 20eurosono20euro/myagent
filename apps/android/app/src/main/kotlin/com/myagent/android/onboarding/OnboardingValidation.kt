package com.myagent.android.onboarding

import java.net.URI
import java.net.URISyntaxException
import java.util.Locale

sealed interface ServerUrlValidation {
    data class Valid(val normalizedUrl: String) : ServerUrlValidation
    data class Invalid(val error: ServerUrlError) : ServerUrlValidation
}

sealed interface PairingCodeValidation {
    data class Valid(val normalizedCode: String, val displayCode: String) : PairingCodeValidation
    data class Invalid(val error: PairingCodeError) : PairingCodeValidation
}

sealed interface DeviceNameValidation {
    data class Valid(val normalizedName: String) : DeviceNameValidation
    data class Invalid(val error: DeviceNameError) : DeviceNameValidation
}

/**
 * Validazione locale dell'URL del server.
 *
 * Regole coerenti con il design: `https://` per qualsiasi host remoto;
 * `http://` accettato solo per loopback (127.0.0.1, localhost, ::1) perché
 * l'anteprima parte da `http://127.0.0.1:8765`. Nessun controllo di rete,
 * nessun certificato e nessun `GET /health` vengono eseguiti qui.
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
 * Validazione locale del codice di pairing.
 *
 * Formato allineato a `services/myagentd`: 8 caratteri dall'alfabeto senza
 * ambiguità (niente 0, O, 1, I), mostrati come `XXXX-XXXX`. In questa fetta il
 * codice non viene inviato né salvato.
 */
object PairingCodeValidator {
    const val LENGTH = 8
    const val ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

    fun normalize(raw: String): String =
        raw.uppercase(Locale.ROOT).filter { it.isLetterOrDigit() }

    fun validate(raw: String): PairingCodeValidation {
        val normalized = normalize(raw)
        if (normalized.isEmpty()) {
            return PairingCodeValidation.Invalid(PairingCodeError.EMPTY)
        }
        if (normalized.length != LENGTH) {
            return PairingCodeValidation.Invalid(PairingCodeError.INVALID_LENGTH)
        }
        if (normalized.any { it !in ALPHABET }) {
            return PairingCodeValidation.Invalid(PairingCodeError.INVALID_CHARACTERS)
        }
        val display = "${normalized.substring(0, 4)}-${normalized.substring(4)}"
        return PairingCodeValidation.Valid(normalizedCode = normalized, displayCode = display)
    }
}

object DeviceNameValidator {
    fun validate(raw: String): DeviceNameValidation {
        val normalized = raw.trim()
        return when {
            normalized.isEmpty() -> DeviceNameValidation.Invalid(DeviceNameError.EMPTY)
            normalized.length > MAX_DEVICE_NAME_LENGTH ->
                DeviceNameValidation.Invalid(DeviceNameError.TOO_LONG)
            else -> DeviceNameValidation.Valid(normalized)
        }
    }
}
