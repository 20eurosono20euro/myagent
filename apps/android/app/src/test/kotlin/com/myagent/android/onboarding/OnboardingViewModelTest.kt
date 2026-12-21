package com.myagent.android.onboarding

import com.myagent.android.api.ServerUrlError
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Test JVM del ViewModel: nessun Android SDK, nessuna rete.
 * Il ViewModel non usa coroutine scope né dispatcher, quindi non serve un
 * Main dispatcher di test.
 */
class OnboardingViewModelTest {

    private fun viewModel(deviceName: String = "Android · Pixel 8") =
        OnboardingViewModel(initialDeviceName = deviceName)

    private fun OnboardingViewModel.reachPairing(url: String = DEFAULT_SERVER_URL) {
        onServerUrlChange(url)
        onContinue()
        assertEquals(OnboardingStep.PAIRING, uiState.value.step)
    }

    private fun OnboardingViewModel.reachVerification() {
        reachPairing()
        onPairingCodeChange("K7M2-Q9XD")
        onContinue()
        assertEquals(OnboardingStep.VERIFICATION, uiState.value.step)
    }

    @Test
    fun `initial state is server step in preview mode`() {
        val state = viewModel().uiState.value
        assertEquals(OnboardingStep.SERVER, state.step)
        assertEquals(DEFAULT_SERVER_URL, state.serverUrlInput)
        assertEquals("Android · Pixel 8", state.deviceNameInput)
        assertEquals("", state.pairingCodeInput)
        assertNull(state.serverUrlError)
        assertNull(state.normalizedServerUrl)
        assertNull(state.pairingCodeError)
        assertNull(state.deviceNameError)
        assertTrue(state.isPreviewOnly)
        assertEquals(1, state.stepNumber)
    }

    @Test
    fun `initial device name is trimmed`() {
        val state = viewModel(deviceName = "  Android · Pixel 8  ").uiState.value
        assertEquals("Android · Pixel 8", state.deviceNameInput)
    }

    @Test
    fun `too long initial device name is truncated`() {
        val state = viewModel(deviceName = "x".repeat(MAX_DEVICE_NAME_LENGTH + 10)).uiState.value
        assertEquals(MAX_DEVICE_NAME_LENGTH, state.deviceNameInput.length)
    }

    @Test
    fun `invalid server url stays on server step and exposes the error`() {
        val vm = viewModel()
        vm.onServerUrlChange("http://192.168.1.10:8765")
        vm.onContinue()

        val state = vm.uiState.value
        assertEquals(OnboardingStep.SERVER, state.step)
        assertEquals(ServerUrlError.INSECURE_REMOTE, state.serverUrlError)
        assertNull(state.normalizedServerUrl)
        assertTrue(state.isPreviewOnly)
    }

    @Test
    fun `editing the server url clears its error`() {
        val vm = viewModel()
        vm.onServerUrlChange("")
        vm.onContinue()
        assertEquals(ServerUrlError.EMPTY, vm.uiState.value.serverUrlError)

        vm.onServerUrlChange("https://example.com")
        assertNull(vm.uiState.value.serverUrlError)
    }

    @Test
    fun `valid server url advances to pairing and stores the normalized url`() {
        val vm = viewModel()
        vm.onServerUrlChange("  HTTPS://Example.com/  ")
        vm.onContinue()

        val state = vm.uiState.value
        assertEquals(OnboardingStep.PAIRING, state.step)
        assertEquals("https://example.com", state.normalizedServerUrl)
        assertNull(state.serverUrlError)
        assertEquals(2, state.stepNumber)
    }

    @Test
    fun `pairing step requires both code and device name`() {
        val vm = viewModel()
        vm.reachPairing()
        vm.onDeviceNameChange("   ")
        vm.onPairingCodeChange("")
        vm.onContinue()

        val state = vm.uiState.value
        assertEquals(OnboardingStep.PAIRING, state.step)
        assertEquals(DeviceNameError.EMPTY, state.deviceNameError)
        assertEquals(PairingCodeError.EMPTY, state.pairingCodeError)
        assertTrue(state.isPreviewOnly)
    }

    @Test
    fun `pairing step reports only the invalid field`() {
        val vm = viewModel()
        vm.reachPairing()
        vm.onPairingCodeChange("K7M2-Q9X0")
        vm.onContinue()

        val state = vm.uiState.value
        assertEquals(OnboardingStep.PAIRING, state.step)
        assertNull(state.deviceNameError)
        assertEquals(PairingCodeError.INVALID_CHARACTERS, state.pairingCodeError)
    }

