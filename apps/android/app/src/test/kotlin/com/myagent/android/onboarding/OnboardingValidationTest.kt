package com.myagent.android.onboarding

import com.myagent.android.api.ServerUrlError
import com.myagent.android.api.ServerUrlValidation
import com.myagent.android.api.ServerUrlValidator
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class OnboardingValidationTest {

    // --- URL del server ---

    @Test
    fun `default server url is valid and normalized`() {
        assertEquals(
            ServerUrlValidation.Valid("http://127.0.0.1:8765"),
            ServerUrlValidator.validate(DEFAULT_SERVER_URL),
        )
    }

    @Test
    fun `https tailnet url is accepted and normalized`() {
        assertEquals(
            ServerUrlValidation.Valid("https://fedora.tailnet.ts.net"),
            ServerUrlValidator.validate("  HTTPS://Fedora.Tailnet.ts.net/  "),
        )
    }

    @Test
    fun `https url with path keeps path without trailing slash`() {
        assertEquals(
            ServerUrlValidation.Valid("https://example.com:8443/myagent"),
            ServerUrlValidator.validate("https://example.com:8443/myagent/"),
        )
    }

    @Test
    fun `default ports are removed during normalization`() {
        assertEquals(
            ServerUrlValidation.Valid("https://example.com"),
            ServerUrlValidator.validate("https://example.com:443"),
        )
        assertEquals(
            ServerUrlValidation.Valid("http://localhost"),
            ServerUrlValidator.validate("http://localhost:80"),
        )
    }

    @Test
    fun `loopback http is accepted for preview`() {
        assertEquals(
            ServerUrlValidation.Valid("http://localhost:8765"),
            ServerUrlValidator.validate("http://localhost:8765"),
        )
        assertEquals(
            ServerUrlValidation.Valid("http://[::1]:8765"),
            ServerUrlValidator.validate("http://[::1]:8765"),
        )
    }

    @Test
    fun `plain http is rejected for non loopback hosts`() {
        assertEquals(
            ServerUrlValidation.Invalid(ServerUrlError.INSECURE_REMOTE),
            ServerUrlValidator.validate("http://192.168.1.10:8765"),
        )
        assertEquals(
            ServerUrlValidation.Invalid(ServerUrlError.INSECURE_REMOTE),
            ServerUrlValidator.validate("http://localhost.evil.example:8765"),
        )
    }

    @Test
    fun `empty or blank url is rejected`() {
        assertEquals(
            ServerUrlValidation.Invalid(ServerUrlError.EMPTY),
            ServerUrlValidator.validate("   "),
        )
    }

    @Test
    fun `invalid syntax is rejected`() {
        assertEquals(
            ServerUrlValidation.Invalid(ServerUrlError.INVALID_FORMAT),
            ServerUrlValidator.validate("not a url"),
        )
        assertEquals(
            ServerUrlValidation.Invalid(ServerUrlError.INVALID_FORMAT),
            ServerUrlValidator.validate("https://"),
        )
    }

    @Test
    fun `non http schemes are rejected`() {
        assertEquals(
            ServerUrlValidation.Invalid(ServerUrlError.INVALID_SCHEME),
            ServerUrlValidator.validate("ftp://example.com"),
        )
        assertEquals(
            ServerUrlValidation.Invalid(ServerUrlError.INVALID_SCHEME),
            ServerUrlValidator.validate("example.com"),
        )
    }

    @Test
    fun `missing host is rejected`() {
        assertEquals(
            ServerUrlValidation.Invalid(ServerUrlError.MISSING_HOST),
            ServerUrlValidator.validate("https:///path"),
        )
    }

    @Test
    fun `credentials in url are rejected`() {
        assertEquals(
            ServerUrlValidation.Invalid(ServerUrlError.USER_INFO_NOT_ALLOWED),
            ServerUrlValidator.validate("https://user:pass@example.com"),
        )
    }

    @Test
    fun `query and fragment are rejected`() {
        assertEquals(
            ServerUrlValidation.Invalid(ServerUrlError.QUERY_OR_FRAGMENT_NOT_ALLOWED),
            ServerUrlValidator.validate("https://example.com?x=1"),
        )
        assertEquals(
            ServerUrlValidation.Invalid(ServerUrlError.QUERY_OR_FRAGMENT_NOT_ALLOWED),
            ServerUrlValidator.validate("https://example.com#frag"),
        )
    }

    @Test
    fun `port outside range is rejected`() {
        assertEquals(
            ServerUrlValidation.Invalid(ServerUrlError.INVALID_PORT),
            ServerUrlValidator.validate("https://example.com:70000"),
        )
        assertEquals(
            ServerUrlValidation.Invalid(ServerUrlError.INVALID_PORT),
            ServerUrlValidator.validate("http://127.0.0.1:0"),
        )
    }

    // --- Codice di pairing ---

    @Test
    fun `pairing code is normalized and formatted`() {
        assertEquals(
            PairingCodeValidation.Valid(normalizedCode = "K7M2Q9XD", displayCode = "K7M2-Q9XD"),
            PairingCodeValidator.validate(" k7m2 q9xd "),
        )
        assertEquals(
            PairingCodeValidation.Valid(normalizedCode = "K7M2Q9XD", displayCode = "K7M2-Q9XD"),
            PairingCodeValidator.validate("K7M2-Q9XD"),
        )
    }

    @Test
    fun `empty pairing code is rejected`() {
        assertEquals(
            PairingCodeValidation.Invalid(PairingCodeError.EMPTY),
            PairingCodeValidator.validate("  "),
        )
    }

    @Test
    fun `pairing code with wrong length is rejected`() {
        assertEquals(
            PairingCodeValidation.Invalid(PairingCodeError.INVALID_LENGTH),
            PairingCodeValidator.validate("K7M2-Q9X"),
        )
        assertEquals(
            PairingCodeValidation.Invalid(PairingCodeError.INVALID_LENGTH),
            PairingCodeValidator.validate("K7M2Q9XDK"),
        )
    }

    @Test
    fun `pairing code with ambiguous characters is rejected`() {
        // 0, O, 1 e I non fanno parte dell'alfabeto del backend.
        assertEquals(
            PairingCodeValidation.Invalid(PairingCodeError.INVALID_CHARACTERS),
            PairingCodeValidator.validate("K7M2-Q9X0"),
        )
        assertEquals(
            PairingCodeValidation.Invalid(PairingCodeError.INVALID_CHARACTERS),
            PairingCodeValidator.validate("K7M2-Q9XI"),
        )
    }

    // --- Nome del dispositivo ---

    @Test
    fun `device name is trimmed`() {
        assertEquals(
            DeviceNameValidation.Valid("Android · Pixel 8"),
            DeviceNameValidator.validate("  Android · Pixel 8  "),
        )
    }

    @Test
    fun `blank device name is rejected`() {
        assertEquals(
            DeviceNameValidation.Invalid(DeviceNameError.EMPTY),
            DeviceNameValidator.validate("   "),
        )
    }

    @Test
    fun `too long device name is rejected`() {
        val tooLong = "a".repeat(MAX_DEVICE_NAME_LENGTH + 1)
        assertEquals(
            DeviceNameValidation.Invalid(DeviceNameError.TOO_LONG),
            DeviceNameValidator.validate(tooLong),
        )
        assertTrue(DeviceNameValidator.validate("a".repeat(MAX_DEVICE_NAME_LENGTH)) is DeviceNameValidation.Valid)
    }

    // --- ID sessione di pairing (dal QR) ---

    @Test
    fun `pairing id is optional in this build`() {
        assertEquals(PairingIdValidation.Valid(""), PairingIdValidator.validate(""))
        assertEquals(PairingIdValidation.Valid(""), PairingIdValidator.validate("   "))
    }

    @Test
    fun `pairing id is trimmed and keeps allowed opaque characters`() {
        assertEquals(
            PairingIdValidation.Valid("pair_01HZX-abc.def:1"),
            PairingIdValidator.validate("  pair_01HZX-abc.def:1  "),
        )
        assertEquals(
            PairingIdValidation.Valid("pair_01HZX"),
            PairingIdValidator.validate("pair_01HZX"),
        )
    }

    @Test
    fun `pairing id with spaces slashes or other characters is rejected`() {
        assertEquals(
            PairingIdValidation.Invalid(PairingIdError.INVALID_CHARACTERS),
            PairingIdValidator.validate("pair 01"),
        )
        assertEquals(
            PairingIdValidation.Invalid(PairingIdError.INVALID_CHARACTERS),
            PairingIdValidator.validate("pair_01/../claim"),
        )
        assertEquals(
            PairingIdValidation.Invalid(PairingIdError.INVALID_CHARACTERS),
            PairingIdValidator.validate("pair_01?x=1"),
        )
    }

    @Test
    fun `too long pairing id is rejected`() {
        val tooLong = "p".repeat(PairingIdValidator.MAX_LENGTH + 1)
        assertEquals(
            PairingIdValidation.Invalid(PairingIdError.TOO_LONG),
            PairingIdValidator.validate(tooLong),
        )
        assertTrue(
            PairingIdValidator.validate("p".repeat(PairingIdValidator.MAX_LENGTH)) is PairingIdValidation.Valid,
        )
    }
}
