package com.myagent.android.api

import io.ktor.client.engine.mock.MockEngine
import io.ktor.client.engine.mock.MockRequestHandleScope
import io.ktor.client.engine.mock.respond
import io.ktor.client.request.HttpResponseData
import io.ktor.http.Headers
import io.ktor.http.HttpHeaders
import io.ktor.http.HttpStatusCode
import io.ktor.http.content.TextContent
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.IOException
import java.net.SocketTimeoutException
import java.net.UnknownServiceException
import javax.net.ssl.SSLHandshakeException

/**
 * Test del client HTTP reale (Ktor + kotlinx.serialization) con `MockEngine`:
 * nessuna rete, ma path, metodi, header, body JSON e mappatura errori sono
 * esercitati davvero.
 */
class HttpMyagentApiTest {

    private data class RecordedRequest(
        val method: String,
        val path: String,
        val idempotencyKey: String?,
        val authorization: String?,
        val body: String?,
        val contentType: String?,
    )

    private fun recordingEngine(
        requests: MutableList<RecordedRequest>,
        handler: suspend MockRequestHandleScope.(RecordedRequest) -> HttpResponseData,
    ): MockEngine = MockEngine { request ->
        val recorded = RecordedRequest(
            method = request.method.value,
            path = request.url.encodedPath,
            idempotencyKey = request.headers["Idempotency-Key"],
            authorization = request.headers[HttpHeaders.Authorization],
            body = (request.body as? TextContent)?.text,
            contentType = request.body.contentType?.toString(),
        )
        requests += recorded
        handler(recorded)
    }

    private fun MockRequestHandleScope.respondJson(
        body: String,
        status: HttpStatusCode = HttpStatusCode.OK,
        extraHeaders: Headers = Headers.Empty,
    ): HttpResponseData {
        val headers = Headers.build {
            append(HttpHeaders.ContentType, "application/json")
            extraHeaders.forEach { name, values ->
                values.forEach { value -> append(name, value) }
            }
        }
        return respond(content = body, status = status, headers = headers)
    }

    private fun api(
        requests: MutableList<RecordedRequest>,
        handler: suspend MockRequestHandleScope.(RecordedRequest) -> HttpResponseData,
    ): HttpMyagentApi = HttpMyagentApi.create(
        serverUrl = "http://127.0.0.1:8765",
        engine = recordingEngine(requests, handler),
    )

    private fun error(result: ApiResult<*>): ApiError =
        (result as ApiResult.Failure).error

    private fun problem(result: ApiResult<*>): ApiError.Problem =
        error(result) as ApiError.Problem

    private val pendingBody = """
        {
          "status": "pending_confirmation",
          "pairing_id": "pair_01HZX",
          "expires_at": "2026-12-21T12:00:00Z",
          "device_id": null,
          "access_token": null,
          "refresh_token": null,
          "token_type": null,
          "expires_in": null
        }
    """.trimIndent()

    private val tokensBody = """
        {
          "device_id": "dev_01",
          "access_token": "access-secret-token",
          "refresh_token": "refresh-secret-token",
          "token_type": "Bearer",
          "expires_in": 900,
          "server_version": "0.1.0-preview",
          "scopes": ["read", "write"]
        }
    """.trimIndent()

    // --- health ---

    @Test
    fun `health calls GET api v1 health and parses the response`() = runTest {
        val requests = mutableListOf<RecordedRequest>()
        val api = api(requests) {
            respondJson("""{"status":"ok","version":"0.1.0-preview","api_version":"1","uptime_s":42}""")
        }

        val result = api.health()
        api.close()

        assertEquals(
            ApiResult.Success(HealthResponse(status = "ok", version = "0.1.0-preview", apiVersion = "1", uptimeSeconds = 42)),
            result,
        )
        val request = requests.single()
        assertEquals("GET", request.method)
        assertEquals("/api/v1/health", request.path)
        assertNull(request.authorization)
        assertNull(request.idempotencyKey)
        assertNull(request.body)
    }

