package com.myagent.android.onboarding

import com.myagent.android.api.ApiError
import com.myagent.android.api.ApiResult
import com.myagent.android.api.AuthTokensDto
import com.myagent.android.api.HealthResponse
import com.myagent.android.api.MyagentApi
import com.myagent.android.api.NetworkFailure
import com.myagent.android.api.PairingCompleteResultDto
import com.myagent.android.api.ServerUrlError
import kotlinx.coroutines.ExperimentalCoroutinesApi
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

/**
 * Test JVM del ViewModel con un [MyagentApi] fake: nessuna rete reale, ma
 * l'intera sequenza health → complete → attesa admin → claim/cancel è
 * esercitata, inclusi errori Problem/offline e il fatto che i token non
 * entrino mai nello stato UI.
 */
@OptIn(ExperimentalCoroutinesApi::class)
class OnboardingViewModelApiTest {

    @get:Rule
    val mainDispatcherRule = MainDispatcherRule()

    private class FakeMyagentApi : MyagentApi {
        var healthResult: ApiResult<HealthResponse> =
            ApiResult.Success(HealthResponse("ok", "0.1.0-preview", "1", 42))
        var completeResult: ApiResult<PairingCompleteResultDto> =
            ApiResult.Success(pendingResult())
        var claimResult: ApiResult<AuthTokensDto> = ApiResult.Success(tokensResult())
        var cancelResult: ApiResult<Unit> = ApiResult.Success(Unit)

        val healthCalls = mutableListOf<Unit>()
        val completeCalls = mutableListOf<CompleteCall>()
        val claimCalls = mutableListOf<ClaimCall>()
        val cancelCalls = mutableListOf<CancelCall>()
        var closeCount = 0

        override suspend fun health(): ApiResult<HealthResponse> {
            healthCalls += Unit
            return healthResult
        }

        override suspend fun pairingComplete(
            pairingId: String,
            code: String,
            deviceName: String,
            platform: String,
            appVersion: String,
            clientNonce: String,
            idempotencyKey: String,
        ): ApiResult<PairingCompleteResultDto> {
            completeCalls += CompleteCall(
                pairingId = pairingId,
                code = code,
                deviceName = deviceName,
                platform = platform,
                appVersion = appVersion,
                clientNonce = clientNonce,
                idempotencyKey = idempotencyKey,
            )
            return completeResult
        }

        override suspend fun pairingClaim(
            pairingId: String,
            code: String,
            clientNonce: String,
            idempotencyKey: String,
        ): ApiResult<AuthTokensDto> {
            claimCalls += ClaimCall(pairingId, code, clientNonce, idempotencyKey)
            return claimResult
        }

        override suspend fun pairingCancel(
            pairingId: String,
            code: String?,
            clientNonce: String?,
            idempotencyKey: String?,
        ): ApiResult<Unit> {
            cancelCalls += CancelCall(pairingId, code, clientNonce)
            return cancelResult
        }

        override suspend fun refresh(
            refreshToken: String,
            idempotencyKey: String?,
        ): ApiResult<AuthTokensDto> = ApiResult.Failure(ApiError.InvalidConfiguration("refresh non usato nei test"))

        override fun close() {
            closeCount += 1
        }
    }

    private data class CompleteCall(
        val pairingId: String,
        val code: String,
        val deviceName: String,
        val platform: String,
        val appVersion: String,
        val clientNonce: String,
        val idempotencyKey: String,
    )

    private data class ClaimCall(
        val pairingId: String,
        val code: String,
        val clientNonce: String,
        val idempotencyKey: String,
    )

    private data class CancelCall(
        val pairingId: String,
        val code: String?,
        val clientNonce: String?,
    )

