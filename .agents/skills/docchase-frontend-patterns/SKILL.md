---
name: docchase-frontend-patterns
description: >-
  Frontend architecture and UX guidelines for DocChase AI (React 18, TypeScript,
  Vite, Tailwind CSS, TanStack Query, Lucide Icons). Use when building or
  modifying pages, components, API client, or keyboard shortcuts in frontend/.
---

# DocChase AI — Frontend Patterns Skill

## 1. Visual Design System

- Clean, crisp, high-trust financial/accounting aesthetic tailored for Indian CA firms.
- **Primary accent:** Deep Indigo (`#1E3A8A` / `bg-blue-900` / `indigo-900`).
- **Status colors:**
  - Verified: Emerald green (`bg-emerald-50 text-emerald-700 border-emerald-200`)
  - Flagged / Attention: Amber (`bg-amber-50 text-amber-800 border-amber-300`)
  - Extracted / Ready: Slate/Blue (`bg-sky-50 text-sky-700 border-sky-200`)
  - Failed: Rose red (`bg-rose-50 text-rose-700 border-rose-200`)
- Currency displayed in Indian numbering format (`₹1,23,456.00`) using `Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' })`.

## 2. Core Screens

1. **Dashboard (`DashboardPage.tsx`)**: Active filing month selector (defaults to previous calendar month), KPI strip (Total Clients, % Uploaded, Pending Review, Verified), and Client Filing Matrix table with `Review`, `Copy Magic Link`, and `Export Excel` actions.
2. **Clients (`ClientsPage.tsx`)**: Add client modal, CSV bulk import, toggle `chase_enabled`, copy magic upload link.
3. **Split-Screen Review Workbench (`ReviewWorkbenchPage.tsx`)**:
   - Left pane (55%): Zoomable, rotatable (90°), resettable image/PDF viewer rendered from presigned URL.
   - Right pane (45%): Editable GST fields, `ValidationBadge` pills at top, live client-side math comparison (`Taxable + CGST + SGST + IGST` vs `Grand Total`).
   - Keyboard shortcuts: `Ctrl+Enter` / `Cmd+Enter` verifies & loads next unverified invoice; `Alt+ArrowRight` skips to next.
4. **Magic Upload Portal (`MagicUploadPage.tsx`)**: Public route `/upload/:magicToken` with zero auth required. Shows CA firm name, client business name, filing month dropdown, and multi-file drag-and-drop uploader with per-file progress & status badges.

## 3. Data Fetching

- Use TanStack Query for server state with clear query keys (`['clients']`, `['review-queue', month, clientId, status]`).
- Attach JWT via `Authorization: Bearer <token>` in `src/api/client.ts`; redirect to `/login` on `401`.
