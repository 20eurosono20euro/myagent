package com.myagent.android.onboarding

/**
 * URL mostrato all'avvio. In questa fetta è solo testo: nessuna richiesta viene
 * fatta e il manifest non dichiara il permesso INTERNET.
 */
const val DEFAULT_SERVER_URL = "http://127.0.0.1:8765"

const val MAX_DEVICE_NAME_LENGTH = 64
const val ONBOARDING_TOTAL_STEPS = 3

/** Passi dell'onboarding. [SUMMARY] è il riepilogo dell'anteprima, non un quarto passo. */
enum class OnboardingStep(val number: Int?) {
    SERVER(1),
    PAIRING(2),
    VERIFICATION(3),
    SUMMARY(null),
}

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

enum class PairingCodeError {
    EMPTY,
    INVALID_LENGTH,
    INVALID_CHARACTERS,
}

enum class DeviceNameError {
    EMPTY,
    TOO_LONG,
}

/**
 * Stato immutabile dell'onboarding.
 *
 * Non esiste alcun campo per token, sessione o esito del pairing: in questa
 * fetta non può esserci un successo di pairing, nemmeno per errore.
 */
data class OnboardingUiState(
    val step: OnboardingStep = OnboardingStep.SERVER,
    val serverUrlInput: String = DEFAULT_SERVER_URL,
    val serverUrlError: ServerUrlError? = null,
    val normalizedServerUrl: String? = null,
    val deviceNameInput: String = "",
    val deviceNameError: DeviceNameError? = null,
    val pairingCodeInput: String = "",
    val pairingCodeError: PairingCodeError? = null,
) {
    /** Sempre vero in questa fetta: nessuna chiamata di rete, nessun pairing reale. */
    val isPreviewOnly: Boolean get() = true

    /** Numero del passo corrente, oppure `null` nel riepilogo. */
    val stepNumber: Int? get() = step.number
}
