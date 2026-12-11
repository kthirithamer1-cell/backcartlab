---
name: hospitality-ux-simplicity
description: >-
  Use this skill whenever designing, building, or reviewing ANY dashboard or
  public customer UI/UX in Cartlab.site (ScanQR). Enforces effortless,
  non-technical hospitality design for café and restaurant owners who have
  limited experience using software platforms.
---

# Hospitality UI/UX Simplicity Skill (Non-Technical Owners & Guests)

Cartlab.site is used daily by **café owners, cashiers, and waiters in Tunisia** who often have **limited experience with SaaS dashboards** and are operating during busy service hours. Every screen MUST be understandable in **under 3 seconds** without training or documentation.

---

## 1. Golden Rule: The 3-Second Café-Owner Test

Before shipping any dashboard or public page, ask:
1. **Can a first-time café owner understand this screen in 3 seconds without asking for help?**
2. **Can they complete the main action in 1 or 2 taps?**
3. **Is every word plain, everyday French (or Arabic) with zero software jargon?**

If the answer to any of these is "no", simplify the screen before finishing.

---

## 2. Forbidden Technical Jargon → Plain Hospitality French

NEVER show technical or SaaS-marketing words in the user interface. Always translate them into concrete, human language:

| Never Write in UI | Write Instead (Plain French) |
| :--- | :--- |
| `SSID` | `Nom du Wi-Fi` |
| `WPA / WPA2 / WEP / nopass` | Checkbox: `Wi-Fi ouvert (sans mot de passe)` |
| `Latitude / Longitude` | Hide GPS inputs; ask only for `Votre adresse` |
| `CRM` | `Clients inscrits` |
| `Transactions / Ledger / Opérations` | `Ce que vos clients ont fait` |
| `Barème / Paliers` | `Combien de points donner ?` / `Vos cadeaux` |
| `Site vitrine (One-Page)` / `Hero` / `Section` | `Ma page d'accueil` / `Mot de bienvenue` |
| `Slug` / `Payload` / `Opt-in` / `Webhook` | Never expose in UI |
| `Filtrer par statut / Rechercher par ID` | Avoid filters & search boxes on small/medium lists; show clean visual cards directly |

---

## 3. Simplicity & Information Architecture Rules

1. **No Unnecessary Filters, Search Bars, or Dense Excel Tables**:
   - Prefer **clean visual cards** and **plain-language activity feeds** (*"A fait un achat · +20 pts"*, *"A donné 5/5 étoiles · « Super café »"*, *"S'est inscrit à votre carte fidélité"*).
   - Only add a search/filter control when a list genuinely has 50+ items AND the user explicitly needs it.
2. **Maximum 2 Tabs Per Page**:
   - **Tab 1**: Daily operational work (what the owner/staff opens every day).
   - **Tab 2**: Rare setup / rules (gifts, points, advanced settings).
   - Never bury daily actions inside nested sub-tabs or accordions.
3. **Maximum 3–4 Big Numbers at the Top**:
   - Each KPI card has a clear colored icon, one big readable number, and a 2–4 word plain label (`Clients inscrits`, `Demandes à valider`, `Avis privés reçus`).
4. **1-Click Shortcuts Instead of Repetitive Forms**:
   - Opening hours → include **"Appliquer à toute la semaine"** (1 click instead of 7).
   - Customer cards → include **`+20 pts`** directly on each client card (no retyping phone numbers).
   - Social links → 1-tap clickable platform chips (**⭐ Avis Google**, **Instagram**, **Facebook**, **TikTok**, **WhatsApp**) instead of raw `<select>` dropdowns.
   - QR placement → 1-tap Tunisian venue presets (`Table 01`, `Terrasse`, `Comptoir`, `Caisse`, `Entrée`).
5. **Show Readiness & Live Preview**:
   - On setup pages (like `Ma page d'accueil`), show a 4-item visual checklist (`Wi-Fi`, `Réseaux & Google`, `Adresse`, `Horaires`) with green checkmarks and a **1-click "Voir ma page client"** button.

---

## 4. Visual Craft, Icons & Human Microcopy

1. **Icons First, Less Text**:
   - Use crisp `lucide-react` icons on every section header, KPI, button, and activity row so users can scan by sight.
   - Use authentic brand-colored SVG icons for **Instagram**, **Facebook**, **TikTok**, **WhatsApp**, and **Google Maps** on customer-facing pages.
2. **Human Dates & Friendly Badges**:
   - Format timestamps as *"Aujourd'hui à 14:20"*, *"Hier à 18:10"*, or *"25 nov."*, never raw ISO timestamps or technical formats.
   - Use warm status badges: `Nouveau`, `Habitué`, `Client VIP`, `En attente`.
3. **Warm Confirmation Messages**:
   - Confirm every action clearly: *"C'est fait ! +20 points ajoutés."*, *"Wi-Fi enregistré !"*, *"Cadeau ajouté !"*.
4. **Touch-Friendly Counter Ergonomics**:
   - Primary actions use generous tap targets (`py-2.5` / `py-3`, `rounded-full` or `rounded-2xl`) and high contrast (Cartlab.site **burgundy** primary, **emerald** for Accept/Confirm, soft **red** for Refuse/Delete, **cream/sand** surfaces).
   - Respect Arabic RTL logical Tailwind classes (`ms-*`, `me-*`, `ps-*`, `pe-*`, `start-*`, `end-*`, `text-start`, `text-end`).
   - Keep the desktop dashboard sidebar fixed (`overflow-hidden`, no scroll).

---

## 5. Pre-Ship UI/UX Checklist

Before completing any frontend task, verify:
- [ ] Zero technical jargon (`SSID`, `CRM`, `Latitude`, `Barème`, `Hero`, `One-Page`, `WPA`) in visible French/Arabic UI text.
- [ ] Primary daily action is visible immediately above the fold in 1–2 taps.
- [ ] Every card and list item has a clear icon and plain-French sentence.
- [ ] Empty states explain warmly what will appear next (never just "0 results" or blank space).
- [ ] Works cleanly on both desktop counter screens and mobile phones (RTL-safe).
