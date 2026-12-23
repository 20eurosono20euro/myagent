/**
 * Raggruppamento cronologia per data (pattern cronologia raggruppata):
 * Oggi, Ieri, Ultimi 7 giorni, Ultimi 30 giorni, poi per mese.
 * Funzione pura: pronta per gli `updated_at` reali del backend quando
 * l'elenco conversazioni sarà collegato; oggi alimenta solo gli esempi.
 */

export interface DatedConversation {
  /** ISO 8601 dell'ultimo aggiornamento. */
  updatedAt: string;
}

export interface ConversationDateGroup<T extends DatedConversation> {
  id: string;
  label: string;
  items: T[];
}

const DAY_MS = 24 * 60 * 60 * 1000;

function startOfDay(date: Date): number {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();
}

export function groupConversationsByDate<T extends DatedConversation>(
  items: readonly T[],
  now: Date = new Date(),
): ConversationDateGroup<T>[] {
  const today = startOfDay(now);
  const buckets = new Map<string, ConversationDateGroup<T>>();

  const bucket = (id: string, label: string) => {
    let group = buckets.get(id);
    if (!group) {
      group = { id, label, items: [] };
      buckets.set(id, group);
    }
    return group;
  };

  // Ordine di presentazione fisso; i mesi compaiono dal più recente.
  const order: string[] = ["oggi", "ieri", "ultimi-7", "ultimi-30"];
  const monthIds: string[] = [];

  const sorted = [...items].sort((a, b) => {
    const ta = Date.parse(a.updatedAt);
    const tb = Date.parse(b.updatedAt);
    return (Number.isNaN(tb) ? -Infinity : tb) - (Number.isNaN(ta) ? -Infinity : ta);
  });

  for (const item of sorted) {
    const time = Date.parse(item.updatedAt);
    if (Number.isNaN(time)) {
      bucket("senza-data", "Senza data").items.push(item);
      continue;
    }
    const daysAgo = Math.round((today - startOfDay(new Date(time))) / DAY_MS);
    if (daysAgo <= 0) bucket("oggi", "Oggi").items.push(item);
    else if (daysAgo === 1) bucket("ieri", "Ieri").items.push(item);
    else if (daysAgo <= 7) bucket("ultimi-7", "Ultimi 7 giorni").items.push(item);
    else if (daysAgo <= 30) bucket("ultimi-30", "Ultimi 30 giorni").items.push(item);
    else {
      const date = new Date(time);
      const id = `mese-${date.getFullYear()}-${date.getMonth()}`;
      if (!buckets.has(id)) monthIds.push(id);
      const label = new Intl.DateTimeFormat("it-IT", {
        month: "long",
        year: "numeric",
      }).format(date);
      bucket(id, label.charAt(0).toUpperCase() + label.slice(1)).items.push(item);
    }
  }

  return [...order, ...monthIds, "senza-data"]
    .map((id) => buckets.get(id))
    .filter((group): group is ConversationDateGroup<T> => Boolean(group?.items.length));
}