    private inner class Harness {
        val api = FakeMyagentApi()
        var apiProviderCalls = 0
        var nonceCounter = 0
        var keyCounter = 0
        val viewModel = OnboardingViewModel(
            initialDeviceName = "Android · Pixel 8",
            appVersion = "0.1.0-preview",
            apiProvider = {
                apiProviderCalls += 1
                api
            },
            nonceGenerator = { "nonce-${++nonceCounter}-abcdef" },
            idempotencyKeyGenerator = { "idem-${++keyCounter}" },
        )

        fun advance() {
            mainDispatcherRule.dispatcher.scheduler.advanceUntilIdle()
        }

        fun verify() {
            viewModel.onVerifyConnection()
            advance()
        }
    }

    // --- percorso anteprima ---

    @Test
    fun `continuing to verification stays preview and opens no connection`() {
        val h = Harness()
        h.viewModel.reachVerification()

        assertEquals(0, h.apiProviderCalls)
        assertTrue(h.viewModel.uiState.value.isPreviewOnly)
        assertEquals(HealthCheckState.NotChecked, h.viewModel.uiState.value.health)
        assertTrue(h.api.healthCalls.isEmpty())

        h.viewModel.onContinue()
        assertEquals(OnboardingStep.SUMMARY, h.viewModel.uiState.value.step)
        assertTrue(h.viewModel.uiState.value.isPreviewOnly)
        assertTrue(h.api.healthCalls.isEmpty())
        assertTrue(h.api.completeCalls.isEmpty())
    }

    @Test
    fun `invalid server url never reaches the api`() {
        val h = Harness()
        h.viewModel.onServerUrlChange("http://192.168.1.10:8765")
        h.viewModel.onContinue()
        h.viewModel.onVerifyConnection()
        h.advance()

        val state = h.viewModel.uiState.value
        assertEquals(OnboardingStep.SERVER, state.step)
        assertEquals(ServerUrlError.INSECURE_REMOTE, state.serverUrlError)
        assertEquals(HealthCheckState.NotChecked, state.health)
        assertEquals(0, h.apiProviderCalls)
        assertTrue(h.api.healthCalls.isEmpty())
        assertTrue(state.isPreviewOnly)
    }

    // --- health ---

    @Test
    fun `health success is shown and with pairing id complete waits for admin`() {
        val h = Harness()
        h.viewModel.reachVerification()
        h.verify()

        val state = h.viewModel.uiState.value
        assertEquals(HealthCheckState.Available("0.1.0-preview", "1", 42), state.health)
        assertEquals(PairingStage.WAITING_CONFIRMATION, state.pairing.stage)
        assertEquals(PAIRING_ID, state.pairing.pairingId)
        assertEquals("2026-12-21T12:00:00Z", state.pairing.expiresAt)
        assertNull(state.pairing.error)
        assertTrue(state.isPreviewOnly)

        assertEquals(1, h.api.healthCalls.size)
        assertEquals(1, h.api.completeCalls.size)
        assertTrue(h.api.claimCalls.isEmpty())
        assertTrue(h.api.cancelCalls.isEmpty())
        assertEquals(1, h.api.closeCount)

        val complete = h.api.completeCalls.single()
        assertEquals(PAIRING_ID, complete.pairingId)
        assertEquals(CODE_NORMALIZED, complete.code)
        assertEquals("Android · Pixel 8", complete.deviceName)
        assertEquals("android", complete.platform)
        assertEquals("0.1.0-preview", complete.appVersion)
        assertEquals("nonce-1-abcdef", complete.clientNonce)
        assertEquals("idem-1", complete.idempotencyKey)
        assertEquals(2, h.keyCounter)
    }

    @Test
    fun `health offline skips pairing and reports the offline error`() {
        val h = Harness()
        h.api.healthResult = ApiResult.Failure(ApiError.Network(NetworkFailure.OFFLINE))
        h.viewModel.reachVerification()
        h.verify()

        val state = h.viewModel.uiState.value
        assertEquals(HealthCheckState.Failed(ApiError.Network(NetworkFailure.OFFLINE)), state.health)
        assertEquals(PairingStage.IDLE, state.pairing.stage)
        assertTrue(state.isPreviewOnly)
        assertTrue(h.api.completeCalls.isEmpty())
        assertEquals(1, h.api.closeCount)
    }

