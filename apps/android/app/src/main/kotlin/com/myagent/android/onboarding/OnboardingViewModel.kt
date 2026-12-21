package com.myagent.android.onboarding

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update

/**
 * ViewModel dell'onboarding in anteprima.
 *
 * Non ha dipendenze di rete né di persistenza: traduce input e intenzioni
 * dell'utente in [OnboardingUiState]. "Continua" esegue solo validazioni
 * locali; nessun pairing viene dichiarato riuscito.
 */
class OnboardingViewModel(
    initialDeviceName: String,
) : ViewModel() {

    private val initialDeviceName: String = initialDeviceName
        .trim()
        .take(MAX_DEVICE_NAME_LENGTH)

    private val _uiState = MutableStateFlow(
        OnboardingUiState(deviceNameInput = this.initialDeviceName),
    )
    val uiState: StateFlow<OnboardingUiState> = _uiState.asStateFlow()

    fun onServerUrlChange(value: String) {
        _uiState.update { it.copy(serverUrlInput = value, serverUrlError = null) }
    }

    fun onDeviceNameChange(value: String) {
        _uiState.update { it.copy(deviceNameInput = value, deviceNameError = null) }
    }

    fun onPairingCodeChange(value: String) {
        _uiState.update { it.copy(pairingCodeInput = value, pairingCodeError = null) }
    }

    /**
     * Azione del pulsante "Continua": valida il passo corrente e, se valido,
     * avanza. Dal passo di verifica porta al riepilogo "Anteprima locale".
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
                )
                OnboardingStep.VERIFICATION -> state.copy(
                    step = OnboardingStep.PAIRING,
                    deviceNameError = null,
                    pairingCodeError = null,
                )
                OnboardingStep.SUMMARY -> state.copy(step = OnboardingStep.VERIFICATION)
            }
        }
    }

    /** Riporta l'onboarding all'inizio, dimenticando URL e codice inseriti. */
    fun onRestart() {
        _uiState.value = OnboardingUiState(deviceNameInput = initialDeviceName)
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
        val deviceNameError = (device as? DeviceNameValidation.Invalid)?.error
        val pairingCodeError = (code as? PairingCodeValidation.Invalid)?.error

        if (deviceNameError != null || pairingCodeError != null) {
            _uiState.update {
                it.copy(
                    deviceNameError = deviceNameError,
                    pairingCodeError = pairingCodeError,
                )
            }
            return
        }

        val validDevice = device as DeviceNameValidation.Valid
        val validCode = code as PairingCodeValidation.Valid
        _uiState.update {
            it.copy(
                step = OnboardingStep.VERIFICATION,
                deviceNameInput = validDevice.normalizedName,
                pairingCodeInput = validCode.displayCode,
                deviceNameError = null,
                pairingCodeError = null,
            )
        }
    }

    companion object {
        /**
         * Factory con il nome dispositivo iniziale già risolto dalla risorsa
         * `device_name_android_model` / `device_name_fallback` (vedi MainActivity).
         */
        fun factory(initialDeviceName: String): ViewModelProvider.Factory = viewModelFactory {
            initializer {
                OnboardingViewModel(initialDeviceName = initialDeviceName)
            }
        }
    }
}
