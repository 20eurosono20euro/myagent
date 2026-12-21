package com.myagent.android.onboarding

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import com.myagent.android.api.ApiError
import com.myagent.android.api.ApiResult
import com.myagent.android.api.AuthTokensDto
import com.myagent.android.api.HttpMyagentApi
import com.myagent.android.api.MyagentApi
import com.myagent.android.api.PairingSecrets
import com.myagent.android.api.ServerUrlValidation
import com.myagent.android.api.ServerUrlValidator
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/**
 * ViewModel dell'onboarding.
 *
 * Percorso "anteprima": "Continua" esegue solo validazioni locali e non apre
 * connessioni. Il networking parte **solo** quando l'utente preme "Verifica
 * connessione" (o "Controlla conferma e richiedi token" / "Annulla pairing"
 * nella schermata di verifica):
 *
 * 1. `GET /api/v1/health` (pubblico, nessun token);
 * 2. se è presente l'ID sessione di pairing: `POST /auth/pairing/complete`
 *    con `client_nonce`, nome dispositivo e `Idempotency-Key`;
 * 3. `complete` risponde `pending_confirmation` senza token → stato "In attesa
 *    di conferma dall'admin"; i token arrivano solo dopo la conferma admin con
 *    `POST /auth/pairings/{pairing_id}/claim`, su richiesta esplicita
 *    ("Controlla conferma e richiedi token"); `claim` senza conferma risponde
 *    `409 pairing_not_confirmed` e si resta in attesa.
 *
 * I token ricevuti restano in campi privati del ViewModel, **solo in memoria**
 * (niente Keystore, niente persistenza), non entrano in [OnboardingUiState] e
 * non vengono mai loggati. [OnboardingUiState.isPreviewOnly] diventa `false`
 * solo quando una coppia di token reale è stata ricevuta.
 *
 * Ogni attempt di pairing (stessi `pairingId` + codice + nome dispositivo)
 * riusa lo stesso `client_nonce` e le stesse `Idempotency-Key` tra i retry;
 * modificare uno dei campi invalida l'attempt e ne crea uno nuovo. Le
 * risposte di richieste superate da una modifica/restart vengono ignorate
 * (generation + cancellazione del job).
 */