    @Test
    fun `verify without pairing id only checks health`() {
        val h = Harness()
        h.viewModel.reachVerification(pairingId = null)
        h.verify()

        val state = h.viewModel.uiState.value
        assertTrue(state.health is HealthCheckState.Available)
        assertEquals(PairingStage.IDLE, state.pairing.stage)
        assertTrue(state.isPreviewOnly)
        assertEquals(1, h.api.healthCalls.size)
        assertTrue(h.api.completeCalls.isEmpty())
    }

    // --- complete ---

    @Test
    fun `complete problem failure marks pairing failed and keeps the preview`() {
        val h = Harness()
        h.api.completeResult = ApiResult.Failure(
            ApiError.Problem(
                status = 410,
                code = "pairing_expired",
                title = "Pairing scaduto",
                detail = "Sessione di pairing scaduta.",
                action = "Chiedi un nuovo codice all'admin.",
                traceId = "tr_01",
            ),
        )
        h.viewModel.reachVerification()
        h.verify()

        val state = h.viewModel.uiState.value
        assertTrue(state.health is HealthCheckState.Available)
        assertEquals(PairingStage.FAILED, state.pairing.stage)
        val error = state.pairing.error as ApiError.Problem
        assertEquals(410, error.status)
        assertEquals("pairing_expired", error.code)
        assertEquals("Sessione di pairing scaduta.", error.detail)
        assertTrue(state.isPreviewOnly)

        h.viewModel.onContinue()
        assertEquals(OnboardingStep.SUMMARY, h.viewModel.uiState.value.step)
        assertTrue(h.viewModel.uiState.value.isPreviewOnly)
    }

    @Test
    fun `complete answered pairing pending maps to waiting without a token`() {
        val h = Harness()
        h.api.completeResult = ApiResult.Failure(
            ApiError.Problem(status = 409, code = "pairing_pending", detail = "Già in attesa."),
        )
        h.viewModel.reachVerification()
        h.verify()

        val state = h.viewModel.uiState.value
        assertEquals(PairingStage.WAITING_CONFIRMATION, state.pairing.stage)
        assertEquals(PAIRING_ID, state.pairing.pairingId)
        assertNull(state.pairing.error)
        assertTrue(state.isPreviewOnly)
    }

    @Test
    fun `complete with require confirmation false emits tokens and marks paired via complete`() {
        val h = Harness()
        h.api.completeResult = ApiResult.Success(pairedResult())
        h.viewModel.reachVerification()
        h.verify()

        val state = h.viewModel.uiState.value
        assertEquals(PairingStage.PAIRED, state.pairing.stage)
        assertEquals(PairedVia.COMPLETE, state.pairing.pairedVia)
        assertEquals("dev_01", state.pairing.deviceId)
        assertFalse(state.isPreviewOnly)
        assertTrue(h.api.claimCalls.isEmpty())
        assertFalse(state.toString().contains(ACCESS_TOKEN))
        assertFalse(state.toString().contains(REFRESH_TOKEN))
    }

    // --- claim ---

    @Test
    fun `claim after admin confirmation marks paired and keeps tokens out of ui state`() {
        val h = Harness()
        h.viewModel.reachVerification()
        h.verify()
        assertEquals(PairingStage.WAITING_CONFIRMATION, h.viewModel.uiState.value.pairing.stage)

        h.viewModel.onCheckConfirmation()
        h.advance()

        val state = h.viewModel.uiState.value
        assertEquals(PairingStage.PAIRED, state.pairing.stage)
        assertEquals(PairedVia.CLAIM, state.pairing.pairedVia)
        assertEquals("dev_01", state.pairing.deviceId)
        assertFalse(state.isPreviewOnly)
        assertTrue(state.health is HealthCheckState.Available)

        val claim = h.api.claimCalls.single()
        assertEquals(PAIRING_ID, claim.pairingId)
        assertEquals(CODE_NORMALIZED, claim.code)
        assertEquals("nonce-1-abcdef", claim.clientNonce)
        assertEquals("idem-2", claim.idempotencyKey)

        // Nessun token nello stato UI né nel suo toString.
        val stateText = state.toString()
        assertFalse(stateText.contains(ACCESS_TOKEN))
        assertFalse(stateText.contains(REFRESH_TOKEN))

        h.viewModel.onContinue()
        assertEquals(OnboardingStep.SUMMARY, h.viewModel.uiState.value.step)
        assertFalse(h.viewModel.uiState.value.isPreviewOnly)
    }

