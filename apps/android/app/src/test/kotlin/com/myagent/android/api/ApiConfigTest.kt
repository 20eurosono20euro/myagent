package com.myagent.android.api

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ApiConfigTest {

    @Test
    fun `loopback http gets the api v1 prefix`() {
        assertEquals("http://127.0.0.1:8765/api/v1", ApiConfig.apiBaseUrl("http://127.0.0.1:8765"))
        assertEquals("http://localhost:8765/api/v1", ApiConfig.apiBaseUrl("http://localhost:8765"))
        assertEquals("http://[::1]:8765/api/v1", ApiConfig.apiBaseUrl("http://[::1]:8765"))
    }

    @Test
    fun `https remote gets the api v1 prefix`() {
        assertEquals(
            "https://fedora.tailnet.ts.net/api/v1",
            ApiConfig.apiBaseUrl("  HTTPS://Fedora.Tailnet.ts.net/  "),
        )
    }

    @Test
    fun `server path is preserved and trailing slash is normalized`() {
        assertEquals(
            "https://example.com:8443/myagent/api/v1",
            ApiConfig.apiBaseUrl("https://example.com:8443/myagent/"),
        )
    }

    @Test
    fun `plain http remote is rejected like the view model`() {
        assertNull(ApiConfig.apiBaseUrl("http://192.168.1.10:8765"))
        assertNull(ApiConfig.apiBaseUrl("http://localhost.evil.example:8765"))
    }

    @Test
    fun `invalid urls are rejected`() {
        assertNull(ApiConfig.apiBaseUrl(""))
        assertNull(ApiConfig.apiBaseUrl("ftp://example.com"))
        assertNull(ApiConfig.apiBaseUrl("https://user:pass@example.com"))
        assertNull(ApiConfig.apiBaseUrl("https://example.com?x=1"))
    }

    @Test
    fun `client nonce is a 256 bit hex string and is random`() {
        val first = PairingSecrets.generateClientNonce()
        val second = PairingSecrets.generateClientNonce()

        assertEquals(64, first.length)
        assertTrue(Regex("[0-9a-f]{64}").matches(first))
        assertTrue(first != second)
        // Il backend accetta 8..256 caratteri.
        assertTrue(first.length in 8..256)
    }

    @Test
    fun `idempotency key is a non blank opaque uuid`() {
        val key = PairingSecrets.newIdempotencyKey()
        assertNotNull(key)
        assertTrue(key.isNotBlank())
        assertTrue(key.length <= 255)
        assertTrue(key != PairingSecrets.newIdempotencyKey())
    }

    @Test
    fun `secret bearing dtos redact sensitive fields in toString`() {
        val complete = PairingCompleteRequestDto(
            pairingId = "pair_01",
            code = "K7M2Q9XD",
            device = DeviceRegistrationDto("Android · Pixel 8", "android", "0.1.0-preview"),
            clientNonce = "nonce-1234567890",
        )
        val claim = PairingClaimRequestDto(code = "K7M2Q9XD", clientNonce = "nonce-1234567890")
        val tokens = AuthTokensDto(
            deviceId = "dev_01",
            accessToken = "access-secret-token",
            refreshToken = "refresh-secret-token",
            tokenType = "Bearer",
            expiresIn = 900,
            serverVersion = "0.1.0-preview",
        )
        val completeResult = PairingCompleteResultDto(
            status = "paired",
            pairingId = "pair_01",
            expiresAt = "2026-12-21T12:00:00Z",
            deviceId = "dev_01",
            accessToken = "access-secret-token",
            refreshToken = "refresh-secret-token",
            tokenType = "Bearer",
            expiresIn = 900,
        )
        val refresh = RefreshRequestDto(refreshToken = "refresh-secret-token")

        val texts = listOf(complete.toString(), claim.toString(), tokens.toString(), completeResult.toString(), refresh.toString())
        texts.forEach { text ->
            assertTrue(text, !text.contains("K7M2Q9XD"))
            assertTrue(text, !text.contains("nonce-1234567890"))
            assertTrue(text, !text.contains("access-secret-token"))
            assertTrue(text, !text.contains("refresh-secret-token"))
        }
        assertTrue(tokens.toString().contains("dev_01"))
    }
}