    @Test
    fun `problem details 4xx are mapped with code detail and trace id`() = runTest {
        val requests = mutableListOf<RecordedRequest>()
        val api = api(requests) {
            respondJson(
                """
                {
                  "type": "https://myagent.dev/problems/pairing-expired",
                  "title": "Pairing scaduto",
                  "status": 410,
                  "detail": "Sessione di pairing scaduta.",
                  "code": "pairing_expired",
                  "action": "Chiedi un nuovo codice all'admin.",
                  "instance": "/api/v1/auth/pairing/complete",
                  "trace_id": "tr_01ABC"
                }
                """.trimIndent(),
                status = HttpStatusCode.Gone,
            )
        }

        val result = api.pairingComplete(
            pairingId = "pair_01HZX",
            code = "K7M2Q9XD",
            deviceName = "Android · Pixel 8",
            platform = "android",
            appVersion = "0.1.0-preview",
            clientNonce = "nonce-1234567890abcdef",
            idempotencyKey = "idem-complete-1",
        )
        api.close()

        val problem = problem(result)
        assertEquals(410, problem.status)
        assertEquals("pairing_expired", problem.code)
        assertEquals("Pairing scaduto", problem.title)
        assertEquals("Sessione di pairing scaduta.", problem.detail)
        assertEquals("Chiedi un nuovo codice all'admin.", problem.action)
        assertEquals("tr_01ABC", problem.traceId)
    }

    @Test
    fun `rate limited response exposes retry after seconds from the header`() = runTest {
        val requests = mutableListOf<RecordedRequest>()
        val api = api(requests) {
            respondJson(
                """{"title":"Troppi tentativi","status":429,"code":"rate_limited","detail":"Attendi."}""",
                status = HttpStatusCode.TooManyRequests,
                extraHeaders = Headers.build { append(HttpHeaders.RetryAfter, "7") },
            )
        }

        val problem = problem(api.health())
        api.close()

        assertEquals(429, problem.status)
        assertEquals("rate_limited", problem.code)
        assertEquals(7L, problem.retryAfterSeconds)
    }

    @Test
    fun `non problem error body degrades to an empty problem with http status`() = runTest {
        val requests = mutableListOf<RecordedRequest>()
        val api = api(requests) {
            respond(content = "<html>bad gateway</html>", status = HttpStatusCode.BadGateway)
        }

        val problem = problem(api.health())
        api.close()

        assertEquals(502, problem.status)
        assertNull(problem.code)
        assertNull(problem.detail)
    }

    @Test
    fun `malformed success body is an invalid response not a crash`() = runTest {
        val requests = mutableListOf<RecordedRequest>()
        val api = api(requests) { respondJson("{\"status\":\"ok\"}") }

        val result = api.health()
        api.close()

        val invalid = error(result) as ApiError.InvalidResponse
        assertEquals(200, invalid.status)
    }

    // --- network failures ---

    @Test
    fun `io failure maps to offline`() = runTest {
        val requests = mutableListOf<RecordedRequest>()
        val api = api(requests) { throw IOException("connection refused") }

        assertEquals(ApiError.Network(NetworkFailure.OFFLINE), error(api.health()))
        api.close()
    }

    @Test
    fun `socket timeout maps to timeout`() = runTest {
        val requests = mutableListOf<RecordedRequest>()
        val api = api(requests) { throw SocketTimeoutException("timeout") }

        assertEquals(ApiError.Network(NetworkFailure.TIMEOUT), error(api.health()))
        api.close()
    }

    @Test
    fun `tls failure maps to tls`() = runTest {
        val requests = mutableListOf<RecordedRequest>()
        val api = api(requests) { throw SSLHandshakeException("certificate expired") }

        assertEquals(ApiError.Network(NetworkFailure.TLS), error(api.health()))
        api.close()
    }