    @Test
    fun `claim before admin confirmation stays waiting without error`() {
        val h = Harness()
        h.api.claimResult = ApiResult.Failure(
            ApiError.Problem(
                status = 409,
                code = "pairing_not_confirmed",
                title = "Pairing non confermato",
                detail = "Il pairing non è ancora stato confermato da un dispositivo admin.",
            ),
        )
        h.viewModel.reachVerification()
        h.verify()
        h.viewModel.onCheckConfirmation()
        h.advance()

        val state = h.viewModel.uiState.value
        assertEquals(PairingStage.WAITING_CONFIRMATION, state.pairing.stage)
        assertNull(state.pairing.error)
        assertFalse(state.pairing.isRequestInFlight)
        assertTrue(state.isPreviewOnly)
        assertEquals(1, h.api.claimCalls.size)
    }

    @Test
    fun `claim network error keeps waiting and exposes the offline error`() {
        val h = Harness()
        h.api.claimResult = ApiResult.Failure(ApiError.Network(NetworkFailure.OFFLINE))
        h.viewModel.reachVerification()
        h.verify()
        h.viewModel.onCheckConfirmation()
        h.advance()

        val state = h.viewModel.uiState.value
        assertEquals(PairingStage.WAITING_CONFIRMATION, state.pairing.stage)
        assertEquals(ApiError.Network(NetworkFailure.OFFLINE), state.pairing.error)
        assertFalse(state.pairing.isRequestInFlight)
        assertTrue(state.isPreviewOnly)
    }

    @Test
    fun `claim expired problem marks pairing failed`() {
        val h = Harness()
        h.api.claimResult = ApiResult.Failure(
            ApiError.Problem(status = 410, code = "pairing_expired", detail = "Sessione scaduta."),
        )
        h.viewModel.reachVerification()
        h.verify()
        h.viewModel.onCheckConfirmation()
        h.advance()

        val state = h.viewModel.uiState.value
        assertEquals(PairingStage.FAILED, state.pairing.stage)
        assertEquals("pairing_expired", (state.pairing.error as ApiError.Problem).code)
        assertTrue(state.isPreviewOnly)
    }

    @Test
    fun `verify when already paired only rechecks health`() {
        val h = Harness()
        h.viewModel.reachVerification()
        h.verify()
        h.viewModel.onCheckConfirmation()
        h.advance()
        assertFalse(h.viewModel.uiState.value.isPreviewOnly)

        h.api.healthResult = ApiResult.Failure(ApiError.Network(NetworkFailure.TLS))
        h.verify()

        val state = h.viewModel.uiState.value
        assertEquals(HealthCheckState.Failed(ApiError.Network(NetworkFailure.TLS)), state.health)
        assertEquals(PairingStage.PAIRED, state.pairing.stage)
        assertEquals(PairedVia.CLAIM, state.pairing.pairedVia)
        assertFalse(state.isPreviewOnly)
        assertEquals(1, h.api.completeCalls.size)
    }

    // --- cancel ---

