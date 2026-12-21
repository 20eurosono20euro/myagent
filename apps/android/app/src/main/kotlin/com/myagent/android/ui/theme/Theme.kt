package com.myagent.android.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable

/**
 * Tema mYagent: solo scuro, Material 3, nessun dynamic color.
 * I token arrivano da [MyAgentColorScheme] e [MyAgentTypography].
 */
@Composable
fun MyAgentTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = MyAgentColorScheme,
        typography = MyAgentTypography,
        content = content,
    )
}
