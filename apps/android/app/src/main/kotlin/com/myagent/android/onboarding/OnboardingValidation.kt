package com.myagent.android.onboarding

import java.util.Locale

sealed interface PairingCodeValidation {
    data class Valid(val normalizedCode: String, val displayCode: String) : PairingCodeValidation
    data class Invalid(val error: PairingCodeError) : PairingCodeValidation
}

sealed interface DeviceNameValidation {
    data class Valid(val normalizedName: String) : DeviceNameValidation
    data class Invalid(val error: DeviceNameError) : DeviceNameValidation
}

sealed interface PairingIdValidation {
    data class Valid(val normalizedId: String) : PairingIdValidation
    data class Invalid(val error: PairingIdError) : PairingIdValidation
}

/**
 * Validazione locale del codice di pairing.
 *
 * Formato allineato a `services/myagentd`: 8 caratteri dall'alfabeto senza
 * ambiguità (niente 0, O, 1, I), mostrati come `XXXX-XXXX`. Il codice non viene
 * loggato né salvato; viene inviato solo quando l'utente preme "Verifica
 * connessione" nella schermata di verifica.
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

/**
 * Validazione locale dell'ID sessione di pairing (campo `pairing_id` del QR,
 * es. `pair_01…`). È il path param di `claim`/`cancel` e il campo body di
 * `complete`: il backend lo accetta fino a 80 caratteri.
 *
 * In questa build il campo è facoltativo: vuoto significa "solo `/health`",
 * perché senza ID il pairing reale non può partire. Se presente, niente
 * spazi, slash o caratteri di controllo (verrebbe interpolato nel path).
 */
object PairingIdValidator {
    const val MAX_LENGTH = 80
    private val ALLOWED = Regex("[A-Za-z0-9_.:-]+")

    fun validate(raw: String): PairingIdValidation {
        val normalized = raw.trim()
        if (normalized.isEmpty()) return PairingIdValidation.Valid("")
        if (normalized.length > MAX_LENGTH) {
            return PairingIdValidation.Invalid(PairingIdError.TOO_LONG)
        }
        if (!ALLOWED.matches(normalized)) {
            return PairingIdValidation.Invalid(PairingIdError.INVALID_CHARACTERS)
        }
        return PairingIdValidation.Valid(normalized)
    }
}