    @Test
    fun `cancel pairing posts code and nonce and emits no tokens`() {
        val h = Harness()
        h.viewModel.reachVerification()
        h.verify()
        h.viewModel.onCancelPairing()
        h.advance()

        val state = h.viewModel.uiState.value
        assertEquals(PairingStage.CANCELLED, state.pairing.stage)
        assertNull(state.pairing.error)
        assertTrue(state.isPreviewOnly)
        val cancel = h.api.cancelCalls.single()
        assertEquals(PAIRING_ID, cancel.pairingId)
        assertEquals(CODE_NORMALIZED, cancel.code)
        assertEquals("nonce-1-abcdef", cancel.clientNonce)
        assertTrue(h.api.claimCalls.isEmpty())
        assertEquals(2, h.api.closeCount)
    }

    @Test
    fun `cancel network error keeps waiting and exposes the error`() {
        val h = Harness()
        h.api.cancelResult = ApiResult.Failure(ApiError.Network(NetworkFailure.OFFLINE))
        h.viewModel.reachVerification()
        h.verify()
        h.viewModel.onCancelPairing()
        h.advance()

        val state = h.viewModel.uiState.value
        assertEquals(PairingStage.WAITING_CONFIRMATION, state.pairing.stage)
        assertEquals(ApiError.Network(NetworkFailure.OFFLINE), state.pairing.error)
        assertTrue(state.isPreviewOnly)
    }

    // --- retry e invalidazione ---

    @Test
    fun `retry after network error reuses nonce and idempotency keys`() {
        val h = Harness()
        h.api.completeResult = ApiResult.Failure(ApiError.Network(NetworkFailure.OFFLINE))
        h.viewModel.reachVerification()
        h.verify()

        val first = h.api.completeCalls.single()
        assertEquals(PairingStage.FAILED, h.viewModel.uiState.value.pairing.stage)
        assertEquals(1, h.nonceCounter)
        assertEquals(2, h.keyCounter)

        h.api.completeResult = ApiResult.Success(pendingResult())
        h.verify()

        assertEquals(2, h.api.completeCalls.size)
        val second = h.api.completeCalls[1]
        assertEquals(first.clientNonce, second.clientNonce)
        assertEquals(first.idempotencyKey, second.idempotencyKey)
        assertEquals(first.code, second.code)
        assertEquals(1, h.nonceCounter)
        assertEquals(2, h.keyCounter)
        assertEquals(PairingStage.WAITING_CONFIRMATION, h.viewModel.uiState.value.pairing.stage)
    }

    @Test
    fun `editing the pairing code invalidates the attempt and generates new secrets`() {
        val h = Harness()
        h.viewModel.reachVerification()
        h.verify()
        val first = h.api.completeCalls.single()

        // Si torna al passo precedente per cambiare il codice (l'UI non mostra
        // il campo codice nella schermata di verifica).
        h.viewModel.onBack()
        assertEquals(OnboardingStep.PAIRING, h.viewModel.uiState.value.step)
        h.viewModel.onPairingCodeChange("ABCD-EFGH")
        assertEquals(PairingStage.IDLE, h.viewModel.uiState.value.pairing.stage)
        assertTrue(h.viewModel.uiState.value.isPreviewOnly)
        h.viewModel.onContinue()
        h.api.completeResult = ApiResult.Success(pendingResult())
        h.verify()

        assertEquals(2, h.api.completeCalls.size)
        val second = h.api.completeCalls[1]
        assertEquals("ABCDEFGH", second.code)
        assertTrue(first.clientNonce != second.clientNonce)
        assertTrue(first.idempotencyKey != second.idempotencyKey)
        assertEquals(2, h.nonceCounter)
        assertEquals(4, h.keyCounter)
    }

    @Test
    fun `restart clears in-memory tokens and returns to preview`() {
        val h = Harness()
        h.viewModel.reachVerification()
        h.verify()
        h.viewModel.onCheckConfirmation()
        h.advance()
        assertFalse(h.viewModel.uiState.value.isPreviewOnly)

        h.viewModel.onRestart()
        val state = h.viewModel.uiState.value
        assertEquals(OnboardingStep.SERVER, state.step)
        assertTrue(state.isPreviewOnly)
        assertEquals(HealthCheckState.NotChecked, state.health)
        assertEquals(PairingStage.IDLE, state.pairing.stage)
        assertEquals("", state.pairingCodeInput)
        assertEquals("", state.pairingIdInput)
        assertNull(state.normalizedServerUrl)
        assertEquals("Android · Pixel 8", state.deviceNameInput)
    }

