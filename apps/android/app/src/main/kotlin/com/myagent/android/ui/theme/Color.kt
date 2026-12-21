package com.myagent.android.ui.theme

import androidx.compose.material3.darkColorScheme
import androidx.compose.ui.graphics.Color

/**
 * Token caldi del design system mYagent (docs/04-design-system.md §3.1).
 * Tema solo scuro, niente dynamic color, niente gradienti o glow.
 */
object MyAgentPalette {
    val Background = Color(0xFF15120F)
    val SurfaceDeep = Color(0xFF100E0C)
    val Surface = Color(0xFF1B1713)
    val SurfaceRaised = Color(0xFF221D17)
    val TextPrimary = Color(0xFFF2EADF)
    val TextSecondary = Color(0xFFCEC2B0)
    val TextMuted = Color(0xFF9A8E7D)
    val Accent = Color(0xFFC9B7D5)
    val AccentStrong = Color(0xFFB29BC3)
    val Mint = Color(0xFFA4BD9B)
    val Amber = Color(0xFFD4B07A)
    val Rose = Color(0xFFC7A0A2)
    val Blue = Color(0xFF9EB3BF)
    val Outline = Color(0xFF8C8170)
    val OutlineVariant = Color(0xFF3A332B)
}

/** Colori semantici di stato: sempre accompagnati da icona ed etichetta. */
object StatusColors {
    val Mint = MyAgentPalette.Mint
    val Amber = MyAgentPalette.Amber
    val Rose = MyAgentPalette.Rose
    val Blue = MyAgentPalette.Blue
}

/**
 * Ruoli Material 3 mappati sui token mYagent: il primario (CTA) è crema,
 * l'accento lilla spento serve a focus/stato attivo, mint e ambra agli stati.
 */
internal val MyAgentColorScheme = darkColorScheme(
    primary = MyAgentPalette.TextPrimary,
    onPrimary = MyAgentPalette.Background,
    primaryContainer = Color(0xFF2A241E),
    onPrimaryContainer = MyAgentPalette.TextPrimary,
    secondary = MyAgentPalette.Accent,
    onSecondary = Color(0xFF241C29),
    secondaryContainer = Color(0xFF322B38),
    onSecondaryContainer = Color(0xFFE0D3E8),
    tertiary = MyAgentPalette.Mint,
    onTertiary = Color(0xFF141C12),
    tertiaryContainer = Color(0xFF263023),
    onTertiaryContainer = Color(0xFFD9E6D3),
    background = MyAgentPalette.Background,
    onBackground = MyAgentPalette.TextPrimary,
    surface = MyAgentPalette.Surface,
    onSurface = MyAgentPalette.TextPrimary,
    surfaceVariant = MyAgentPalette.SurfaceRaised,
    onSurfaceVariant = MyAgentPalette.TextSecondary,
    surfaceTint = MyAgentPalette.Background,
    surfaceBright = Color(0xFF2A241E),
    surfaceContainer = MyAgentPalette.Surface,
    surfaceContainerHigh = MyAgentPalette.SurfaceRaised,
    surfaceContainerHighest = Color(0xFF2A241E),
    surfaceContainerLow = Color(0xFF17140F),
    surfaceContainerLowest = MyAgentPalette.SurfaceDeep,
    surfaceDim = MyAgentPalette.SurfaceDeep,
    inverseSurface = MyAgentPalette.TextPrimary,
    inverseOnSurface = MyAgentPalette.Background,
    inversePrimary = Color(0xFF786284),
    error = MyAgentPalette.Rose,
    onError = Color(0xFF2B1517),
    errorContainer = Color(0xFF3A2527),
    onErrorContainer = Color(0xFFF0D6D7),
    outline = MyAgentPalette.Outline,
    outlineVariant = MyAgentPalette.OutlineVariant,
    scrim = Color.Black,
)