    @Test
    fun `cleartext policy failure maps to cleartext blocked`() = runTest {
        val requests = mutableListOf<RecordedRequest>()
        val api = api(requests) {
            throw UnknownServiceException("CLEARTEXT communication to 127.0.0.1 not permitted by network security policy")
        }

        assertEquals(ApiError.Network(NetworkFailure.CLEARTEXT_BLOCKED), error(api.health()))
        api.close()
    }

    // --- pairing complete ---

    @Test
    fun `pairing complete sends idempotency key device body and maps pending without tokens`() = runTest {
        val requests = mutableListOf<RecordedRequest>()
        val api = api(requests) { respondJson(pendingBody) }

        val result = api.pairingComplete(
            pairingId = "pair_01HZX",
            code = "K7M2Q9XD",
            deviceName = "Android · Pixel 8",
            platform = "android",
            appVersion = "0.1.0-preview",
            clientNonce = "nonce-1234567890abcdef",
            idempotencyKey = "idem-complete-1",
        )
        api.close()

        val value = (result as ApiResult.Success).value
        assertEquals("pending_confirmation", value.status)
        assertEquals("pair_01HZX", value.pairingId)
        assertEquals("2026-12-21T12:00:00Z", value.expiresAt)
        assertNull(value.accessToken)
        assertNull(value.refreshToken)
        assertFalse(value.hasCompleteTokens)

        val request = requests.single()
        assertEquals("POST", request.method)
        assertEquals("/api/v1/auth/pairing/complete", request.path)
        assertEquals("idem-complete-1", request.idempotencyKey)
        assertNull(request.authorization)
        assertTrue(request.contentType?.startsWith("application/json") == true)
        val body = Json.parseToJsonElement(requireNotNull(request.body)).jsonObject
        assertEquals("pair_01HZX", body["pairing_id"]?.jsonPrimitive?.content)
        assertEquals("K7M2Q9XD", body["code"]?.jsonPrimitive?.content)
        assertEquals("nonce-1234567890abcdef", body["client_nonce"]?.jsonPrimitive?.content)
        val device = body["device"]?.jsonObject
        assertNotNull(device)
        assertEquals("Android · Pixel 8", device!!["name"]?.jsonPrimitive?.content)
        assertEquals("android", device["platform"]?.jsonPrimitive?.content)
        assertEquals("0.1.0-preview", device["app_version"]?.jsonPrimitive?.content)
    }

    @Test
    fun `pairing complete paired response exposes tokens`() = runTest {
        val requests = mutableListOf<RecordedRequest>()
        val api = api(requests) {
            respondJson(
                """
                {
                  "status": "paired",
                  "pairing_id": "pair_01HZX",
                  "expires_at": "2026-12-21T12:00:00Z",
                  "device_id": "dev_01",
                  "access_token": "access-secret-token",
                  "refresh_token": "refresh-secret-token",
                  "token_type": "Bearer",
                  "expires_in": 900
                }
                """.trimIndent(),
            )
        }

        val result = api.pairingComplete(
            pairingId = "pair_01HZX",
            code = "K7M2Q9XD",
            deviceName = "Android · Pixel 8",
            platform = "android",
            appVersion = "0.1.0-preview",
            clientNonce = "nonce-1234567890abcdef",
            idempotencyKey = "idem-complete-1",
        )
        api.close()

        val value = (result as ApiResult.Success).value
        assertEquals("paired", value.status)
        assertTrue(value.hasCompleteTokens)
        assertEquals("dev_01", value.deviceId)
    }

    // --- pairing claim ---

