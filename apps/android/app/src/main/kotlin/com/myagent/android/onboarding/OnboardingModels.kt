package com.myagent.android.onboarding

import com.myagent.android.api.ApiError
import com.myagent.android.api.ServerUrlError

/**
 * URL mostrato all'avvio. Il default è loopback in chiaro: la validazione lo
 * accetta solo per 127.0.0.1/localhost/[::1]; per ogni altro host serve https.
 */
const val DEFAULT_SERVER_URL = "http://127.0.0.1:8765"

const val MAX_DEVICE_NAME_LENGTH = 64
const val ONBOARDING_TOTAL_STEPS = 3

/** Passi dell'onboarding. [SUMMARY] è il riepilogo, non un quarto passo. */
enum class OnboardingStep(val number: Int?) {
    SERVER(1),
    PAIRING(2),
    VERIFICATION(3),
    SUMMARY(null),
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

/** Errori della validazione locale dell'ID sessione di pairing (dal QR). */
enum class PairingIdError {
    TOO_LONG,
    INVALID_CHARACTERS,
}

/** Esito del `GET /api/v1/health` eseguito su richiesta dell'utente. */
sealed interface HealthCheckState {
    /** Nessuna richiesta eseguita: percorso anteprima. */
    data object NotChecked : HealthCheckState
    data object Checking : HealthCheckState
    data class Available(
        val version: String,
        val apiVersion: String,
        val uptimeSeconds: Long,
    ) : HealthCheckState
    data class Failed(val error: ApiError) : HealthCheckState
}

/** Come il server ha emesso i token. */
enum class PairedVia {
    /** `complete` con `require_confirmation=false`: credenziale immediata. */
    COMPLETE,
    /** `claim` dopo la conferma admin. */
    CLAIM,
}

enum class PairingStage {
    /** Nessun invio reale (anteprima, o health fallito, o server senza pairing_id). */
    IDLE,
    /** `complete` in corso. */
    SUBMITTING,
    /** `complete` accettato, in attesa di conferma admin; nessun token. */
    WAITING_CONFIRMATION,
    /** Token reali ricevuti e tenuti solo in memoria. */
    PAIRED,
    /** Ultimo passo reale fallito: l'errore è in [PairingProgress.error]. */
    FAILED,
    /** Sessione annullata dal dispositivo: nessun token emesso. */
    CANCELLED,
}

/**
 * Stato del pairing reale. Non contiene mai token: i token ricevuti restano
 * privati nel ViewModel e da lì in memoria, mai nello stato UI.
 */
data class PairingProgress(
    val stage: PairingStage = PairingStage.IDLE,
    val pairingId: String? = null,
    val expiresAt: String? = null,
    val deviceId: String? = null,
    val error: ApiError? = null,
    /** Richiesta claim/cancel in corso (lo stage resta quello corrente). */
    val isRequestInFlight: Boolean = false,
    val pairedVia: PairedVia? = null,
)

/**
 * Stato immutabile dell'onboarding.
 *
 * Non espone token né sessioni: il ViewModel conserva l'eventuale coppia di
 * token in campi privati. [isPreviewOnly] resta `true` finché non arriva un
 * token reale dal `claim` (o da `complete` con `require_confirmation=false`):
 * il riepilogo "Anteprima locale" non può diventare un successo per errore.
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
    /** ID sessione dal QR (`pair_…`); vuoto = solo verifica `/health`. */
    val pairingIdInput: String = "",
    val pairingIdError: PairingIdError? = null,
    val health: HealthCheckState = HealthCheckState.NotChecked,
    val pairing: PairingProgress = PairingProgress(),
) {
    /** Vero finché non esiste una coppia di token reali ricevuta dal server. */
    val isPreviewOnly: Boolean get() = pairing.stage != PairingStage.PAIRED

    /** C'è una richiesta di rete/claim/cancel in corso. */
    val isCheckingConnection: Boolean
        get() = health is HealthCheckState.Checking ||
            pairing.stage == PairingStage.SUBMITTING ||
            pairing.isRequestInFlight

    /** Numero del passo corrente, oppure `null` nel riepilogo. */
    val stepNumber: Int? get() = step.number
}
