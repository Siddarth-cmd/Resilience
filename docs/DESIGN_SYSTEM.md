# Resilience workspace

The compact shell opens on Overview. Navigation groups separate workspace, delivery, observability, laboratory and preferences. Local Lab identifies the native environment. Keyboard users can skip to main content, open search with Ctrl+K, select a page with Enter and dismiss dialogs with Escape.

## Tokens

Dark background, surface, elevated surface and border are #101113, #17181C, #1E2025 and #292B32. Text and secondary text are #E8E9ED and #92959F. Accent, success, warning and critical are #849BEB, #3DAA80, #D4A45C and #D86666.

Light equivalents are #FAFAF9, #FFFFFF, #F4F4F3, #E4E4E7, #18181B, #62626A, #465BB5, #217A54, #865710 and #B43B3B. The light secondary and warning foregrounds are darkened for small text. Computed contrast against the elevated surface for primary, secondary, accent, success, warning and critical is respectively 13.43, 5.45, 6.11, 5.63, 7.19 and 4.67 in dark mode, and 16.10, 5.49, 5.57, 4.80, 5.64 and 5.26 in light mode.

## Components

Use local Geist Sans for navigation and body text and Geist Mono for measurements and status. Headings use 24 and 16 px, primary metrics 26 px, body 13–14 px and metadata 11–12 px. Small radii, thin separators and Lucide icons keep the interface compact. A custom angular SVG marks the workspace. The desktop rail collapses, mobile navigation opens over content, and wide tables scroll inside their panel. Native dialogs hold the workspace menu, command palette and record details. Monitoring loads its chart code only when samples are available.

Each observation carries its source state. Missing source values remain unavailable. Failed refreshes preserve earlier data with a stale warning. Laboratory experiments describe expected evidence and have no execution controls.