    @Test
    fun `editing fields clears their errors`() {
        val vm = viewModel()
        vm.reachPairing()
        vm.onPairingCodeChange("bad")
        vm.onContinue()
        assertEquals(PairingCodeError.INVALID_LENGTH, vm.uiState.value.pairingCodeError)

        vm.onPairingCodeChange("K7M2-Q9XD")
        assertNull(vm.uiState.value.pairingCodeError)
    }

    @Test
    fun `valid pairing input advances to verification and normalizes values`() {
        val vm = viewModel()
        vm.reachPairing()
        vm.onDeviceNameChange("  Pixel 8  ")
        vm.onPairingCodeChange("k7m2 q9xd")
        vm.onContinue()

        val state = vm.uiState.value
        assertEquals(OnboardingStep.VERIFICATION, state.step)
        assertEquals("Pixel 8", state.deviceNameInput)
        assertEquals("K7M2-Q9XD", state.pairingCodeInput)
        assertNull(state.deviceNameError)
        assertNull(state.pairingCodeError)
        assertEquals(3, state.stepNumber)
        assertTrue(state.isPreviewOnly)
    }

    @Test
    fun `continue from verification opens the local preview summary`() {
        val vm = viewModel()
        vm.reachVerification()
        vm.onContinue()

        val state = vm.uiState.value
        assertEquals(OnboardingStep.SUMMARY, state.step)
        assertNull(state.stepNumber)
        assertTrue(state.isPreviewOnly)
        // Il riepilogo conserva solo i dati locali, non un esito di pairing.
        assertEquals(DEFAULT_SERVER_URL, state.normalizedServerUrl)
        assertEquals("Android · Pixel 8", state.deviceNameInput)
    }

    @Test
    fun `continue on summary does nothing`() {
        val vm = viewModel()
        vm.reachVerification()
        vm.onContinue()
        val before = vm.uiState.value
        vm.onContinue()
        assertEquals(before, vm.uiState.value)
    }

    @Test
    fun `preview mode is always true along the whole flow`() {
        val vm = viewModel()
        assertTrue(vm.uiState.value.isPreviewOnly)
        vm.reachPairing()
        assertTrue(vm.uiState.value.isPreviewOnly)
        vm.onPairingCodeChange("K7M2-Q9XD")
        vm.onContinue()
        assertTrue(vm.uiState.value.isPreviewOnly)
        vm.onContinue()
        assertTrue(vm.uiState.value.isPreviewOnly)
    }

    @Test
    fun `back walks the flow backwards`() {
        val vm = viewModel()
        vm.reachVerification()
        vm.onContinue()
        assertEquals(OnboardingStep.SUMMARY, vm.uiState.value.step)

        vm.onBack()
        assertEquals(OnboardingStep.VERIFICATION, vm.uiState.value.step)
        vm.onBack()
        assertEquals(OnboardingStep.PAIRING, vm.uiState.value.step)
        vm.onBack()
        assertEquals(OnboardingStep.SERVER, vm.uiState.value.step)
        vm.onBack()
        assertEquals(OnboardingStep.SERVER, vm.uiState.value.step)
    }

    @Test
    fun `back clears errors but keeps typed values`() {
        val vm = viewModel()
        vm.reachPairing()
        vm.onPairingCodeChange("bad")
        vm.onContinue()
        assertEquals(PairingCodeError.INVALID_LENGTH, vm.uiState.value.pairingCodeError)

        vm.onBack()
        val state = vm.uiState.value
        assertEquals(OnboardingStep.SERVER, state.step)
        assertNull(state.serverUrlError)
        assertNull(state.deviceNameError)
        assertNull(state.pairingCodeError)
        assertEquals("bad", state.pairingCodeInput)
        assertEquals(DEFAULT_SERVER_URL, state.serverUrlInput)
    }

    @Test
    fun `restart from summary resets the flow and restores the initial device name`() {
        val vm = viewModel()
        vm.onServerUrlChange("https://example.com")
        vm.onContinue()
        vm.onDeviceNameChange("Telefono di prova")
        vm.onPairingCodeChange("K7M2-Q9XD")
        vm.onContinue()
        vm.onContinue()
        assertEquals(OnboardingStep.SUMMARY, vm.uiState.value.step)

        vm.onRestart()
        val state = vm.uiState.value
        assertEquals(OnboardingStep.SERVER, state.step)
        assertEquals(DEFAULT_SERVER_URL, state.serverUrlInput)
        assertEquals("Android · Pixel 8", state.deviceNameInput)
        assertEquals("", state.pairingCodeInput)
        assertNull(state.normalizedServerUrl)
        assertNull(state.serverUrlError)
        assertNull(state.deviceNameError)
        assertNull(state.pairingCodeError)
        assertFalse(state.step == OnboardingStep.SUMMARY)
    }
}