    @Test
    fun `pairing claim uses plural path and reuses code and nonce in body`() = runTest {
        val requests = mutableListOf<RecordedRequest>()
        val api = api(requests) { respondJson(tokensBody) }

        val result = api.pairingClaim(
            pairingId = "pair_01HZX",
            code = "K7M2Q9XD",
            clientNonce = "nonce-1234567890abcdef",
            idempotencyKey = "idem-claim-1",
        )
        api.close()

        val tokens = (result as ApiResult.Success).value
        assertEquals("dev_01", tokens.deviceId)
        assertEquals("access-secret-token", tokens.accessToken)
        assertEquals("refresh-secret-token", tokens.refreshToken)
        assertEquals("Bearer", tokens.tokenType)
        assertEquals(900L, tokens.expiresIn)
        assertEquals("0.1.0-preview", tokens.serverVersion)
        assertEquals(listOf("read", "write"), tokens.scopes)

        val request = requests.single()
        assertEquals("POST", request.method)
        assertEquals("/api/v1/auth/pairings/pair_01HZX/claim", request.path)
        assertEquals("idem-claim-1", request.idempotencyKey)
        assertNull(request.authorization)
        val body = Json.parseToJsonElement(requireNotNull(request.body)).jsonObject
        assertEquals("K7M2Q9XD", body["code"]?.jsonPrimitive?.content)
        assertEquals("nonce-1234567890abcdef", body["client_nonce"]?.jsonPrimitive?.content)
    }

    @Test
    fun `claim before admin confirmation returns pairing not confirmed problem`() = runTest {
        val requests = mutableListOf<RecordedRequest>()
        val api = api(requests) {
            respondJson(
                """
                {
                  "title": "Pairing non confermato",
                  "status": 409,
                  "detail": "Il pairing non è ancora stato confermato da un dispositivo admin.",
                  "code": "pairing_not_confirmed",
                  "trace_id": "tr_02"
                }
                """.trimIndent(),
                status = HttpStatusCode.Conflict,
            )
        }

        val problem = problem(
            api.pairingClaim(
                pairingId = "pair_01HZX",
                code = "K7M2Q9XD",
                clientNonce = "nonce-1234567890abcdef",
                idempotencyKey = "idem-claim-1",
            ),
        )
        api.close()

        assertEquals(409, problem.status)
        assertEquals("pairing_not_confirmed", problem.code)
        assertEquals("tr_02", problem.traceId)
    }

    // --- cancel and refresh ---

    @Test
    fun `pairing cancel posts code and nonce and accepts 204`() = runTest {
        val requests = mutableListOf<RecordedRequest>()
        val api = api(requests) { respond(content = "", status = HttpStatusCode.NoContent) }

        val result = api.pairingCancel(
            pairingId = "pair_01HZX",
            code = "K7M2Q9XD",
            clientNonce = "nonce-1234567890abcdef",
        )
        api.close()

        assertEquals(ApiResult.Success(Unit), result)
        val request = requests.single()
        assertEquals("POST", request.method)
        assertEquals("/api/v1/auth/pairings/pair_01HZX/cancel", request.path)
        assertNull(request.idempotencyKey)
        val body = Json.parseToJsonElement(requireNotNull(request.body)).jsonObject
        assertEquals("K7M2Q9XD", body["code"]?.jsonPrimitive?.content)
        assertEquals("nonce-1234567890abcdef", body["client_nonce"]?.jsonPrimitive?.content)
    }

    @Test
    fun `refresh posts the refresh token and parses rotated tokens`() = runTest {
        val requests = mutableListOf<RecordedRequest>()
        val api = api(requests) { respondJson(tokensBody) }

        val result = api.refresh(refreshToken = "refresh-secret-token", idempotencyKey = "idem-refresh-1")
        api.close()

        val tokens = (result as ApiResult.Success).value
        assertEquals("access-secret-token", tokens.accessToken)
        val request = requests.single()
        assertEquals("POST", request.method)
        assertEquals("/api/v1/auth/refresh", request.path)
        assertEquals("idem-refresh-1", request.idempotencyKey)
        val body = Json.parseToJsonElement(requireNotNull(request.body)).jsonObject
        assertEquals("refresh-secret-token", body["refresh_token"]?.jsonPrimitive?.content)
    }

    @Test
    fun `create rejects a non loopback http server url`() {
        val failure = runCatching { HttpMyagentApi.create("http://192.168.1.10:8765") }.exceptionOrNull()
        assertTrue(failure is IllegalArgumentException)
    }
}
