/**
 * Preferenze di aspetto locali (pattern personalizzazione ClawUI, riscritto):
 * dimensione del testo, larghezza del contenuto e densità, applicate subito
 * tramite variabili CSS e salvate su questo dispositivo (localStorage: nessun
 * dato personale, solo scelte di visualizzazione). La sincronizzazione tra
 * dispositivi richiede preferenze lato server: vedi AGENT_COORDINATION.md.
 */

export type TextSize = "standard" | "grande" | "molto-grande";
export type ContentWidth = "stretta" | "standard" | "larga";
export type Density = "compatta" | "standard" | "comoda";
/**
 * Movimento dell'interfaccia: "sistema" segue prefers-reduced-motion,
 * "ridotto" lo impone anche se il sistema non lo chiede. Non esiste
 * un'opzione che riattivi le animazioni contro la scelta del sistema.
 */
export type MotionPref = "sistema" | "ridotto";
/**
 * Contrasto dell'interfaccia: "sistema" segue prefers-contrast,
 * "elevato" lo impone anche se il sistema non lo chiede. Non esiste
 * un'opzione che riduca il contrasto sotto la scelta del sistema.
 */
export type ContrastPref = "sistema" | "elevato";

export interface DisplayPrefs {
  textSize: TextSize;
  contentWidth: ContentWidth;
  density: Density;
  motion: MotionPref;
  contrast: ContrastPref;
  /** Barra laterale compressa a icone (solo desktop; mobile invariato). */
  sidebarCollapsed: boolean;
  /** Al riavvio senza indirizzo esplicito, riapre l'ultima vista valida. */
  restoreLastView: boolean;
}

export const DEFAULT_DISPLAY_PREFS: DisplayPrefs = {
  textSize: "standard",
  contentWidth: "standard",
  density: "standard",
  motion: "sistema",
  contrast: "sistema",
  sidebarCollapsed: false,
  restoreLastView: true,
};

export const DISPLAY_PREFS_KEY = "myagent.aspetto";
const STORAGE_KEY = DISPLAY_PREFS_KEY;

/** Scala tipografica: mai sotto la base (testo minimo 12px resta tale). */
export const TEXT_SCALES: Record<TextSize, number> = {
  standard: 1,
  grande: 1.125,
  "molto-grande": 1.25,
};

/** Colonna documento (Impostazioni/Provider) e colonna conversazione. */
export const CONTENT_WIDTHS: Record<
  ContentWidth,
  { doc: string; chat: string }
> = {
  stretta: { doc: "820px", chat: "640px" },
  standard: { doc: "980px", chat: "760px" },
  larga: { doc: "1140px", chat: "880px" },
};

/**
 * Scala del ritmo verticale (spazi tra blocchi e messaggi). Non tocca mai
 * dimensione del testo né altezze dei controlli: i target restano >= 40px
 * anche in densità compatta.
 */
export const DENSITY_SCALES: Record<Density, number> = {
  compatta: 0.78,
  standard: 1,
  comoda: 1.3,
};

export function parseDisplayPrefs(raw: string | null): DisplayPrefs {
  if (!raw) return { ...DEFAULT_DISPLAY_PREFS };
  try {
    const parsed = JSON.parse(raw) as Partial<DisplayPrefs>;
    return {
      textSize:
        parsed.textSize && Object.hasOwn(TEXT_SCALES, parsed.textSize)
          ? parsed.textSize
          : DEFAULT_DISPLAY_PREFS.textSize,
      contentWidth:
        parsed.contentWidth && Object.hasOwn(CONTENT_WIDTHS, parsed.contentWidth)
          ? parsed.contentWidth
          : DEFAULT_DISPLAY_PREFS.contentWidth,
      density:
        parsed.density && Object.hasOwn(DENSITY_SCALES, parsed.density)
          ? parsed.density
          : DEFAULT_DISPLAY_PREFS.density,
      motion: parsed.motion === "ridotto" ? "ridotto" : "sistema",
      contrast: parsed.contrast === "elevato" ? "elevato" : "sistema",
      sidebarCollapsed: parsed.sidebarCollapsed === true,
      // Predefinito attivo: solo un false esplicito lo spegne.
      restoreLastView: parsed.restoreLastView !== false,
    };
  } catch {
    return { ...DEFAULT_DISPLAY_PREFS };
  }
}

function localStorageOrNull(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

// Cache di sessione: con storage non scrivibile le scelte restano
// quelle applicate, così toggle sidebar e salvataggio ultima vista
// non le annullano rileggendo i valori vecchi/default.
let sessionCache: DisplayPrefs | null = null;

/**
 * Allinea la cache a un cambiamento esterno (altra scheda o import):
 * con storage scrivibile vale lo storage, altrimenti resta il valore
 * appena applicato invece di tornare a quello vecchio.
 */
export function syncDisplayPrefsCache(prefs?: DisplayPrefs | null): void {
  sessionCache =
    prefs && !displayPrefsStorageWritable() ? { ...prefs } : null;
}

export function loadDisplayPrefs(): DisplayPrefs {
  if (sessionCache) return { ...sessionCache };
  try {
    return parseDisplayPrefs(localStorageOrNull()?.getItem(STORAGE_KEY) ?? null);
  } catch {
    // Storage presente ma getItem bloccato (SecurityError): default.
    return parseDisplayPrefs(null);
  }
}

export function applyDisplayPrefs(prefs: DisplayPrefs): void {
  const root = document.documentElement;
  root.style.setProperty("--text-scale", String(TEXT_SCALES[prefs.textSize]));
  root.style.setProperty("--doc-width", CONTENT_WIDTHS[prefs.contentWidth].doc);
  root.style.setProperty(
    "--chat-width",
    CONTENT_WIDTHS[prefs.contentWidth].chat,
  );
  root.style.setProperty("--density-scale", String(DENSITY_SCALES[prefs.density]));
  root.dataset.motion = prefs.motion;
  root.dataset.contrast = prefs.contrast;
}

/**
 * Movimento ridotto effettivo: scelta esplicita dell'utente oppure
 * preferenza del sistema. Usato dagli scorrimenti morbidi in JS, che
 * il CSS da solo non può fermare.
 */
export function reducedMotionActive(): boolean {
  if (document.documentElement.dataset.motion === "ridotto") return true;
  try {
    return window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
  } catch {
    return false;
  }
}

/**
 * Lo storage accetta davvero scritture? Se è bloccato o pieno, le
 * scelte valgono solo per la sessione e lo stato React è la fonte di
 * verità: ricostruire dai default annullerebbe le scelte precedenti.
 */
export function displayPrefsStorageWritable(): boolean {
  const storage = localStorageOrNull();
  if (!storage) return false;
  try {
    const probeKey = `${STORAGE_KEY}.probe`;
    storage.setItem(probeKey, "1");
    storage.removeItem(probeKey);
    return true;
  } catch {
    return false;
  }
}

/** True se persistito; false = vale solo per questa sessione. */
export function saveDisplayPrefs(prefs: DisplayPrefs): boolean {
  applyDisplayPrefs(prefs);
  try {
    const storage = localStorageOrNull();
    if (!storage) throw new Error("storage assente");
    storage.setItem(STORAGE_KEY, JSON.stringify(prefs));
    sessionCache = null;
    return true;
  } catch {
    // Storage non disponibile: la scelta vale per questa sessione.
    sessionCache = { ...prefs };
    return false;
  }
}
