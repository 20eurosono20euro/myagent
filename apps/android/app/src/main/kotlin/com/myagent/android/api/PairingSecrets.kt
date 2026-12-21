package com.myagent.android.api

import java.security.SecureRandom
import java.util.UUID

/**
 * Generazione dei segreti di pairing lato dispositivo.
 *
 * - `client_nonce`: 32 byte casuali da [SecureRandom] (256 bit, ≥128 bit
 *   richiesti dal design) codificati in esadecimale minuscolo (64 caratteri).
 *   Vive solo in memoria per la durata dell'attempt di pairing, non viene
 *   loggato né persistito. Il backend richiede 8–256 caratteri.
 * - `Idempotency-Key`: UUID v4 opaco per `complete` e `claim`. Deve restare
 *   stabile tra i retry dello stesso attempt.
 *
 * Iniettati nel ViewModel per i test deterministici.
 */
object PairingSecrets {
    private const val NONCE_BYTES = 32
    private const val HEX = "0123456789abcdef"

    fun generateClientNonce(random: SecureRandom = SecureRandom()): String {
        val bytes = ByteArray(NONCE_BYTES)
        random.nextBytes(bytes)
        val out = StringBuilder(NONCE_BYTES * 2)
        for (byte in bytes) {
            val value = byte.toInt() and 0xFF
            out.append(HEX[value ushr 4])
            out.append(HEX[value and 0x0F])
        }
        return out.toString()
    }

    fun newIdempotencyKey(): String = UUID.randomUUID().toString()
}