class OnboardingViewModel(
    initialDeviceName: String,
    private val appVersion: String = DEFAULT_APP_VERSION,
    private val apiProvider: (String) -> MyagentApi = { serverUrl -> HttpMyagentApi.create(serverUrl) },
    private val nonceGenerator: () -> String = { PairingSecrets.generateClientNonce() },
    private val idempotencyKeyGenerator: () -> String = { PairingSecrets.newIdempotencyKey() },
) : ViewModel() {

    private val initialDeviceName: String = initialDeviceName
        .trim()
        .take(MAX_DEVICE_NAME_LENGTH)

    private val _uiState = MutableStateFlow(
        OnboardingUiState(deviceNameInput = this.initialDeviceName),
    )
    val uiState: StateFlow<OnboardingUiState> = _uiState.asStateFlow()

    /**
     * Token reali dell'eventuale sessione: SOLO in memoria, mai nello stato UI,
     * mai loggati. `null` = nessun pairing completato (anteprima).
     */
    private var sessionTokens: AuthTokensDto? = null

    private var pairingAttempt: PairingAttempt? = null
    private var requestJob: Job? = null
    private var operationGeneration: Long = 0L

    fun onServerUrlChange(value: String) {
        invalidateInFlight()
        pairingAttempt = null
        sessionTokens = null
        _uiState.update {
            it.copy(
                serverUrlInput = value,
                serverUrlError = null,
                health = HealthCheckState.NotChecked,
                pairing = PairingProgress(),
            )
        }
    }

    fun onDeviceNameChange(value: String) {
        // Il nome dispositivo entra nel body di `complete`: cambiarlo
        // invalida l'Idempotency-Key dell'attempt (stessa chiave + body
        // diverso = 409 idempotency_conflict) e, se c'era una sessione, la
        // riporta a un nuovo pairing (i token in memoria vengono scartati).
        invalidateInFlight()
        resetHealthIfChecking()
        pairingAttempt = null
        sessionTokens = null
        _uiState.update {
            it.copy(
                deviceNameInput = value,
                deviceNameError = null,
                pairing = PairingProgress(),
            )
        }
    }

    fun onPairingCodeChange(value: String) {
        invalidatePairing()
        resetHealthIfChecking()
        _uiState.update {
            it.copy(
                pairingCodeInput = value,
                pairingCodeError = null,
                pairing = PairingProgress(),
            )
        }
    }

    fun onPairingIdChange(value: String) {
        invalidatePairing()
        resetHealthIfChecking()
        _uiState.update {
            it.copy(
                pairingIdInput = value,
                pairingIdError = null,
                pairing = PairingProgress(),
            )
        }
    }

    /**
     * Azione del pulsante "Continua": valida il passo corrente e, se valido,
     * avanza. Non esegue richieste di rete. Dal passo di verifica porta al
     * riepilogo, che resta "Anteprima locale" se non ci sono token reali.
     */
    fun onContinue() {
        when (_uiState.value.step) {
            OnboardingStep.SERVER -> continueFromServer()
            OnboardingStep.PAIRING -> continueFromPairing()
            OnboardingStep.VERIFICATION -> _uiState.update {
                it.copy(step = OnboardingStep.SUMMARY)
            }
            OnboardingStep.SUMMARY -> Unit
        }
    }

    /** Torna al passo precedente; dal primo passo non succede nulla. */
    fun onBack() {
        _uiState.update { state ->
            when (state.step) {
                OnboardingStep.SERVER -> state
                OnboardingStep.PAIRING -> state.copy(
                    step = OnboardingStep.SERVER,
                    serverUrlError = null,
                    deviceNameError = null,
                    pairingCodeError = null,
                    pairingIdError = null,
                )
                OnboardingStep.VERIFICATION -> state.copy(
                    step = OnboardingStep.PAIRING,
                    deviceNameError = null,
                    pairingCodeError = null,
                    pairingIdError = null,
                )
                OnboardingStep.SUMMARY -> state.copy(step = OnboardingStep.VERIFICATION)
            }
        }
    }

    /** Riporta l'onboarding all'inizio, dimenticando URL, codice, attempt e token. */
    fun onRestart() {
        invalidateInFlight()
        pairingAttempt = null
        sessionTokens = null
        _uiState.value = OnboardingUiState(deviceNameInput = initialDeviceName)
    }

    /**
     * "Verifica connessione": chiama `/health` e, se c'è un ID sessione, invia
     * `complete`. Non chiama mai `claim` automaticamente: senza conferma admin
     * si ferma onestamente in "In attesa di conferma dall'admin".
     */
    fun onVerifyConnection() {
        val state = _uiState.value
        if (state.isCheckingConnection) return
        val serverUrl = state.normalizedServerUrl ?: return

        val device = DeviceNameValidator.validate(state.deviceNameInput)
        val code = PairingCodeValidator.validate(state.pairingCodeInput)
        val pairingId = PairingIdValidator.validate(state.pairingIdInput)
        val deviceNameError = (device as? DeviceNameValidation.Invalid)?.error
        val pairingCodeError = (code as? PairingCodeValidation.Invalid)?.error
        val pairingIdError = (pairingId as? PairingIdValidation.Invalid)?.error
        if (deviceNameError != null || pairingCodeError != null || pairingIdError != null) {
            _uiState.update {
                it.copy(
                    step = OnboardingStep.PAIRING,
                    deviceNameError = deviceNameError,
                    pairingCodeError = pairingCodeError,
                    pairingIdError = pairingIdError,
                )
            }
            return
        }

        val validDevice = device as DeviceNameValidation.Valid
        val validCode = code as PairingCodeValidation.Valid
        val validPairingId = pairingId as PairingIdValidation.Valid
        val alreadyPaired = state.pairing.stage == PairingStage.PAIRED
        val pairingIdValue = validPairingId.normalizedId

        // Ri-valida il pairing ID già validato? no: se vuoto si limita a health.
        invalidateInFlight()
        val generation = operationGeneration
        val attempt = if (alreadyPaired || pairingIdValue.isEmpty()) {
            pairingAttempt
        } else {
            attemptFor(
                pairingId = pairingIdValue,
                code = validCode.normalizedCode,
                deviceName = validDevice.normalizedName,
            )
        }

        _uiState.update {
            it.copy(
                step = OnboardingStep.VERIFICATION,
                deviceNameError = null,
                pairingCodeError = null,
                pairingIdError = null,
                health = HealthCheckState.Checking,
                pairing = if (alreadyPaired) {
                    it.pairing
                } else {
                    PairingProgress(
                        stage = PairingStage.IDLE,
                        pairingId = pairingIdValue.ifEmpty { null },
                    )
                },
            )
        }

        requestJob = viewModelScope.launch {
            val api = createApi(serverUrl)
            if (api == null) {
                if (isCurrent(generation)) {
                    _uiState.update {
                        it.copy(health = HealthCheckState.Failed(ApiError.InvalidConfiguration()))
                    }
                }
                return@launch
            }
            try {
                when (val healthResult = api.health()) {
                    is ApiResult.Failure -> {
                        if (isCurrent(generation)) {
                            _uiState.update { it.copy(health = HealthCheckState.Failed(healthResult.error)) }
                        }
                        return@launch
                    }
                    is ApiResult.Success -> {
                        val health = healthResult.value
                        if (!isCurrent(generation)) return@launch
                        _uiState.update {
                            it.copy(
                                health = HealthCheckState.Available(
                                    version = health.version,
                                    apiVersion = health.apiVersion,
                                    uptimeSeconds = health.uptimeSeconds,
                                ),
                            )
                        }
                        if (alreadyPaired || pairingIdValue.isEmpty() || attempt == null) return@launch
                        _uiState.update {
                            it.copy(
                                pairing = PairingProgress(
                                    stage = PairingStage.SUBMITTING,
                                    pairingId = pairingIdValue,
                                ),
                            )
                        }
                        completePairing(api, attempt, generation)
                    }
                }
            } finally {
                api.close()
            }
        }
    }

    /**
     * "Controlla conferma e richiedi token": chiama `claim` con lo stesso
     * codice e `client_nonce` di `complete`. Se l'admin non ha ancora
     * confermato il server risponde `409 pairing_not_confirmed`: si resta in
     * attesa senza token. Errori di rete/rate limit durante il controllo
     * lasciano lo stato in attesa con l'errore visibile.
     */
    fun onCheckConfirmation() {
        val state = _uiState.value
        if (state.isCheckingConnection) return
        val progress = state.pairing
        if (progress.stage != PairingStage.WAITING_CONFIRMATION) return
        val serverUrl = state.normalizedServerUrl ?: return
        val attempt = pairingAttempt ?: return
        if (progress.pairingId != null && progress.pairingId != attempt.pairingId) return

        invalidateInFlight()
        val generation = operationGeneration
        _uiState.update {
            it.copy(pairing = it.pairing.copy(isRequestInFlight = true, error = null))
        }

        requestJob = viewModelScope.launch {
            val api = createApi(serverUrl)
            if (api == null) {
                if (isCurrent(generation)) {
                    _uiState.update {
                        it.copy(
                            pairing = it.pairing.copy(
                                isRequestInFlight = false,
                                error = ApiError.InvalidConfiguration(),
                            ),
                        )
                    }
                }
                return@launch
            }
            try {
                when (val result = api.pairingClaim(
                    pairingId = attempt.pairingId,
                    code = attempt.code,
                    clientNonce = attempt.clientNonce,
                    idempotencyKey = attempt.claimKey,
                )) {
                    is ApiResult.Success -> {
                        if (!isCurrent(generation)) return@launch
                        sessionTokens = result.value
                        _uiState.update {
                            it.copy(
                                pairing = PairingProgress(
                                    stage = PairingStage.PAIRED,
                                    pairingId = attempt.pairingId,
                                    expiresAt = it.pairing.expiresAt,
                                    deviceId = result.value.deviceId,
                                    pairedVia = PairedVia.CLAIM,
                                ),
                            )
                        }
                    }
                    is ApiResult.Failure -> {
                        if (!isCurrent(generation)) return@launch
                        val error = result.error
                        val problem = error as? ApiError.Problem
                        val stillWaiting = problem != null &&
                            (problem.code == "pairing_not_confirmed" || problem.code == "pairing_pending")
                        val transient = error is ApiError.Network ||
                            (problem != null && (problem.status == 429 || problem.isRateLimitedCode))
                        _uiState.update {
                            when {
                                stillWaiting -> it.copy(
                                    pairing = it.pairing.copy(isRequestInFlight = false, error = null),
                                )
                                transient -> it.copy(
                                    pairing = it.pairing.copy(isRequestInFlight = false, error = error),
                                )
                                else -> it.copy(
                                    pairing = PairingProgress(
                                        stage = PairingStage.FAILED,
                                        pairingId = attempt.pairingId,
                                        expiresAt = it.pairing.expiresAt,
                                        error = error,
                                    ),
                                )
                            }
                        }
                    }
                }
            } finally {
                api.close()
            }
        }
    }

    /**
     * "Annulla pairing": `POST /auth/pairings/{pairing_id}/cancel` con codice
     * e `client_nonce` del dispositivo richiedente. Nessun token viene
     * emesso; in caso di successo lo stato diventa [PairingStage.CANCELLED].
     */
    fun onCancelPairing() {
        val state = _uiState.value
        if (state.isCheckingConnection) return
        val progress = state.pairing
        if (progress.stage != PairingStage.WAITING_CONFIRMATION) return
        val serverUrl = state.normalizedServerUrl ?: return
        val attempt = pairingAttempt ?: return
        if (progress.pairingId != null && progress.pairingId != attempt.pairingId) return

        invalidateInFlight()
        val generation = operationGeneration
        _uiState.update {
            it.copy(pairing = it.pairing.copy(isRequestInFlight = true, error = null))
        }

        requestJob = viewModelScope.launch {
            val api = createApi(serverUrl)
            if (api == null) {
                if (isCurrent(generation)) {
                    _uiState.update {
                        it.copy(
                            pairing = it.pairing.copy(
                                isRequestInFlight = false,
                                error = ApiError.InvalidConfiguration(),
                            ),
                        )
                    }
                }
                return@launch
            }
            try {
                when (val result = api.pairingCancel(
                    pairingId = attempt.pairingId,
                    code = attempt.code,
                    clientNonce = attempt.clientNonce,
                )) {
                    is ApiResult.Success -> {
                        if (!isCurrent(generation)) return@launch
                        if (pairingAttempt === attempt) pairingAttempt = null
                        _uiState.update {
                            it.copy(
                                pairing = PairingProgress(
                                    stage = PairingStage.CANCELLED,
                                    pairingId = attempt.pairingId,
                                ),
                            )
                        }
                    }
                    is ApiResult.Failure -> {
                        if (!isCurrent(generation)) return@launch
                        val error = result.error
                        val problem = error as? ApiError.Problem
                        val transient = error is ApiError.Network ||
                            (problem != null && (problem.status == 429 || problem.isRateLimitedCode))
                        _uiState.update {
                            if (transient) {
                                it.copy(pairing = it.pairing.copy(isRequestInFlight = false, error = error))
                            } else {
                                it.copy(
                                    pairing = PairingProgress(
                                        stage = PairingStage.FAILED,
                                        pairingId = attempt.pairingId,
                                        expiresAt = it.pairing.expiresAt,
                                        error = error,
                                    ),
                                )
                            }
                        }
                    }
                }
            } finally {
                api.close()
            }
        }
    }

    private suspend fun completePairing(
        api: MyagentApi,
        attempt: PairingAttempt,
        generation: Long,
    ) {
        when (val complete = api.pairingComplete(
            pairingId = attempt.pairingId,
            code = attempt.code,
            deviceName = attempt.deviceName,
            platform = PLATFORM_ANDROID,
            appVersion = appVersion,
            clientNonce = attempt.clientNonce,
            idempotencyKey = attempt.completeKey,
        )) {
            is ApiResult.Failure -> {
                if (!isCurrent(generation)) return
                val error = complete.error
                // 409 pairing_pending: la sessione è già in attesa di conferma
                // (es. retry con una chiave diversa). Nessun token: si resta in
                // attesa come richiesto dal flusso.
                if (error is ApiError.Problem && error.code == "pairing_pending") {
                    _uiState.update {
                        it.copy(
                            pairing = PairingProgress(
                                stage = PairingStage.WAITING_CONFIRMATION,
                                pairingId = attempt.pairingId,
                            ),
                        )
                    }
                } else {
                    _uiState.update {
                        it.copy(
                            pairing = PairingProgress(
                                stage = PairingStage.FAILED,
                                pairingId = attempt.pairingId,
                                error = error,
                            ),
                        )
                    }
                }
            }
            is ApiResult.Success -> {
                if (!isCurrent(generation)) return
                val result = complete.value
                when {
                    result.status == "pending_confirmation" -> _uiState.update {
                        it.copy(
                            pairing = PairingProgress(
                                stage = PairingStage.WAITING_CONFIRMATION,
                                pairingId = result.pairingId.ifEmpty { attempt.pairingId },
                                expiresAt = result.expiresAt,
                                deviceId = result.deviceId,
                            ),
                        )
                    }
                    result.hasCompleteTokens -> {
                        sessionTokens = AuthTokensDto(
                            deviceId = result.deviceId!!,
                            accessToken = result.accessToken!!,
                            refreshToken = result.refreshToken!!,
                            tokenType = result.tokenType!!,
                            expiresIn = result.expiresIn!!,
                        )
                        _uiState.update {
                            it.copy(
                                pairing = PairingProgress(
                                    stage = PairingStage.PAIRED,
                                    pairingId = result.pairingId.ifEmpty { attempt.pairingId },
                                    expiresAt = result.expiresAt,
                                    deviceId = result.deviceId,
                                    pairedVia = PairedVia.COMPLETE,
                                ),
                            )
                        }
                    }
                    else -> _uiState.update {
                        it.copy(
                            pairing = PairingProgress(
                                stage = PairingStage.FAILED,
                                pairingId = attempt.pairingId,
                                error = ApiError.InvalidResponse(message = "Risposta di complete non valida"),
                            ),
                        )
                    }
                }
            }
        }
    }

    private suspend fun createApi(serverUrl: String): MyagentApi? =
        try {
            apiProvider(serverUrl)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            null
        }

    private fun attemptFor(pairingId: String, code: String, deviceName: String): PairingAttempt {
        val current = pairingAttempt
        if (current != null &&
            current.pairingId == pairingId &&
            current.code == code &&
            current.deviceName == deviceName
        ) {
            return current
        }
        return PairingAttempt(
            pairingId = pairingId,
            code = code,
            deviceName = deviceName,
            clientNonce = nonceGenerator(),
            completeKey = idempotencyKeyGenerator(),
            claimKey = idempotencyKeyGenerator(),
        ).also { pairingAttempt = it }
    }

    private fun isCurrent(generation: Long): Boolean = generation == operationGeneration

    /** Cancella la richiesta in corso e fa ignorare le risposte ormai superate. */
    private fun invalidateInFlight() {
        requestJob?.cancel()
        requestJob = null
        operationGeneration += 1
    }

    /** Invalida attempt e token (cambi di codice/ID sessione). */
    private fun invalidatePairing() {
        invalidateInFlight()
        pairingAttempt = null
        sessionTokens = null
    }

    /**
     * Se una verifica era in corso ed è stata cancellata da una modifica,
     * riporta `health` a "non verificato": altrimenti resterebbe
     * `Checking` per sempre e bloccherebbe i pulsanti.
     */
    private fun resetHealthIfChecking() {
        _uiState.update { state ->
            if (state.health is HealthCheckState.Checking) {
                state.copy(health = HealthCheckState.NotChecked)
            } else {
                state
            }
        }
    }

    private fun continueFromServer() {
        when (val result = ServerUrlValidator.validate(_uiState.value.serverUrlInput)) {
            is ServerUrlValidation.Valid -> _uiState.update {
                it.copy(
                    step = OnboardingStep.PAIRING,
                    normalizedServerUrl = result.normalizedUrl,
                    serverUrlError = null,
                )
            }
            is ServerUrlValidation.Invalid -> _uiState.update {
                it.copy(serverUrlError = result.error)
            }
        }
    }

    private fun continueFromPairing() {
        val state = _uiState.value
        val device = DeviceNameValidator.validate(state.deviceNameInput)
        val code = PairingCodeValidator.validate(state.pairingCodeInput)
        val pairingId = PairingIdValidator.validate(state.pairingIdInput)
        val deviceNameError = (device as? DeviceNameValidation.Invalid)?.error
        val pairingCodeError = (code as? PairingCodeValidation.Invalid)?.error
        val pairingIdError = (pairingId as? PairingIdValidation.Invalid)?.error

        if (deviceNameError != null || pairingCodeError != null || pairingIdError != null) {
            _uiState.update {
                it.copy(
                    deviceNameError = deviceNameError,
                    pairingCodeError = pairingCodeError,
                    pairingIdError = pairingIdError,
                )
            }
            return
        }

        val validDevice = device as DeviceNameValidation.Valid
        val validCode = code as PairingCodeValidation.Valid
        val validPairingId = pairingId as PairingIdValidation.Valid
        _uiState.update {
            it.copy(
                step = OnboardingStep.VERIFICATION,
                deviceNameInput = validDevice.normalizedName,
                pairingCodeInput = validCode.displayCode,
                pairingIdInput = validPairingId.normalizedId,
                deviceNameError = null,
                pairingCodeError = null,
                pairingIdError = null,
            )
        }
    }

    override fun onCleared() {
        invalidateInFlight()
        pairingAttempt = null
        sessionTokens = null
    }

    private class PairingAttempt(
        val pairingId: String,
        val code: String,
        val deviceName: String,
        val clientNonce: String,
        val completeKey: String,
        val claimKey: String,
    )

    companion object {
        const val DEFAULT_APP_VERSION = "0.1.0-preview"
        const val PLATFORM_ANDROID = "android"

        /**
         * Factory con il nome dispositivo iniziale già risolto dalla risorsa
         * `device_name_android_model` / `device_name_fallback` (vedi
         * MainActivity) e la versione app da `BuildConfig.VERSION_NAME`.
         */
        fun factory(
            initialDeviceName: String,
            appVersion: String = DEFAULT_APP_VERSION,
            apiProvider: (String) -> MyagentApi = { serverUrl -> HttpMyagentApi.create(serverUrl) },
        ): ViewModelProvider.Factory = viewModelFactory {
            initializer {
                OnboardingViewModel(
                    initialDeviceName = initialDeviceName,
                    appVersion = appVersion,
                    apiProvider = apiProvider,
                )
            }
        }
    }
}

private val ApiError.Problem.isRateLimitedCode: Boolean
    get() = code == "rate_limited" || code == "pairing_rate_limited"