    @Test
    fun `in-flight verify exposes checking state before completion`() {
        val h = Harness()
        h.viewModel.reachVerification()
        // Il dispatcher di test non esegue subito la coroutine: lo stato
        // "in corso" è osservabile prima di advance().
        h.viewModel.onVerifyConnection()
        val checking = h.viewModel.uiState.value
        assertEquals(HealthCheckState.Checking, checking.health)
        assertTrue(checking.isCheckingConnection)
        // Una seconda pressione mentre la prima è in corso viene ignorata.
        h.viewModel.onVerifyConnection()
        h.advance()
        assertEquals(1, h.api.healthCalls.size)
        assertEquals(1, h.api.completeCalls.size)
        assertFalse(h.viewModel.uiState.value.isCheckingConnection)
    }

    @Test
    fun `editing pairing fields while a verify is in flight cancels it and clears checking`() {
        val h = Harness()
        h.viewModel.reachVerification()
        h.viewModel.onVerifyConnection()
        assertTrue(h.viewModel.uiState.value.isCheckingConnection)

        h.viewModel.onBack()
        h.viewModel.onPairingCodeChange("ABCD-EFGH")

        val state = h.viewModel.uiState.value
        assertEquals(HealthCheckState.NotChecked, state.health)
        assertEquals(PairingStage.IDLE, state.pairing.stage)
        assertFalse(state.isCheckingConnection)

        h.advance()
        // La richiesta cancellata non aggiorna più lo stato.
        assertEquals(HealthCheckState.NotChecked, h.viewModel.uiState.value.health)
        assertEquals(PairingStage.IDLE, h.viewModel.uiState.value.pairing.stage)
        assertTrue(h.api.healthCalls.isEmpty())
        assertTrue(h.api.completeCalls.isEmpty())
    }
}

private const val PAIRING_ID = "pair_01HZX"
private const val CODE_DISPLAY = "K7M2-Q9XD"
private const val CODE_NORMALIZED = "K7M2Q9XD"
private const val ACCESS_TOKEN = "access-secret-token"
private const val REFRESH_TOKEN = "refresh-secret-token"

private fun pendingResult(pairingId: String = PAIRING_ID) = PairingCompleteResultDto(
    status = "pending_confirmation",
    pairingId = pairingId,
    expiresAt = "2026-12-21T12:00:00Z",
)

private fun pairedResult() = PairingCompleteResultDto(
    status = "paired",
    pairingId = PAIRING_ID,
    expiresAt = "2026-12-21T12:00:00Z",
    deviceId = "dev_01",
    accessToken = ACCESS_TOKEN,
    refreshToken = REFRESH_TOKEN,
    tokenType = "Bearer",
    expiresIn = 900,
)

private fun tokensResult() = AuthTokensDto(
    deviceId = "dev_01",
    accessToken = ACCESS_TOKEN,
    refreshToken = REFRESH_TOKEN,
    tokenType = "Bearer",
    expiresIn = 900,
    serverVersion = "0.1.0-preview",
    scopes = listOf("read", "write"),
)

private fun OnboardingViewModel.reachVerification(
    pairingId: String? = PAIRING_ID,
    code: String = CODE_DISPLAY,
) {
    onServerUrlChange(DEFAULT_SERVER_URL)
    onContinue()
    onDeviceNameChange("Android · Pixel 8")
    onPairingCodeChange(code)
    if (pairingId != null) onPairingIdChange(pairingId)
    onContinue()
    assertEquals(OnboardingStep.VERIFICATION, uiState.value.step)
}
